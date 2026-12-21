from __future__ import annotations

import hashlib
import json
import math
import os
import signal
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from .daemon import format_poll_result, poll_once, poll_result_dict, poll_result_has_activity
from .executables import resolve_stable_executable
from .monitor import (
    health_is_recent,
    monitor_health_path,
    read_monitor_health,
    root_key,
    write_monitor_health,
)
from .records import WakeError, format_utc, utc_now
from .service import CommandRunner, read_log_tail, slugify, systemctl, systemd_quote, user_state_dir, user_systemd_dir


DEFAULT_SUPERVISOR_SERVICE = "codex-wake-supervisor.service"
DEFAULT_SUPERVISOR_INTERVAL = 1.0


@dataclass(frozen=True)
class SupervisorConfig:
    name: str
    interval: float
    codex_wake_path: Path | None
    unit_path: Path
    log_path: Path
    registry_dir: Path
    state_dir: Path
    max_workers: int = 4
    poll_timeout: float = 300.0


def user_config_dir(env: dict[str, str] | None = None) -> Path:
    source = env if env is not None else os.environ
    base = source.get("XDG_CONFIG_HOME")
    if base:
        return Path(base).expanduser() / "codex-wake"
    return Path.home() / ".config" / "codex-wake"


def default_registry_dir(env: dict[str, str] | None = None) -> Path:
    return user_config_dir(env) / "roots.d"


def default_supervisor_state_dir(env: dict[str, str] | None = None) -> Path:
    source = env if env is not None else os.environ
    return user_state_dir(source) / "supervisor"


def resolve_codex_wake_path(raw: str | None = None) -> Path:
    resolved = resolve_stable_executable(
        raw,
        default_command="codex-wake",
        label="codex-wake",
        required=False,
    )
    if resolved:
        return Path(resolved)
    invoked = Path(sys.argv[0]).expanduser()
    if invoked.name == "codex-wake":
        return Path(
            resolve_stable_executable(
                str(invoked),
                default_command="codex-wake",
                label="codex-wake",
            )
        )
    raise WakeError("codex-wake was not found on PATH; install codex-wake or pass --codex-wake-path")


def build_supervisor_config(
    *,
    name: str | None = None,
    interval: float = DEFAULT_SUPERVISOR_INTERVAL,
    codex_wake_path: str | None = None,
    unit_dir: Path | None = None,
    log_path: Path | None = None,
    registry_dir: Path | None = None,
    state_dir: Path | None = None,
    validate_executable: bool = True,
    max_workers: int = 4,
    poll_timeout: float = 300.0,
) -> SupervisorConfig:
    resolved_name = name or DEFAULT_SUPERVISOR_SERVICE
    if not resolved_name.endswith(".service"):
        resolved_name = f"{resolved_name}.service"
    if "/" in resolved_name:
        raise WakeError("supervisor service name must not contain '/'")
    if not math.isfinite(interval) or interval <= 0:
        raise WakeError("--interval must be greater than zero")
    if type(max_workers) is not int or not 2 <= max_workers <= 32:
        raise WakeError("--max-workers must be between 2 and 32")
    if not math.isfinite(poll_timeout) or poll_timeout <= 0:
        raise WakeError("--poll-timeout must be finite and greater than zero")
    resolved_state = (state_dir or default_supervisor_state_dir()).expanduser()
    resolved_registry = (registry_dir or default_registry_dir()).expanduser()
    resolved_log = (log_path or (user_state_dir() / "codex-wake-supervisor.log")).expanduser()
    return SupervisorConfig(
        name=resolved_name,
        interval=interval,
        codex_wake_path=resolve_codex_wake_path(codex_wake_path) if validate_executable else None,
        unit_path=(unit_dir or user_systemd_dir()).expanduser() / resolved_name,
        log_path=resolved_log,
        registry_dir=resolved_registry,
        state_dir=resolved_state,
        max_workers=max_workers,
        poll_timeout=poll_timeout,
    )


def render_supervisor_unit(config: SupervisorConfig) -> str:
    if config.codex_wake_path is None:
        raise WakeError("codex-wake must be resolved before rendering a supervisor unit")
    return (
        "[Unit]\n"
        "Description=Codex Wake supervisor for registered wake roots\n"
        "Documentation=https://github.com/CochranResearchGroup/codex-wake\n"
        "After=default.target\n"
        "\n"
        "[Service]\n"
        "Type=simple\n"
        f"ExecStart={systemd_quote(config.codex_wake_path)} supervisor run "
        f"--interval {config.interval:g} "
        f"--max-workers {config.max_workers} --poll-timeout {config.poll_timeout:g} "
        f"--registry-dir {systemd_quote(config.registry_dir)} "
        f"--state-dir {systemd_quote(config.state_dir)}\n"
        "Restart=on-failure\n"
        "RestartSec=5\n"
        "KillMode=process\n"
        f"StandardOutput=append:{config.log_path}\n"
        f"StandardError=append:{config.log_path}\n"
        "\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def supervisor_build_digest() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def install_supervisor(config: SupervisorConfig, runner: CommandRunner | None = None, *, start: bool = True, restart: bool = False) -> None:
    config.unit_path.parent.mkdir(parents=True, exist_ok=True)
    config.log_path.parent.mkdir(parents=True, exist_ok=True)
    config.registry_dir.mkdir(parents=True, exist_ok=True)
    config.state_dir.mkdir(parents=True, exist_ok=True)
    config.unit_path.write_text(render_supervisor_unit(config), encoding="utf-8")
    install_recovery_units(config)
    systemctl(["daemon-reload"], runner)
    if start:
        from .supervisor_recovery import recovery_status
        recovery = recovery_status(config)
        # Upgrading definitions does not turn an explicit stop into start intent.
        # A missing desired-state record defaults to running, not OS inactivity.
        systemctl(["enable", "--now", recovery_timer_name(config)], runner)
        if recovery.get("status") == "held":
            raise WakeError("supervisor recovery state requires reconciliation")
        if recovery["intent"]["mode"] != "running":
            return
        from .supervisor_recovery import begin_upgrade
        begin_upgrade(config)
        if restart:
            systemctl(["enable", config.name], runner)
            systemctl(["restart", config.name], runner)
        else:
            systemctl(["enable", "--now", config.name], runner)
        active = systemctl(["is-active", config.name], runner, check=False).stdout.strip()
        if active != "active":
            raise WakeError(f"supervisor service did not become active: {config.name} ({active or 'unknown'})")


def stop_supervisor(config: SupervisorConfig, runner: CommandRunner | None = None) -> None:
    from .supervisor_recovery import set_recovery_intent
    try:
        set_recovery_intent(config, mode="stopped")
    finally:
        # Malformed durable state already holds the watchdog; it must not prevent
        # the operator from stopping the real process.
        systemctl(["disable", "--now", config.name], runner, check=False)


def uninstall_supervisor(config: SupervisorConfig, runner: CommandRunner | None = None) -> None:
    stop_supervisor(config, runner)
    systemctl(["disable", "--now", recovery_timer_name(config)], runner, check=False)
    for suffix in (".service", ".timer"):
        config.unit_path.with_name(recovery_timer_name(config).removesuffix(".timer") + suffix).unlink(missing_ok=True)
    config.unit_path.unlink(missing_ok=True)
    systemctl(["daemon-reload"], runner)


def recovery_timer_name(config: SupervisorConfig) -> str:
    return config.name.removesuffix(".service") + "-watchdog.timer"


def install_recovery_units(config: SupervisorConfig) -> None:
    """Independent native timer survives a stopped supervisor and host reboot."""
    name = recovery_timer_name(config).removesuffix(".timer")
    command = (f"{systemd_quote(config.codex_wake_path)} supervisor watchdog "
               f"--name {systemd_quote(config.name)} "
               f"--unit-dir {systemd_quote(config.unit_path.parent)} "
               f"--registry-dir {systemd_quote(config.registry_dir)} "
               f"--state-dir {systemd_quote(config.state_dir)}")
    config.unit_path.with_name(name + ".service").write_text(
        "[Unit]\nDescription=Codex Wake independent scheduler recovery\n"
        "[Service]\nType=oneshot\nUMask=0077\n"
        f"ExecStart={command}\nTimeoutStartSec=45\n"
        f"StandardOutput=append:{config.log_path}\nStandardError=append:{config.log_path}\n",
        encoding="utf-8")
    config.unit_path.with_name(name + ".timer").write_text(
        "[Unit]\nDescription=Check persistent Wake scheduler availability\n"
        "[Timer]\nOnBootSec=60\nOnUnitActiveSec=60\nAccuracySec=1\n"
        f"Unit={name}.service\n[Install]\nWantedBy=timers.target\n", encoding="utf-8")


def supervisor_service_status(config: SupervisorConfig, runner: CommandRunner | None = None) -> tuple[str, str]:
    active = systemctl(["is-active", config.name], runner, check=False).stdout.strip() or "unknown"
    enabled = systemctl(["is-enabled", config.name], runner, check=False).stdout.strip() or "unknown"
    return active, enabled


def make_root_id(wake_root: Path, repo_root: Path | None = None) -> str:
    base = slugify((repo_root or wake_root).name)
    digest = hashlib.sha1(str(wake_root.resolve()).encode("utf-8")).hexdigest()[:8]
    return f"{base}-{digest}"


def registry_path(registry_dir: Path, root_id: str) -> Path:
    return registry_dir.expanduser() / f"{root_id}.json"


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temp_path = Path(handle.name)
            handle.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
        directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
        directory_fd = os.open(path.parent, directory_flags)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def enroll_root(
    *,
    wake_root: Path,
    repo_root: Path | None = None,
    registry_dir: Path | None = None,
    root_id: str | None = None,
    enabled: bool = True,
    poll_interval: float | None = None,
    owner_kind: str = "repo",
    owner_name: str | None = None,
    codex_cmd: str | None = None,
    openclaw_cmd: str | None = None,
    now=None,
) -> Path:
    if poll_interval is not None and (type(poll_interval) not in (int, float) or
                                      not math.isfinite(poll_interval) or poll_interval <= 0):
        raise WakeError("--poll-interval must be finite and greater than zero")
    resolved_root = wake_root.expanduser().resolve()
    resolved_repo = (repo_root or resolved_root.parent.parent).expanduser().resolve()
    resolved_registry = (registry_dir or default_registry_dir()).expanduser()
    resolved_id = root_id or make_root_id(resolved_root, resolved_repo)
    if "/" in resolved_id:
        raise WakeError("root id must not contain '/'")
    timestamp = format_utc(now or utc_now())
    entry: dict[str, Any] = {
        "schema_version": 1,
        "root_id": resolved_id,
        "wake_root": str(resolved_root),
        "repo_root": str(resolved_repo),
        "enabled": bool(enabled),
        "created_at": timestamp,
        "updated_at": timestamp,
        "owner": {
            "kind": owner_kind,
            "name": owner_name or resolved_repo.name,
        },
        "dispatch": {},
    }
    if poll_interval is not None:
        entry["poll_interval"] = poll_interval
    if codex_cmd:
        entry["dispatch"]["codex_cmd"] = resolve_stable_executable(
            codex_cmd,
            default_command="codex",
            label="Codex CLI",
            reject_node_versioned=True,
        )
    if openclaw_cmd:
        entry["dispatch"]["openclaw_cmd"] = resolve_stable_executable(
            openclaw_cmd,
            default_command="openclaw",
            label="OpenClaw CLI",
            reject_node_versioned=True,
        )
    path = registry_path(resolved_registry, resolved_id)
    _atomic_write_json(path, entry)
    return path


def load_registry_entry(path: Path) -> dict[str, Any] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    payload["_path"] = str(path)
    return payload


def iter_registry_entries(registry_dir: Path | None = None) -> list[dict[str, Any]]:
    directory = (registry_dir or default_registry_dir()).expanduser()
    if not directory.exists():
        return []
    entries = []
    for path in sorted(directory.glob("*.json")):
        entry = load_registry_entry(path)
        if entry:
            entries.append(entry)
    return entries


def find_registry_entry_for_root(wake_root: Path, registry_dir: Path | None = None) -> dict[str, Any] | None:
    resolved_root = str(wake_root.expanduser().resolve())
    for entry in iter_registry_entries(registry_dir):
        if entry.get("wake_root") == resolved_root:
            return entry
    return None


def supervisor_app_server_readiness(entry: dict[str, Any]) -> dict[str, Any]:
    dispatch = entry.get("dispatch")
    raw = dispatch.get("codex_cmd") if isinstance(dispatch, dict) else None
    common = {
        "unit_codex_cmd": "",
        "user_manager_codex_cmd": "",
        "interactive_codex_cmd": "",
    }
    if not isinstance(raw, str) or not raw:
        return {
            **common,
            "codex_cmd_ready": False,
            "codex_cmd_source": "supervisor_registry_missing",
            "codex_cmd": "",
            "message": "supervisor root registration does not set dispatch.codex_cmd",
        }
    try:
        resolved = resolve_stable_executable(
            raw,
            default_command="codex",
            label="Codex CLI",
            reject_node_versioned=True,
        )
    except WakeError as exc:
        return {
            **common,
            "codex_cmd_ready": False,
            "codex_cmd_source": "supervisor_registry",
            "codex_cmd": raw,
            "message": str(exc),
        }
    return {
        **common,
        "codex_cmd_ready": True,
        "codex_cmd_source": "supervisor_registry",
        "codex_cmd": resolved,
        "message": "supervisor root registration sets dispatch.codex_cmd",
    }


def unenroll_root(*, wake_root: Path | None = None, root_id: str | None = None, registry_dir: Path | None = None) -> Path:
    resolved_registry = (registry_dir or default_registry_dir()).expanduser()
    if bool(wake_root) == bool(root_id):
        raise WakeError("provide either --wake-root or --root-id")
    if root_id:
        path = registry_path(resolved_registry, root_id)
    else:
        entry = find_registry_entry_for_root(wake_root or Path(), resolved_registry)
        if not entry:
            raise WakeError(f"wake root is not enrolled: {(wake_root or Path()).expanduser().resolve()}")
        path = Path(str(entry["_path"]))
    path.unlink(missing_ok=False)
    return path


def entry_status(entry: dict[str, Any], *, state_dir: Path | None = None) -> dict[str, Any]:
    wake_root = Path(str(entry.get("wake_root") or "")).expanduser()
    monitor_dir = state_dir.parent / "monitors" if state_dir else None
    health = read_monitor_health(wake_root, monitor_dir)
    recent = health_is_recent(health)
    enabled = bool(entry.get("enabled", False))
    if recent:
        health_status = "ready"
        remediation = ""
    elif health:
        health_status = "stale"
        remediation = (
            "check codex-wake-supervisor.service, run `codex-wake supervisor run --once`, "
            f"or unenroll stale root with `codex-wake supervisor unenroll --root-id {entry.get('root_id', '')}`"
        )
    else:
        health_status = "missing"
        remediation = (
            "start the supervisor and run `codex-wake supervisor run --once`, "
            f"or unenroll obsolete root with `codex-wake supervisor unenroll --root-id {entry.get('root_id', '')}`"
        )
    hold_path = wake_root / "monitor-reconciliation.json"
    held = hold_path.exists() or hold_path.is_symlink()
    if held:
        health_status = "reconciliation_required"
        remediation = "inspect uncertain poll effects and use supervisor reconcile with the exact hold token"
    if not enabled:
        remediation = f"enable this root registration or remove it with `codex-wake supervisor unenroll --root-id {entry.get('root_id', '')}`"
    return {
        "root_id": entry.get("root_id", ""),
        "wake_root": str(wake_root.resolve()) if str(wake_root) else "",
        "repo_root": entry.get("repo_root", ""),
        "enabled": enabled,
        "poll_interval": entry.get("poll_interval"),
        "reconciliation_required": held,
        "reconciliation_path": str(hold_path) if held else "",
        "registry_path": entry.get("_path", ""),
        "health_path": str(monitor_health_path(wake_root, monitor_dir)),
        "health_recent": recent,
        "health_status": health_status,
        "health_source": str(health.get("source") or "") if health else "",
        "health_mode": str(health.get("mode") or "") if health else "",
        "health_checked_at": str(health.get("checked_at") or "") if health else "",
        "remediation": remediation,
    }


def read_poll_timings(state_dir: Path) -> dict[str, Any]:
    try:
        payload = json.loads((state_dir / "poll-timing.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def supervisor_status(config: SupervisorConfig, runner: CommandRunner | None = None) -> dict[str, Any]:
    try:
        active, enabled = supervisor_service_status(config, runner)
    except Exception as exc:
        active, enabled = "unknown", f"unknown ({exc})"
    entries = iter_registry_entries(config.registry_dir)
    timings = read_poll_timings(config.state_dir)
    roots = [entry_status(entry, state_dir=config.state_dir) for entry in entries]
    for root in roots:
        timing = timings.get(root["root_id"])
        root["last_poll"] = (
            timing.get("sample")
            if isinstance(timing, dict) and timing.get("wake_root") == root["wake_root"]
            else None
        )
    return {
        "service": {
            "name": config.name,
            "active": active,
            "enabled": enabled,
            "unit": str(config.unit_path),
            "log": str(config.log_path),
        },
        "registry_dir": str(config.registry_dir),
        "state_dir": str(config.state_dir),
        "root_count": len(entries),
        "roots": roots,
    }


def poll_registered_root(
    config: SupervisorConfig, entry: dict[str, Any], *, mode: str = "once",
    dispatch: bool = True,
    signal_reconcile_reason: Literal["startup", "periodic"] = "startup",
) -> dict[str, Any]:
    """Poll one explicitly enrolled root and report setup and evaluation failures."""
    monitor_dir = config.state_dir.parent / "monitors"
    wake_root = Path(str(entry["wake_root"])).expanduser().resolve()
    repo_text = entry.get("repo_root")
    repo_root = Path(repo_text).expanduser().resolve() if repo_text else None
    transports: dict[str, Any] = {}
    try:
        transports = {"app_server": supervisor_app_server_readiness(entry)}
        dispatch_config = entry.get("dispatch") or {}
        result = poll_once(
            wake_root, dispatch=dispatch,
            app_server_codex_cmd=dispatch_config.get("codex_cmd"),
            signal_reconcile_reason=signal_reconcile_reason,
        )
        summary = poll_result_dict(result)
        from .message_cutover import DATABASE_UNAVAILABLE

        if summary.get("skip_reason") == DATABASE_UNAVAILABLE:
            write_monitor_health(
                wake_root=wake_root, repo_root=repo_root, source="supervisor", mode=mode,
                poll_result=summary, state_dir=monitor_dir,
                extra={"root_id": entry.get("root_id", ""), "transports": transports},
            )
        if summary.get("skip_reason"):
            return {"root_id": entry.get("root_id", ""), "wake_root": str(wake_root),
                    "ok": True, "activity": False, "result": summary,
                    "summary": format_poll_result(result), "skipped": summary["skip_reason"]}
        health_path = write_monitor_health(
            wake_root=wake_root, repo_root=repo_root, source="supervisor", mode=mode,
            poll_result=summary, state_dir=monitor_dir,
            extra={"root_id": entry.get("root_id", ""), "transports": transports},
        )
        return {"root_id": entry.get("root_id", ""), "wake_root": str(wake_root),
                "ok": True, "activity": poll_result_has_activity(result),
                "result": summary, "summary": format_poll_result(result),
                "health_path": str(health_path)}
    except Exception as exc:
        error = str(exc)
        try:
            write_monitor_health(
                wake_root=wake_root, repo_root=repo_root, source="supervisor", mode=mode,
                poll_result={}, state_dir=monitor_dir,
                extra={"root_id": entry.get("root_id", ""), "transports": transports,
                       "last_error": error},
            )
        except OSError:
            pass
        return {"root_id": entry.get("root_id", ""), "wake_root": str(wake_root),
                "ok": False, "activity": True, "error": error}


def supervisor_poll_once(
    config: SupervisorConfig, *, mode: str = "once", dispatch: bool = True,
    signal_reconcile_reason: Literal["startup", "periodic"] = "startup",
) -> list[dict[str, Any]]:
    return [poll_registered_root(config, entry, mode=mode, dispatch=dispatch,
                                signal_reconcile_reason=signal_reconcile_reason)
            for entry in iter_registry_entries(config.registry_dir)
            if entry.get("enabled", False) and entry.get("wake_root")]


def supervisor_run_loop(config: SupervisorConfig, *, once: bool = False, dispatch: bool = True) -> int:
    if dispatch:
        from .supervisor_recovery import startup_hold_reason
        reason = startup_hold_reason(config)
        if reason:
            print(f"supervisor startup held: {reason}", flush=True)
            return 0
    if once:
        results = supervisor_poll_once(config, mode="once", dispatch=dispatch)
        for item in results:
            if item.get("ok"):
                print(f"{item['root_id']} {item['summary']}")
            else:
                print(f"{item['root_id']} failed error={item.get('error', '')}")
        return 0
    from .supervisor_scheduler import SupervisorScheduler

    stopping = False

    def stop(_signum, _frame):
        nonlocal stopping
        stopping = True

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        with SupervisorScheduler(config, dispatch=dispatch) as scheduler:
            while not stopping:
                for item in scheduler.tick():
                    if item.get("activity"):
                        text = item.get("summary") if item.get("ok") else f"failed error={item.get('error', '')}"
                        print(f"{item['root_id']} {text}", flush=True)
                time.sleep(scheduler.wait_seconds())
    finally:
        signal.signal(signal.SIGTERM, previous)
    return 0
