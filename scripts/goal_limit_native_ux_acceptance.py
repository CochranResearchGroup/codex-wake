"""Owned real-native, installed-Wake and stock-TUI goal-limit journey.

Runs only a localhost Responses fixture: at most seven POSTs and 180 seconds.
Requires an explicitly pinned development app-server with thread/notice support.
It never replaces shared runtimes or reads provider credentials.
"""

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shlex
import signal
import socket
import stat
import struct
import subprocess
import tempfile
import threading
import time

import codex_wake
from codex_wake.lifecycle_budget import trusted_upper
from codex_wake.native_protocol import native_request
from codex_wake.process import process_identity


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            result.update(chunk)
    return result.hexdigest()


def require(ok, message):
    if not ok:
        raise AssertionError(message)


class _ProbeComplete(Exception):
    """Finish the selected probe through the shared cleanup and exit check."""


def owned_model_start_snapshot(public_thread, home, thread_id):
    """Read every native TaskStarted from a guarded, publicly located rollout.

    The caller must first cross the native read-only notice/flush barrier.
    Display-only public turns are deliberately not used as a model-work oracle.
    """
    home = Path(home).absolute()
    require(home == home.resolve(strict=True), "private native home must be canonical")
    info = home.stat()
    require(
        info.st_uid == os.geteuid() and info.st_mode & 0o077 == 0,
        "private native home required",
    )
    require(
        public_thread.get("id") == thread_id, "public rollout thread identity differs"
    )
    value = public_thread.get("path")
    require(
        isinstance(value, str) and Path(value).is_absolute(),
        "public native rollout path required",
    )
    path = Path(value)
    require(
        path == path.resolve(strict=True) and path.is_relative_to(home / "sessions"),
        "native rollout escaped canonical private sessions",
    )
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid(),
            "owned native rollout file required",
        )
        data = stream.read(32 * 1024 * 1024 + 1)
    require(
        len(data) <= 32 * 1024 * 1024 and data.endswith(b"\n"),
        "bounded complete native rollout required",
    )
    rows = [json.loads(line) for line in data.splitlines()]
    require(
        rows and rows[0].get("type") == "session_meta",
        "native rollout session header required",
    )
    header = rows[0]["payload"]
    require(
        header.get("id") == thread_id
        and header.get("session_id", thread_id) == thread_id,
        "native rollout header identity differs",
    )
    require(
        sum(row.get("type") == "session_meta" for row in rows) == 1,
        "native rollout must have one session header",
    )
    starts = []
    for row in rows:
        payload = row.get("payload", {})
        if row.get("type") == "event_msg" and payload.get("type") == "task_started":
            turn_id = payload.get("turn_id")
            require(
                isinstance(turn_id, str) and turn_id,
                "native TaskStarted turn identity required",
            )
            starts.append(turn_id)
    return dict(
        path=str(path),
        sha256=hashlib.sha256(data).hexdigest(),
        model_turn_ids=sorted(set(starts)),
        task_started_count=len(starts),
        row_count=len(rows),
    )


def qualify(options):
    governor_ui_only = getattr(options, "governor_ui_only", False)
    base = options.output.resolve()
    base.mkdir(mode=0o700, parents=True, exist_ok=False)
    prefix = options.prefix.resolve()
    appserver = options.app_server.resolve()
    appserver_command = [str(appserver)] + (
        ["app-server"] if options.app_server_cli else []
    )
    tui = options.tui.absolute()
    require(
        digest(appserver) == options.app_server_sha256,
        "pinned native app-server hash mismatch",
    )
    package = Path(codex_wake.__file__).resolve().parent
    require(
        package.is_relative_to(prefix),
        "run this script with the candidate installed prefix Python",
    )
    source = options.source_root.resolve()
    for path in (source / "src/codex_wake").glob("*.py"):
        require(
            path.read_bytes() == (package / path.name).read_bytes(),
            "installed source mismatch: " + path.name,
        )
    home = (base / "profiles-state/codex-test" if options.managed_launcher else base / "home")
    home.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    home.mkdir(mode=0o700)
    workspace = base / "workspace"
    workspace.mkdir(mode=0o700)
    root = base / "wake"
    root.mkdir(mode=0o700)
    owned = tempfile.TemporaryDirectory(prefix="cw346-native-")
    socket_dir = Path(owned.name)
    alias = (home / "app-server-control/app-server-control.sock" if options.managed_launcher else socket_dir / "native.sock")
    tmux_socket = socket_dir / "tmux.sock"
    expiry = time.monotonic() + 180
    report = dict(
        verdict="INCOMPLETE",
        started_at=datetime.now(timezone.utc).isoformat(),
        source_commit=(options.source_commit or subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=source, text=True
        ).strip()),
        frontend_mode="registered_modified_launcher" if options.managed_launcher else "direct_tui",
        source_python_sha256={
            str(path.relative_to(source)): digest(path)
            for path in sorted((source / "src/codex_wake").glob("*.py"))
        },
        acceptance_script_sha256=digest(Path(__file__).resolve()),
        wake_prefix=str(prefix),
        wake_version=codex_wake.__version__,
        native_app_server=str(appserver),
        app_server_launch_mode="package_cli"
        if options.app_server_cli
        else "standalone",
        app_server_sha256=digest(appserver),
        stock_tui=str(tui),
        tui_sha256=digest(tui),
        provider="owned localhost Responses fixture",
        external_provider_calls=0,
        http_request_cap=3
        if options.supervision_loss_only or options.observation_recovery_only or governor_ui_only
        else 7,
        native_frontend_acceptance=True,
        history_mode=options.history_mode,
        shared_runtime_replaced=False,
    )

    def save(name, value):
        path = base / name
        path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
        path.chmod(0o600)

    def bounded():
        require(time.monotonic() < expiry, "180-second packet bound exhausted")

    mutex = threading.Lock()
    calls = []
    fixture_state = dict(phase="warmup", work_responses=0)
    stream_open = threading.Event()
    finish = threading.Event()
    operator_open = threading.Event()
    operator_phase_started = threading.Event()
    operator_release = threading.Event()
    approved_application = {}
    policy = base / "policy.json"
    harness = base / "harness.json"
    stream_disconnected = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_error(404)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 1024 * 1024:
                self.send_error(413)
                return
            body = self.rfile.read(length)
            operator_reply = (
                b"Operator status question while the campaign stays paused." in body
            )
            checkpoint_steer = (
                b"Stop work and write a restart-safe checkpoint now." in body
            )
            with mutex:
                number = len(calls) + 1
                state = fixture_state["phase"]
                phase = "unexpected"
                if governor_ui_only and state != "warmup":
                    phase = "work_stream"
                elif not operator_reply and state == "warmup":
                    phase = "warmup"
                    fixture_state["phase"] = "enrollment"
                elif not operator_reply and state == "enrollment":
                    phase = "enrollment"
                    fixture_state["phase"] = "work"
                elif not operator_reply and state == "work":
                    count = fixture_state["work_responses"]
                    if count == 0:
                        phase = "work_stream"
                    elif count == 1 and checkpoint_steer:
                        phase = "checkpoint_continuation"
                    fixture_state["work_responses"] += 1
                elif operator_reply and operator_phase_started.is_set():
                    if state == "work":
                        phase = "operator_extend"
                        fixture_state["phase"] = "operator_apply"
                    elif state == "operator_apply":
                        phase = "operator_apply"
                        fixture_state["phase"] = "operator_final"
                    elif state == "operator_final":
                        phase = "operator_final"
                        fixture_state["phase"] = "done"
                calls.append(
                    dict(
                        number=number,
                        path=self.path,
                        body_sha256=hashlib.sha256(body).hexdigest(),
                        operator_reply=operator_reply,
                        checkpoint_steer=checkpoint_steer,
                        phase=phase,
                    )
                )
            save("response-request-" + str(number) + ".json", json.loads(body))
            if number > report["http_request_cap"]:
                self.send_error(429)
                return
            if phase == "unexpected":
                report["fixture_error"] = "unexpected request phase: " + state
                self.send_error(409)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.end_headers()

            def emit(value):
                self.wfile.write(
                    (
                        "event: "
                        + value["type"]
                        + "\ndata: "
                        + json.dumps(value)
                        + "\n\n"
                    ).encode()
                )
                self.wfile.flush()

            try:
                emit(
                    dict(
                        type="response.created",
                        response=dict(id="local-response-" + str(number)),
                    )
                )
                text = None
                item = None
                if phase == "warmup":
                    text = "LOCAL FIXTURE READY"
                elif phase in ("enrollment", "operator_extend", "operator_apply"):
                    if phase == "enrollment":
                        name = "wake_goal_limits_set"
                        arguments = dict(
                            caller_thread_id=thread,
                            token_limit=1000,
                            time_limit_seconds=120
                            if options.observation_recovery_only
                            else 30,
                            checkpoint_token_percent=5,
                            checkpoint_seconds=5,
                        )
                    elif phase == "operator_extend":
                        operator_open.set()
                        name = "wake_goal_limits_extend"
                        arguments = dict(
                            caller_thread_id=thread,
                            task_id="renewal-acceptance",
                            operation_id="native-extension",
                            token_limit=1500,
                            remaining_seconds=45,
                        )
                    else:
                        while (
                            not operator_release.wait(0.1)
                            and not finish.is_set()
                            and time.monotonic() < expiry
                        ):
                            self.wfile.write(
                                b": waiting exact public operator acceptance\n\n"
                            )
                            self.wfile.flush()
                        require(
                            bool(approved_application),
                            "exact approved application unavailable",
                        )
                        name = "wake_goal_limits_apply_renewal"
                        arguments = dict(
                            caller_thread_id=thread,
                            task_id="renewal-acceptance",
                            **approved_application,
                        )
                    advertised = json.loads(body).get("tools", [])
                    namespace = next(
                        (
                            tool["name"]
                            for tool in advertised
                            if tool.get("type") == "namespace"
                            and any(
                                value.get("name") == name
                                for value in tool.get("tools", [])
                            )
                        ),
                        None,
                    )
                    flat = next(
                        (
                            tool["name"]
                            for tool in advertised
                            if tool.get("type") == "function"
                            and (
                                tool.get("name") == name
                                or tool.get("name", "").endswith("__" + name)
                            )
                        ),
                        None,
                    )
                    require(
                        namespace is not None or flat is not None,
                        "actual advertised native MCP tool unavailable: " + name,
                    )
                    item = dict(
                        type="function_call",
                        name=name if namespace else flat,
                        call_id="owned-native-tool-" + str(number),
                        arguments=json.dumps(arguments),
                    )
                    if namespace:
                        item["namespace"] = namespace
                elif phase in ("work_stream", "checkpoint_continuation"):
                    stream_open.set()
                    while not finish.wait(0.2) and time.monotonic() < expiry:
                        self.wfile.write(b": local fixture pending\n\n")
                        self.wfile.flush()
                elif phase == "operator_final":
                    text = "OPERATOR REPLY AFTER PAUSE"
                else:
                    raise AssertionError("unexpected localhost response phase")
                if item:
                    emit(dict(type="response.output_item.done", item=item))
                if text:
                    emit(
                        dict(
                            type="response.output_item.done",
                            item=dict(
                                type="message",
                                role="assistant",
                                id="local-message-" + str(number),
                                content=[dict(type="output_text", text=text)],
                            ),
                        )
                    )
                emit(
                    dict(
                        type="response.completed",
                        response=dict(
                            id="local-response-" + str(number),
                            usage=dict(
                                input_tokens=20,
                                input_tokens_details=dict(cached_tokens=10),
                                output_tokens=0,
                                output_tokens_details=None,
                                total_tokens=20,
                            ),
                        ),
                    )
                )
            except (BrokenPipeError, ConnectionResetError):
                stream_disconnected.set()
            except BaseException as error:
                report["fixture_error"] = type(error).__name__ + ": " + str(error)
                raise
            finally:
                self.close_connection = True

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    http.daemon_threads = True
    http_thread = threading.Thread(target=http.serve_forever, daemon=True)
    http_thread.start()
    port = http.server_address[1]
    config = 'model="mock-model"\nmodel_provider="local_fixture"\napproval_policy="never"\nsandbox_mode="danger-full-access"\n'
    config += (
        '[model_providers.local_fixture]\nname="Local fixture only"\nbase_url="http://127.0.0.1:'
        + str(port)
        + '/v1"\nwire_api="responses"\nrequires_openai_auth=false\nrequest_max_retries=0\nstream_max_retries=0\nsupports_websockets=false\n'
    )
    config += (
        "[features]\ncode_mode=false\n"
        + ("multi_agent_v2=true\n" if governor_ui_only else "")
        + "[mcp_servers.wake]\ncommand="
        + json.dumps(str(prefix / "bin/codex-wake-mcp"))
        + "\nargs="
        + json.dumps(
            [
                "--tool-surface", "canonical",
                "--wake-root",
                str(root),
                "--goal-limits-root",
                str(root),
                "--goal-limits-policy",
                str(policy),
                "--harness-policy",
                str(harness),
            ]
        )
        + "\n"
    )
    config += "[projects." + json.dumps(str(workspace)) + ']\ntrust_level="trusted"\n'
    (home / "config.toml").write_text(config)
    (home / "config.toml").chmod(0o600)
    env = dict(
        os.environ,
        CODEX_HOME=str(home),
        XDG_CONFIG_HOME=str(base / "xdg-config"),
        XDG_DATA_HOME=str(base / "xdg-data"),
        XDG_STATE_HOME=str(base / "xdg-state"),
        XDG_CACHE_HOME=str(base / "xdg-cache"),
        XDG_RUNTIME_DIR=str(base / "xdg-runtime"),
        TERM="xterm-256color",
        OPENAI_BASE_URL="http://127.0.0.1:" + str(port) + "/v1",
    )
    for key in (
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_STATE_HOME",
        "XDG_CACHE_HOME",
        "XDG_RUNTIME_DIR",
    ):
        Path(env[key]).mkdir(mode=0o700)
    env["PATH"] = str(prefix / "bin") + os.pathsep + env.get("PATH", "")
    if governor_ui_only:
        from codex_wake.shortcut_store import write
        write(Path(env["XDG_CONFIG_HOME"]) / "codex-wake/shortcuts.json",
              dict(version=1, wake_root=str(root)))
    for key in (
        "CODEX_THREAD_ID",
        "PYTHONPATH",
        "OPENAI_API_KEY",
        "CHATGPT_ACCESS_TOKEN",
        "CODEX_API_KEY",
        "TMUX",
        "TMUX_PANE",
        "CODEX_WAKE_A2A_CAPABILITY",
        "CODEX_WAKE_A2A_BUS_ROOT",
        "CODEX_WAKE_WAKE_ROOT",
        "CODEX_WAKE_SENDER_RECEIPT_AUTHORITY",
    ):
        env.pop(key, None)
    cli = prefix / "bin/codex-wake"
    command_receipts = []

    def invoke(words, expected=0):
        bounded()
        value = subprocess.run(
            [str(cli), *words],
            cwd=workspace,
            env=env,
            capture_output=True,
            text=True,
            timeout=20,
        )
        command_receipts.append(
            dict(
                arguments=words, exit_code=value.returncode, stderr=value.stderr[-500:]
            )
        )
        require(
            value.returncode == expected,
            "installed CLI failed "
            + json.dumps(
                dict(arguments=words, stdout=value.stdout, stderr=value.stderr)
            ),
        )
        return json.loads(value.stdout)

    auth = []
    if not governor_ui_only:
        bus = base / "bus"
        operator = invoke(["a2a", "configure", "--bus-root", str(bus), "--json"])[
            "operator_capability_file"
        ]
        auth = ["--bus-root", str(bus), "--operator-capability", operator]
        common = base / "common.json"
        save(
            "common.json",
            {"version": 1, "global": {"actions": {"attention.respond": "allow"}}},
        )
        invoke(
            [
                "--wake-root",
                str(root),
                "permissions",
                "configure",
                "--file",
                str(common),
                "--expected-revision",
                "0",
                *auth,
            ]
        )
    native = None
    local_controller = None
    watcher = None
    ui_started = False
    ui_count = 0
    pane_pids = []
    tmux_pid = None
    nlog = (base / "native.log").open("w")
    wlog = (base / "watcher.log").open("w")

    def tmux(*words, check=True):
        value = subprocess.run(
            ["tmux", "-S", str(tmux_socket), *words],
            env=env,
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=8,
        )
        if check:
            require(value.returncode == 0, "owned tmux failed " + value.stderr)
        return value.stdout

    def capture(name):
        text = tmux("capture-pane", "-t", "ux:0.0", "-p", "-S", "-3000")
        (base / name).write_text(text)
        return text

    def attach(endpoint, thread):
        nonlocal ui_started, ui_count, tmux_pid
        command = [
            "env",
            "CODEX_HOME=" + str(home),
            "TERM=xterm-256color",
            str(tui),
            *([] if options.managed_launcher else ["--remote", endpoint]),
            "--no-alt-screen",
            *(["resume", thread] if thread else []),
        ]
        # Private tmux server/environment never addresses another user's pane.
        tmux(
            "new-session",
            "-d",
            "-s",
            "ux",
            "-x",
            "160",
            "-y",
            "55",
            shlex.join(command),
        )
        ui_started = True
        ui_count += 1
        tmux_pid = int(tmux("display-message", "-p", "#{pid}").strip())
        pane_pids.append(
            int(tmux("display-message", "-t", "ux:0.0", "-p", "#{pane_pid}").strip())
        )

    def wait(predicate, label, seconds=12):
        end = min(expiry, time.monotonic() + seconds)
        last = None
        while time.monotonic() < end:
            bounded()
            last = predicate()
            if last:
                return last
            if native and native.poll() is not None:
                raise AssertionError("owned native exited before " + label)
            if watcher and watcher.poll() is not None:
                raise AssertionError("owned watcher exited before " + label)
            time.sleep(0.08)
        raise AssertionError(label + " unavailable within bounded observation")

    class ObservedDaemon:
        def __init__(self, pid, expected_identity=None):
            self.pid = pid
            self.identity = expected_identity if expected_identity is not None else process_identity(pid)
            self.returncode = None
        def poll(self):
            if process_identity(self.pid) != self.identity:
                self.returncode = 0
            return self.returncode
        def wait(self, timeout):
            until = time.monotonic() + timeout
            while self.poll() is None and time.monotonic() < until:
                time.sleep(.05)
            if self.poll() is None:
                raise subprocess.TimeoutExpired("owned observed daemon", timeout)
            return self.returncode

    try:
        if options.managed_launcher:
            profiles = base / "launcher-profiles.toml"
            profiles.write_text("\n".join([
                "[profiles]", "state_root=" + json.dumps(str(home.parent)),
                'selection_mode="launcher"', 'default_profile="test"',
                'known_profiles=["test"]', 'shared_links=[]',
                'check_upstream_releases=false', "",
            ]))
            shared = home.parent / "shared"
            shared.mkdir(mode=0o700)
            write_build = dict(schema_version=1, builds=dict(modded=dict(
                executable=str(appserver), sha256=options.app_server_sha256,
                upstream_version="0.167.0" if governor_ui_only else "0.165.0", revision="qualified-native",
                source="local-qualified", read_schemas=[5], backend="managed")))
            (shared / "builds.json").write_text(json.dumps(write_build))
            env["CODEX_PROFILES_CONFIG"] = str(profiles)
            env["CODEX_WAKE_ACCOUNTS_CONFIG"] = str(profiles)
            env["CODEX_BUILD_UPDATE_CHECK"] = "0"
            attach("", None)
            wait(lambda: "mock-model" in capture("tui-managed-bootstrap.txt"), "modified launcher usable frontend", 60)
            wait(lambda: alias.exists(), "modified launcher managed bootstrap", 20)
            physical_boot = alias.resolve(strict=True)
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                connection.connect(str(physical_boot))
                managed_pid, managed_uid, _ = struct.unpack("3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            require(managed_uid == os.geteuid(), "managed bootstrap peer owner differs")
            require(digest(Path("/proc", str(managed_pid), "exe")) == options.app_server_sha256,
                    "managed bootstrap executable differs")
            require(os.getpgid(managed_pid) == managed_pid, "managed bootstrap must own its process group")
            native = ObservedDaemon(managed_pid)
            tmux("kill-session", "-t", "ux")
            report["modified_launcher_bootstrap"] = dict(
                launcher=str(tui), registered_backend="managed", per_session_setup=False)
        else:
            native = subprocess.Popen(
                appserver_command
                + [
                    "--listen",
                    "unix://" + str(alias),
                ]
                + ([] if options.app_server_cli else ["--session-source", "cli"]),
                cwd=workspace,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=nlog,
                stderr=nlog,
                start_new_session=True,
            )
        report.update(
            native_pid=native.pid, native_identity=process_identity(native.pid)
        )
        wait(
            lambda: alias.exists() and stat.S_ISSOCK(alias.stat().st_mode),
            "native physical socket",
            10,
        )
        physical = alias.resolve(strict=True)
        info = physical.lstat()
        require(
            info.st_uid == os.geteuid() and stat.S_ISSOCK(info.st_mode),
            "owned physical native socket required",
        )
        require(
            physical.parent.stat().st_uid == os.geteuid()
            and physical.parent.stat().st_mode & 0o077 == 0,
            "private native socket directory required",
        )
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(2)
            connection.connect(str(physical))
            pid, uid, _ = struct.unpack(
                "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            )
        require(
            pid == native.pid and uid == os.geteuid(),
            "physical peer must be this exact owned native child",
        )
        endpoint = "unix://" + str(physical)
        report["endpoint"] = endpoint

        def rpc(method, params):
            bounded()
            started = time.monotonic()
            try:
                return native_request(endpoint, str(tui), method, params, 3)
            except Exception as error:
                import traceback
                failure = dict(method=method, elapsed_seconds=time.monotonic() - started,
                    exception_type=type(error).__name__,
                    stack=traceback.format_tb(error.__traceback__, limit=6))
                report['native_rpc_failure'] = failure
                save('native-rpc-failure.json', failure)
                raise RuntimeError(f"native {method} raised {type(error).__name__} after "
                    f"{failure['elapsed_seconds']:.3f}s") from error

        def model_start_snapshot():
            # Native external_notice crosses flush_rollout before replying. This
            # absent lookup adds no notice, model work, history or usage.
            rpc(
                "thread/notice/read",
                dict(threadId=thread, eventId="qualification_model_start_flush"),
            )
            public = rpc("thread/read", dict(threadId=thread, includeTurns=True))[
                "thread"
            ]
            snapshot = owned_model_start_snapshot(public, home, thread)
            snapshot["public_turn_ids"] = sorted(turn["id"] for turn in public["turns"])
            snapshot["display_only_turn_ids"] = sorted(
                set(snapshot["public_turn_ids"]) - set(snapshot["model_turn_ids"])
            )
            return snapshot

        save(
            "policy.json",
            dict(
                version=2,
                native_caller_binding=True,
                allocations={},
                self_enrollment=dict(
                    app_server=endpoint,
                    codex_path=str(tui),
                    codex_home=str(home),
                    max_tokens=2000,
                    max_seconds=180,
                    rpc_timeout=3,
                ),
            ),
        )
        save("harness.json", dict(version=1, controllers={}))
        thread = rpc(
            "thread/start",
            dict(
                cwd=str(workspace),
                historyMode=options.history_mode,
                experimentalRawEvents=True,
            ),
        )["thread"]["id"]
        peer = rpc(
            "thread/start",
            dict(
                cwd=str(workspace),
                historyMode=options.history_mode,
                experimentalRawEvents=True,
            ),
        )["thread"]["id"]
        rpc(
            "thread/name/set",
            dict(threadId=thread, name="Owned goal-limit UX acceptance"),
        )
        for selected in (thread, peer):
            rpc(
                "thread/notice/read",
                dict(threadId=selected, eventId="qualification-materialize-only"),
            )
        peer_goal = rpc(
            "thread/goal/set",
            dict(
                threadId=peer,
                objective="Unrelated owned acceptance peer",
                status="blocked",
                tokenBudget=1000000,
            ),
        )["goal"]
        peer_before = rpc("thread/read", dict(threadId=peer, includeTurns=True))[
            "thread"
        ]
        report.update(
            thread_id=thread,
            peer_thread_id=peer,
            peer_goal_before=peer_goal,
            peer_before=peer_before,
        )
        if governor_ui_only:
            local_controller = subprocess.Popen(
                [str(cli), '--wake-root', str(root), 'control', 'server', 'run',
                 '--native-endpoint', endpoint], env=env, cwd=workspace,
                stdin=subprocess.DEVNULL, stdout=wlog, stderr=wlog, start_new_session=True)
            wait(lambda: (root / 'local-controller/connection.json').exists(), 'private governor controller')
        attach(endpoint, thread)
        wait(
            lambda: "context left" in capture("tui-initial.txt")
            or "mock-model" in capture("tui-initial.txt").lower(),
            "stock TUI attachment",
            15,
        )
        goal = rpc(
            "thread/goal/set",
            dict(
                threadId=thread,
                objective="Owned goal-limit UX journey",
                status="blocked",
                tokenBudget=1000000,
            ),
        )["goal"]
        first = rpc(
            "turn/start",
            dict(
                threadId=thread,
                input=[
                    dict(
                        type="text", text="Local transport fixture: respond READY only."
                    )
                ],
            ),
        )
        wait(
            lambda: any(
                turn["id"] == first["turn"]["id"] and turn["status"] == "completed"
                for turn in rpc(
                    "thread/read", dict(threadId=thread, includeTurns=True)
                )["thread"]["turns"]
            ),
            "first nonzero native response",
            15,
        )
        save(
            "harness.json",
            dict(version=1, controllers={thread: ["renewal-acceptance"]}),
        )

        if governor_ui_only:
            # Reuse this script's real native server, private TUI, bounded Responses
            # fixture and cleanup. No second fixture service or private history.
            def governor(verb, *extra):
                return invoke(['--wake-root', str(root), 'governor', verb,
                               'thread:' + thread, '--endpoint', endpoint, '--json', *extra])
            def ui_command(text):
                tmux('send-keys', '-t', 'ux:0.0', '-l', text)
                # Native unbracketed-paste handling suppresses Enter for 120ms.
                time.sleep(0.2)
                tmux('send-keys', '-t', 'ux:0.0', 'Enter')
            def visible(state, name):
                def current_strip():
                    footer = '\n'.join(capture(name).rstrip().splitlines()[-16:]).casefold().replace('_', ' ')
                    return ('governor · ' + state.replace('_', ' ')) in footer
                return wait(current_strip, 'native governor strip ' + state, 20)
            before_ui = model_start_snapshot()
            ui_command('/wake governor status')
            visible('disconnected', 'governor-initial.txt')
            # A native goal timestamp is guest-derived. Keep the real admission
            # guard: wait within the existing setup bound for qualified UTC to
            # cover that exact captured goal, before starting any budget window.
            from codex_wake.native_clock import snapshot as clock_snapshot
            first_clock = None
            def qualified_goal_clock():
                nonlocal first_clock
                clock = clock_snapshot()
                if first_clock is None:
                    first_clock = clock
                upper = (clock.get('utc') or {}).get('upper')
                gap = goal['createdAt'] - upper if upper is not None else None
                ready = gap is not None and gap <= 0
                save('governor-activation-clock.json', dict(initial=first_clock,
                    current=clock, native_goal_created_at=goal['createdAt'],
                    future_gap_seconds=gap, ready=ready))
                require(gap is None or gap <= 12, 'native goal is beyond the bounded qualified-clock setup window')
                return ready
            wait(qualified_goal_clock, 'qualified clock covers captured native goal')
            ui_command('/wake governor activate --token-limit 1000 --time-limit-seconds 10')
            visible('enforced', 'governor-active.txt')
            activated = governor('status')
            require(activated['usage']['used_tokens'] == 0, 'new task window charged warmup history')
            require(activated['usage']['lifetime_used_tokens'] > 0, 'lifetime history lost')
            visible('limit_reached', 'governor-limit.txt')
            stopped = governor('status')
            require(model_start_snapshot()['model_turn_ids'] == before_ui['model_turn_ids'],
                    'UI activation/status/forced stop started inference')
            ui_command('/wake governor reset --time-limit-seconds 120')
            wait(lambda: ((value := governor('status'))['revision'] > stopped['revision']
                          and value['usage']['used_tokens'] == 0), 'new reset window revision')
            ui_command('/wake governor extend --add-tokens 500 --add-seconds 30 --resume')
            wait(lambda: stream_open.is_set(), 'explicit operator continuation reached native model', seconds=20)
            resumed = governor('status')
            require(resumed['limits']['token_limit'] == 1500, 'extension did not preserve allowance')
            ui_command('/wake governor disable')
            visible('disabled', 'governor-disabled.txt')
            disabled = governor('status')
            # Explicit fixture cleanup of that one resumed turn, not a product action.
            paused = rpc('thread/goal/set', dict(threadId=thread, status='paused', origin='user'))
            require(paused['goal']['status'] == 'paused', 'explicit fixture user pause was not retained')
            for turn in rpc('thread/read', dict(threadId=thread, includeTurns=True))['thread']['turns']:
                if turn['status'] in ('inProgress', 'in_progress'):
                    rpc('turn/interrupt', dict(threadId=thread, turnId=turn['id']))
            wait(lambda: not any(turn['status'] in ('inProgress', 'in_progress') for turn in
                rpc('thread/read', dict(threadId=thread, includeTurns=True))['thread']['turns']),
                'explicitly paused fixture work is idle')
            starts_after_resume = model_start_snapshot()
            require(len(starts_after_resume['model_turn_ids']) == len(before_ui['model_turn_ids']) + 1,
                    'explicit resume did not submit exactly one native turn')
            tmux('kill-session', '-t', 'ux')
            attach(endpoint, thread)
            # Native reconnect asks whether to resume the paused goal. Its first
            # choice resumes work; select the visible Leave paused choice before
            # typing a slash command into the ordinary composer.
            wait(lambda: 'Resume paused goal?' in capture('governor-reconnect-goal-prompt.txt')
                 and 'Leave paused' in capture('governor-reconnect-goal-prompt.txt'),
                 'native reconnect paused-goal choice')
            tmux('send-keys', '-t', 'ux:0.0', 'Down', 'Enter')
            wait(lambda: 'Ask Codex to do anything' in '\n'.join(
                capture('governor-reconnect-idle.txt').rstrip().splitlines()[-16:]),
                'native reconnect composer after Leave paused')
            visible('disabled', 'governor-reconnect.txt')
            require(rpc('thread/goal/get', dict(threadId=thread))['goal']['status'] == 'paused',
                    'reconnect unpaused explicit fixture user pause')
            require(model_start_snapshot()['model_turn_ids'] == starts_after_resume['model_turn_ids'],
                    'reconnect resumed explicitly paused fixture work')
            require(governor('status')['revision'] == disabled['revision'], 'reconnect changed control revision')
            ui_command('/wake governor activate --token-limit 1500 --time-limit-seconds 120')
            visible('enforced', 'governor-reactivated.txt')
            stream_open.clear()
            ui_command('/wake governor resume')
            wait(lambda: stream_open.is_set(), 'active native work before abrupt watcher loss')
            active_before_loss = [turn['id'] for turn in
                rpc('thread/read', dict(threadId=thread, includeTurns=True))['thread']['turns']
                if turn['status'] in ('inProgress', 'in_progress')]
            require(len(active_before_loss) == 1, 'one exact active task turn required for loss probe')
            starts_before_loss = model_start_snapshot()
            from codex_wake import goal_supervision
            controller = goal_supervision._heartbeat(root / 'goal-supervision')
            watcher_pid = controller['pid']
            os.kill(watcher_pid, signal.SIGKILL)
            wait(lambda: process_identity(watcher_pid) is None, 'owned watcher shutdown')
            visible('disconnected', 'governor-watcher-loss.txt')
            wait(lambda: not any(turn['id'] in active_before_loss and
                turn['status'] in ('inProgress', 'in_progress') for turn in
                rpc('thread/read', dict(threadId=thread, includeTurns=True))['thread']['turns']),
                'native guard interrupted exact active task after SIGKILL', 20)
            require(rpc('thread/goal/get', dict(threadId=thread))['goal']['status'] == 'paused',
                    'abrupt watcher loss did not pause native task')
            require(model_start_snapshot()['model_turn_ids'] == starts_before_loss['model_turn_ids'],
                    'reconnect/reactivation/watcher loss started inference')
            if options.managed_launcher:
                guard = governor('status')['watcher']['native_guard']
                old_native_pid = native.pid
                tmux('kill-session', '-t', 'ux')
                os.killpg(old_native_pid, signal.SIGKILL)
                native.wait(timeout=5)
                native = None
                attach('', thread)
                def replacement_peer():
                    try:
                        physical = alias.resolve(strict=True)
                        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                            connection.settimeout(1)
                            connection.connect(str(physical))
                            pid, uid, _ = struct.unpack('3i', connection.getsockopt(
                                socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                        if pid != old_native_pid and uid == os.geteuid():
                            return pid, 'unix://' + str(physical)
                    except (OSError, RuntimeError):
                        return None
                replacement_pid, endpoint = wait(replacement_peer, 'managed native restart', 25)
                require(digest(Path('/proc', str(replacement_pid), 'exe')) == options.app_server_sha256,
                        'restarted native executable differs')
                native = ObservedDaemon(replacement_pid)
                rpc('thread/resume', dict(threadId=thread, approvalPolicy='never', sandbox='read-only'))
                recovered = rpc('thread/governorLease/set', dict(threadId=thread,
                    leaseId=guard['lease_id'], controllerGeneration=guard['controller_generation'],
                    enrollmentRevision=guard['enrollment_revision'], query=True))
                require(all(recovered.get(key) is value for key, value in dict(
                    supported=True, armed=False, expired=True, stopVerified=False,
                    releaseVerified=False).items()), 'recovered lease claimed fresh enforcement or stop proof')
                require(rpc('thread/goal/get', dict(threadId=thread))['goal']['status'] == 'paused',
                        'cold resume unpaused the guarded task')
                require(model_start_snapshot()['model_turn_ids'] == starts_before_loss['model_turn_ids'],
                        'native restart admitted automatic model work')
                report['native_cold_resume'] = dict(old_pid=old_native_pid,
                    replacement_pid=replacement_pid, recovered_lease=recovered,
                    paused=True, no_automatic_model_turn=True)
            require(rpc('thread/goal/get', dict(threadId=peer))['goal'] == peer_goal,
                    'governor UI changed unrelated task')
            require(len(calls) <= 3, 'governor UI localhost request cap exceeded')
            report.update(verdict='PASS_REAL_NATIVE_GOVERNOR_UI', governor_ui=True, activated=activated, stopped=stopped,
                resumed=resumed, disabled=disabled, watcher_loss=True, peer_unchanged=True,
                explicit_resume_native_turns=2, abrupt_watcher_loss_exact_turn_stopped=True,
                non_resume_ui_commands_started_inference=False,
                native_strip_and_notices=True, ui_attachments=ui_count)
            raise _ProbeComplete()

        def goal_cli(verb, *extra, expected=0):
            return invoke(
                [
                    "--wake-root",
                    str(root),
                    "goal-limits",
                    verb,
                    "--policy",
                    str(policy),
                    "--caller-thread-id",
                    thread,
                    *auth,
                    "--json",
                    *extra,
                ],
                expected,
            )

        watcher = subprocess.Popen(
            [
                str(cli),
                "--wake-root",
                str(root),
                "goal-limits",
                "watch",
                "--interval",
                ".2",
            ],
            env=env,
            cwd=workspace,
            stdin=subprocess.DEVNULL,
            stdout=wlog,
            stderr=wlog,
            start_new_session=True,
        )
        report.update(
            watcher_pid=watcher.pid,
            watcher_identity=process_identity(watcher.pid),
            goal_before=goal,
        )
        wait(
            lambda: goal_cli("show").get("controller", {}).get("fresh"),
            "fresh independent watcher",
        )
        wait(
            lambda: trusted_upper() >= goal["createdAt"],
            "qualified original native goal time",
        )
        rpc(
            "thread/goal/set",
            dict(threadId=thread, status="active", tokenBudget=1000000),
        )
        wait(
            lambda: stream_open.is_set(),
            "actual native MCP enrollment continuation",
            15,
        )

        def tool_result(name):
            read = rpc("thread/read", dict(threadId=thread, includeTurns=True))[
                "thread"
            ]
            items = [
                item
                for turn in read["turns"]
                for item in turn["items"]
                if item["type"] == "mcpToolCall"
                and item.get("tool") == name
                and item.get("status") == "completed"
            ]
            if not items:
                return None
            item = items[-1]
            save("native-tool-" + name + ".json", item)
            require(
                not item.get("error"),
                "genuine native MCP tool failed: " + json.dumps(item),
            )
            result = item.get("result") or {}
            if isinstance(result.get("structuredContent"), dict):
                return result["structuredContent"]
            for part in result.get("content", []):
                if part.get("type") == "text":
                    value = json.loads(part["text"])
                    require(
                        "error" not in value,
                        "genuine native MCP returned an error: " + json.dumps(value),
                    )
                    return value
            raise AssertionError("native MCP result content unavailable")

        enrolled = wait(
            lambda: tool_result("wake_goal_limits_set"),
            "genuine native enrollment result",
        )
        require(
            enrolled["state"] in ("armed", "checkpoint_requested"),
            "native enrollment did not arm",
        )
        require(
            "callers" not in json.loads(policy.read_text()),
            "native enrollment required a per-session caller grant",
        )
        require(
            enrolled["used_tokens"] > 0,
            "native first response must qualify nonzero original history",
        )
        startup = wait(
            lambda: (value if (value := goal_cli("show")).get("poll_ack") else None),
            "startup first poll",
        )

        def notice(kind):
            rows = goal_cli("notices")["notices"]
            return next(
                (
                    row
                    for row in reversed(rows)
                    if row["identity"]["kind"] == kind
                    and row["delivery"]["state"] == "recorded"
                ),
                None,
            )

        startup_event = wait(lambda: notice("engagement"), "native startup append")
        wait(
            lambda: "External goal watcher engaged" in capture("tui-startup.txt"),
            "visible startup card",
        )
        require(
            capture("tui-startup.txt").count(startup_event["event_id"]) == 1,
            "startup card must render once",
        )
        report.update(enrolled=enrolled, startup=startup, startup_event=startup_event)
        wait(lambda: stream_open.is_set(), "owned active native stream", 8)
        active = rpc("thread/read", dict(threadId=thread, includeTurns=True))["thread"]
        active_ids = [
            turn["id"] for turn in active["turns"] if turn["status"] == "inProgress"
        ]
        require(len(active_ids) == 1, "exactly one active native work turn required")
        before_model_starts = model_start_snapshot()
        require(
            before_model_starts["task_started_count"] == 2,
            "expected warmup and work native TaskStarted events",
        )
        if options.observation_recovery_only:
            original = goal_cli("show")
            require(original["state"] == "armed", "recovery probe must begin armed")
            backup = physical.with_name(physical.name + ".owned-fault")

            def fault_episode(label):
                require(not backup.exists(), "owned socket backup already exists")
                physical.rename(backup)
                try:
                    fault = wait(
                        lambda: value
                        if (value := goal_cli("show")).get("reason")
                        == "observation_unavailable"
                        else None,
                        label + " unavailable observation",
                        8,
                    )
                finally:
                    backup.rename(physical)
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                    connection.connect(str(physical))
                    peer_pid, peer_uid, _ = struct.unpack(
                        "3i",
                        connection.getsockopt(
                            socket.SOL_SOCKET, socket.SO_PEERCRED, 12
                        ),
                    )
                require(
                    peer_pid == native.pid and peer_uid == os.geteuid(),
                    "restored native identity changed",
                )
                stopped = wait(
                    lambda: value
                    if (value := goal_cli("show")).get("stop_proof") is True
                    and value.get("pause_observed") is True
                    else None,
                    label + " real stop proof",
                    8,
                )
                event = wait(
                    lambda: next(
                        (
                            row
                            for row in goal_cli("notices")["notices"]
                            if row["identity"]["kind"] == "stop"
                            and row["identity"]["stop_episode"]
                            == stopped["active_stop_id"]
                            and row["delivery"]["state"] == "recorded"
                        ),
                        None,
                    ),
                    label + " native notice",
                    8,
                )
                wait(
                    lambda: event["event_id"] in capture("tui-" + label + ".txt"),
                    label + " visible notice",
                    8,
                )
                retained = rpc(
                    "thread/notice/read",
                    dict(threadId=thread, eventId=event["event_id"]),
                )
                require(
                    retained.get("modelContextAvailable") is True
                    and retained.get("notice")
                    == dict(eventId=event["event_id"], text=event["text"]),
                    label + " native context unavailable",
                )
                require(
                    event["identity"]["reason"] == "observation_unavailable",
                    label + " stale reason",
                )
                return dict(
                    initial_fault=fault,
                    stopped=stopped,
                    event=event,
                    native_notice=retained,
                )

            first = fault_episode("first-observation-fault")
            report["observation_recovery"] = dict(first=first)
            turns = rpc("thread/read", dict(threadId=thread, includeTurns=True))[
                "thread"
            ]["turns"]
            require(
                any(
                    turn["id"] == active_ids[0] and turn["status"] == "interrupted"
                    for turn in turns
                ),
                "first fault did not interrupt captured turn",
            )
            recovered = goal_cli(
                "recover", "--operation-id", "owned-observation-recovery"
            )
            recovery_event = wait(
                lambda: next(
                    (
                        row
                        for row in goal_cli("notices")["notices"]
                        if row["identity"]["kind"] == "recovery"
                        and row["identity"]["stop_episode"]
                        == first["stopped"]["active_stop_id"]
                        and row["delivery"]["state"] == "recorded"
                    ),
                    None,
                ),
                "native recovery notice",
                8,
            )
            wait(
                lambda: recovery_event["event_id"]
                in capture("tui-observation-recovery.txt"),
                "visible recovery notice",
                8,
            )
            recovery_native = rpc(
                "thread/notice/read",
                dict(threadId=thread, eventId=recovery_event["event_id"]),
            )
            require(
                recovery_native.get("modelContextAvailable") is True,
                "recovery missing native context",
            )
            require(
                recovery_event["identity"]["reason"] == "observation_recovered",
                "recovery has stale reason",
            )
            require(
                recovered["state"] == "armed" and not recovered["stop_latched"],
                "recovery did not arm",
            )
            require(
                rpc("thread/goal/get", dict(threadId=thread))["goal"]["status"]
                == "paused",
                "recovery resumed native goal",
            )
            second = fault_episode("second-observation-fault")
            require(
                first["stopped"]["active_stop_id"]
                != second["stopped"]["active_stop_id"],
                "second fault reused episode",
            )
            require(
                first["event"]["event_id"] != second["event"]["event_id"],
                "second fault reused notice",
            )
            require(
                second["stopped"]["first_stop"] == first["stopped"]["first_stop"],
                "first stop rewritten",
            )
            for key in ("deadline", "token_limit", "generation", "time_limit_seconds"):
                require(
                    second["stopped"][key] == recovered[key] == original[key],
                    "recovery changed allowance: " + key,
                )
            require(
                rpc(
                    "thread/notice/read",
                    dict(threadId=thread, eventId=first["event"]["event_id"]),
                )
                == first["native_notice"],
                "first native notice rewritten",
            )
            require(
                rpc("thread/goal/get", dict(threadId=peer))["goal"] == peer_goal,
                "recovery changed peer goal",
            )
            require(
                rpc("thread/read", dict(threadId=peer, includeTurns=True))["thread"][
                    "turns"
                ]
                == peer_before["turns"],
                "recovery changed peer turns",
            )
            require(len(calls) == 3, "recovery started additional model requests")
            report["observation_recovery"].update(
                recovered=recovered,
                recovery_event=recovery_event,
                recovery_native_notice=recovery_native,
                second=second,
                peer_unchanged=True,
                original_allowance_unchanged=True,
            )
            report["verdict"] = "PASS_REAL_NATIVE_OBSERVATION_RECOVERY"
            raise _ProbeComplete
        if options.supervision_loss_only:
            before_loss = goal_cli("show")
            require(before_loss["state"] == "armed", "loss probe must begin armed")
            require(
                trusted_upper() < before_loss["deadline"] - 5,
                "loss probe must precede original checkpoint reserve",
            )
            watcher_stop_started = time.monotonic()
            watcher.terminate()
            watcher.wait(timeout=8)
            watcher_exit_elapsed = time.monotonic() - watcher_stop_started
            after_loss = goal_cli("show")
            require(after_loss["reason"] == "controller_stopped", "wrong stop reason")
            goal_after = rpc("thread/goal/get", dict(threadId=thread))["goal"]
            turns_after = rpc("thread/read", dict(threadId=thread, includeTurns=True))[
                "thread"
            ]["turns"]
            report["supervision_loss"] = dict(
                before=before_loss,
                after=after_loss,
                watcher_exit=watcher.returncode,
                watcher_exit_elapsed_seconds=watcher_exit_elapsed,
                goal_paused=goal_after["status"] == "paused",
                exact_turn_interrupted=any(
                    turn["id"] == active_ids[0] and turn["status"] == "interrupted"
                    for turn in turns_after
                ),
                replacement_started=False,
            )
            require(
                report["supervision_loss"]["goal_paused"],
                "loss did not pause native goal",
            )
            require(
                report["supervision_loss"]["exact_turn_interrupted"],
                "loss did not interrupt captured turn",
            )
            observation_end = time.monotonic() + 5
            while True:
                events = goal_cli("notices")["notices"]
                event = next(
                    (
                        row
                        for row in reversed(events)
                        if row["identity"]["kind"] == "stop"
                        and row["snapshot"]["reason"] == "controller_stopped"
                    ),
                    None,
                )
                retained = (
                    rpc(
                        "thread/notice/read",
                        dict(threadId=thread, eventId=event["event_id"]),
                    )
                    if event
                    else None
                )
                frame = capture("tui-supervision-loss.txt")
                visible = bool(event and event["event_id"] in frame)
                report["supervision_loss"].update(
                    stop_event=event, native_notice=retained, visible=visible
                )
                if visible or time.monotonic() >= observation_end:
                    break
                time.sleep(0.1)
            require(
                event and event["delivery"]["state"] == "recorded",
                "controller-loss stop notice was not delivered before watcher exit",
            )
            require(
                visible,
                "controller-loss stop notice was not visible without replacement",
            )
            require(len(calls) <= 3, "supervision-loss request cap exceeded")
            report["verdict"] = "PASS_REAL_NATIVE_SUPERVISION_LOSS"
            raise _ProbeComplete
        stopped = wait(
            lambda: (
                value if (value := goal_cli("show")).get("state") == "stopped" else None
            ),
            "real hard stop",
            40,
        )
        require(
            stopped.get("stop_proof") is True, "native pause/interrupt proof required"
        )
        require(
            rpc("thread/goal/get", dict(threadId=thread))["goal"]["status"] == "paused",
            "native goal not paused",
        )
        final_turns = rpc("thread/read", dict(threadId=thread, includeTurns=True))[
            "thread"
        ]["turns"]
        require(
            any(
                turn["id"] == active_ids[0] and turn["status"] == "interrupted"
                for turn in final_turns
            ),
            "captured native work not interrupted",
        )
        stop_event = wait(lambda: notice("stop"), "native stop append")
        wait(
            lambda: "Goal paused." in capture("tui-stop.txt"),
            "visible interrupting stop notice",
        )
        require(
            capture("tui-stop.txt").count(stop_event["event_id"]) == 1,
            "stop notice must render exactly once",
        )
        require(
            stop_event["proof"]["model_context"]["state"] == "available",
            "native stop unavailable to model context",
        )
        calls_after_stop = len(calls)
        after_model_starts = model_start_snapshot()
        require(
            after_model_starts["model_turn_ids"]
            == before_model_starts["model_turn_ids"]
            and after_model_starts["task_started_count"]
            == before_model_starts["task_started_count"]
            == 2,
            "notice delivery dispatched a fresh model turn",
        )
        report.update(
            stopped=stopped,
            stop_event=stop_event,
            active_turn_id=active_ids[0],
            http_calls_at_stop=calls_after_stop,
            model_turn_ids_before_stop=before_model_starts["model_turn_ids"],
            model_turn_ids_after_notice=after_model_starts["model_turn_ids"],
            native_model_start_snapshots=dict(
                before=before_model_starts, after_notice=after_model_starts
            ),
        )
        frozen_keys = (
            "generation",
            "deadline",
            "time_origin",
            "token_limit",
            "used_tokens",
            "token_accounting",
            "first_stop",
            "stop_turns",
            "effects",
            "reset_anchor",
            "budget_history",
        )
        before_restart = {key: deepcopy(stopped.get(key)) for key in frozen_keys}
        old_watcher = watcher
        old_generation = stopped["controller"]["generation"]
        old_watcher.terminate()
        old_watcher.wait(timeout=8)
        require(
            process_identity(old_watcher.pid) is None,
            "old watcher remains live after graceful replacement",
        )
        watcher = subprocess.Popen(
            [
                str(cli),
                "--wake-root",
                str(root),
                "goal-limits",
                "watch",
                "--interval",
                ".2",
            ],
            env=env,
            cwd=workspace,
            stdin=subprocess.DEVNULL,
            stdout=wlog,
            stderr=wlog,
            start_new_session=True,
        )
        replacement = wait(
            lambda: (
                value
                if (value := goal_cli("show")).get("controller", {}).get("fresh")
                and value["controller"]["generation"] != old_generation
                else None
            ),
            "fresh replacement watcher",
        )
        require(
            {key: replacement.get(key) for key in frozen_keys} == before_restart,
            "watcher restart changed original allowance, usage or stop history",
        )
        require(
            capture("tui-watcher-restarted.txt").count(stop_event["event_id"]) == 1,
            "watcher restart duplicated visible stop notice",
        )
        retained = rpc(
            "thread/notice/read", dict(threadId=thread, eventId=stop_event["event_id"])
        )
        require(
            retained.get("notice")
            == dict(eventId=stop_event["event_id"], text=stop_event["text"]),
            "watcher restart changed native durable stop notice",
        )
        report["watcher_restart"] = dict(
            old_pid=old_watcher.pid,
            old_exit_code=old_watcher.returncode,
            old_identity_after=process_identity(old_watcher.pid),
            new_pid=watcher.pid,
            old_generation=old_generation,
            new_generation=replacement["controller"]["generation"],
            original_budget_and_stop_history_unchanged=True,
            notice_duplicate_count=0,
        )
        tmux("kill-session", "-t", "ux")
        ui_started = False
        attach(endpoint, thread)
        wait(
            lambda: stop_event["event_id"] in capture("tui-reconnected.txt"),
            "reconnected stop transcript",
            15,
        )
        require(
            capture("tui-reconnected.txt").count(stop_event["event_id"]) == 1,
            "reconnect duplicated stop notice",
        )
        # A later operator reply must remain usable while the campaign stays stopped.
        operator_phase_started.set()
        operator_turn = rpc(
            "turn/start",
            dict(
                threadId=thread,
                input=[
                    dict(
                        type="text",
                        text="Operator status question while the campaign stays paused.",
                    )
                ],
            ),
        )["turn"]["id"]
        wait(lambda: operator_open.is_set(), "later operator stream", 8)
        observed = goal_cli("show")
        heartbeat = observed["controller"]["observed_boottime"]
        wait(
            lambda: goal_cli("show")["controller"]["observed_boottime"]
            >= heartbeat + 0.4,
            "watcher observes operator reply",
        )
        turns = rpc("thread/read", dict(threadId=thread, includeTurns=True))["thread"][
            "turns"
        ]
        require(
            any(
                turn["id"] == operator_turn and turn["status"] == "inProgress"
                for turn in turns
            ),
            "watcher interrupted later operator reply",
        )
        spent = goal_cli("show")["used_tokens"]
        proposal = wait(
            lambda: tool_result("wake_goal_limits_extend"),
            "genuine active operator MCP proposal",
            15,
        )
        row = proposal["attention"]
        accepted = invoke(
            [
                "--wake-root",
                str(root),
                "attention",
                "respond",
                *auth,
                "--request-id",
                row["request_id"],
                "--choice",
                "accept",
                "--expected-revision",
                str(row["revision"]),
                "--fingerprint",
                row["fingerprint"],
                "--json",
            ]
        )
        approved_application.update(
            proposal_id=proposal["proposal_id"], fingerprint=proposal["fingerprint"]
        )
        operator_release.set()
        extended = wait(
            lambda: tool_result("wake_goal_limits_apply_renewal"),
            "genuine active operator MCP apply",
            15,
        )
        wait(
            lambda: any(
                turn["id"] == operator_turn and turn["status"] == "completed"
                for turn in rpc(
                    "thread/read", dict(threadId=thread, includeTurns=True)
                )["thread"]["turns"]
            ),
            "later operator reply completion",
            10,
        )
        wait(
            lambda: "OPERATOR REPLY AFTER PAUSE" in capture("tui-operator-reply.txt"),
            "visible operator reply",
            10,
        )
        require(
            extended["new"]["used_tokens"] >= spent > 0,
            "extension lost nonzero cumulative usage",
        )
        require(
            rpc("thread/goal/get", dict(threadId=thread))["goal"]["status"] == "paused",
            "apply-only extension resumed native goal",
        )
        revision = wait(
            lambda: (
                value
                if (value := goal_cli("show")).get("enrollment_revision")
                == extended["new"]["revision"]
                else None
            ),
            "renewed revision first poll",
        )
        wait(
            lambda: len(
                [
                    event
                    for event in goal_cli("notices")["notices"]
                    if event["identity"]["kind"] == "engagement"
                    and event["delivery"]["state"] == "recorded"
                ]
            )
            >= 2,
            "renewed startup append",
        )
        capture("tui-extension.txt")
        report["controller_before_reset"] = wait(
            lambda: (
                value
                if (value := goal_cli("show")).get("controller", {}).get("fresh")
                and value["controller"].get("age_seconds", 999) < 1
                else None
            ),
            "fresh replacement watcher before reset",
        )["controller"]
        try:
            reset = goal_cli(
                "reset",
                "--operation-id",
                "native-reset",
                "--token-limit",
                "1000",
                "--remaining-seconds",
                "45",
                "--apply",
            )
        except AssertionError:
            # Readback only: never retry an ambiguous or held reset effect.
            report["controller_after_reset_failure"] = goal_cli("show").get(
                "controller"
            )
            raise
        reset_state = wait(
            lambda: (
                value
                if (value := goal_cli("show")).get("generation")
                != enrolled["generation"]
                and value.get("poll_ack")
                else None
            ),
            "reset new-window first poll",
        )
        require(
            reset_state["used_tokens"] == 0
            and reset_state["lifetime_used_tokens"] >= spent,
            "reset erased lifetime accounting",
        )
        require(
            rpc("thread/goal/get", dict(threadId=thread))["goal"]["status"] == "paused",
            "reset apply-only must leave native goal paused",
        )
        events = wait(
            lambda: (
                [
                    event
                    for event in goal_cli("notices")["notices"]
                    if event["identity"]["kind"] == "engagement"
                    and event["delivery"]["state"] == "recorded"
                ]
                if len(
                    [
                        event
                        for event in goal_cli("notices")["notices"]
                        if event["identity"]["kind"] == "engagement"
                        and event["delivery"]["state"] == "recorded"
                    ]
                )
                >= 3
                else None
            ),
            "reset startup append",
        )
        wait(
            lambda: capture("tui-reset.txt").count("External goal watcher engaged")
            >= 3,
            "visible startup cards for renewed revisions",
        )
        peer_after = rpc("thread/read", dict(threadId=peer, includeTurns=True))[
            "thread"
        ]
        require(
            rpc("thread/goal/get", dict(threadId=peer))["goal"] == peer_goal,
            "unrelated native peer goal changed",
        )
        require(
            peer_after["turns"] == peer_before["turns"],
            "unrelated native peer turns changed",
        )
        require(
            len(calls) <= report["http_request_cap"],
            "localhost fixture request cap exceeded",
        )
        phase_counts = {
            phase: sum(call["phase"] == phase for call in calls)
            for phase in (
                "warmup",
                "enrollment",
                "work_stream",
                "checkpoint_continuation",
                "operator_extend",
                "operator_apply",
                "operator_final",
            )
        }
        require(
            all(
                count == 1
                for phase, count in phase_counts.items()
                if phase != "checkpoint_continuation"
            ),
            "expected exactly one request for each journey phase",
        )
        require(
            phase_counts["checkpoint_continuation"]
            == (1 if options.history_mode == "paginated" else 0),
            "unexpected checkpoint continuation count for selected journey",
        )
        report.update(
            verdict="PASS_REAL_NATIVE_INSTALLED_TUI_JOURNEY",
            response_phase_counts=phase_counts,
            operator_reply_preserved=True,
            operator_turn_id=operator_turn,
            extension_proposal=proposal,
            operator_acceptance=accepted,
            extension=extended,
            extended_revision=revision,
            reset=reset,
            reset_state=reset_state,
            peer_after=peer_after,
            peer_unchanged=True,
            notification_started_no_model_turn=True,
            genuine_native_mcp_enrollment=True,
            genuine_native_mcp_operator_renewal=True,
            no_per_session_caller_grant=True,
            engagement_events=[event["event_id"] for event in events],
            ui_attachments=ui_count,
        )
    except _ProbeComplete:
        pass
    except BaseException as error:
        report.update(
            verdict="FAILED_PACKET", error=type(error).__name__ + ": " + str(error)
        )
        if ui_started:
            try:
                capture("tui-failure.txt")
            except Exception:
                pass
    finally:
        finish.set()
        operator_release.set()
        if governor_ui_only and watcher is None:
            # /wake activation starts the real supervisor itself. Adopt only
            # this root's heartbeat identity; counter producers are separate.
            from codex_wake import goal_supervision
            heartbeat = goal_supervision._heartbeat(root / 'goal-supervision')
            if heartbeat.get('process_alive'):
                try:
                    pid = int(heartbeat['pid'])
                    identity = heartbeat['identity']
                    proc = Path('/proc', str(pid))
                    argv = (proc / 'cmdline').read_bytes().split(b'\0')
                    qualified = (proc.stat().st_uid == os.geteuid()
                        and process_identity(pid) == identity
                        and str(root).encode() in argv
                        and os.getpgid(pid) == pid)
                    if qualified:
                        watcher = ObservedDaemon(pid, expected_identity=identity)
                        report['watcher_adoption'] = dict(pid=pid, identity=identity,
                            argv_root_verified=True)
                    else:
                        report.update(verdict='FAILED_PACKET',
                            cleanup_error='auto-started watcher identity/root could not be qualified')
                except (OSError, KeyError, TypeError, ValueError) as error:
                    report.update(verdict='FAILED_PACKET',
                        cleanup_error='auto-started watcher cleanup: ' + type(error).__name__)
        groups = (
            [report["watcher_restart"]["old_pid"]]
            if report.get("watcher_restart")
            else []
        )
        for pid in [
            native.pid if native else None,
            watcher.pid if watcher else None,
            local_controller.pid if local_controller else None,
            *pane_pids,
            tmux_pid,
        ]:
            if pid:
                try:
                    groups.append(os.getpgid(pid))
                except ProcessLookupError:
                    pass
        try:
            tmux("kill-server", check=False)
        except Exception:
            pass
        for name, process in (("local_controller", local_controller), ("watcher", watcher), ("native", native)):
            if process is not None:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait(timeout=3)
                report[name + "_cleanup"] = dict(
                    pid=process.pid,
                    exit_code=process.returncode,
                    identity_after=process_identity(process.pid),
                )
        if options.managed_launcher:
            updater_cleanup = []
            marker = ("CODEX_HOME=" + str(home)).encode()
            for proc in Path("/proc").iterdir():
                if not proc.name.isdigit():
                    continue
                try:
                    if (b"pid-update-loop" not in (proc / "cmdline").read_bytes()
                            or marker not in (proc / "environ").read_bytes().split(b"\0")):
                        continue
                    pid = int(proc.name)
                    identity = process_identity(pid)
                    require(digest(proc / "exe") == options.app_server_sha256,
                            "owned updater executable differs")
                    groups.append(os.getpgid(pid))
                    if process_identity(pid) == identity:
                        os.kill(pid, signal.SIGTERM)
                    until = time.monotonic() + 3
                    while process_identity(pid) == identity and time.monotonic() < until:
                        time.sleep(.05)
                    updater_cleanup.append(dict(pid=pid, identity_after=process_identity(pid)))
                except (FileNotFoundError, ProcessLookupError, PermissionError):
                    continue
            report["managed_updater_cleanup"] = updater_cleanup
        http.shutdown()
        http.server_close()
        http_thread.join(timeout=2)
        nlog.close()
        wlog.close()
        rows = []
        for line in subprocess.check_output(
            ["ps", "-eo", "pid,ppid,pgid,args"], text=True
        ).splitlines()[1:]:
            fields = line.split(None, 3)
            if len(fields) == 4 and int(fields[2]) in groups:
                rows.append(
                    dict(
                        pid=int(fields[0]),
                        ppid=int(fields[1]),
                        pgid=int(fields[2]),
                        executable=fields[3].split(None, 1)[0],
                    )
                )
        report.update(
            http_calls=deepcopy(calls),
            stream_disconnected=stream_disconnected.is_set(),
            elapsed_seconds=180 - max(0, expiry - time.monotonic()),
            commands=command_receipts,
            final_owned_process_census=rows,
        )
        if rows:
            report.update(
                verdict="FAILED_PACKET",
                cleanup_error="owned process group remains populated",
            )
        save("receipt.json", report)
        owned.cleanup()
    print(
        json.dumps(
            dict(
                verdict=report["verdict"],
                error=report.get("error"),
                http_calls=len(calls),
                receipt=str(base / "receipt.json"),
            )
        )
    )
    return (
        0
        if report["verdict"]
        in (
            "PASS_REAL_NATIVE_INSTALLED_TUI_JOURNEY",
            "PASS_REAL_NATIVE_GOVERNOR_UI",
            "PASS_REAL_NATIVE_SUPERVISION_LOSS",
            "PASS_REAL_NATIVE_OBSERVATION_RECOVERY",
        )
        else 2
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--prefix", type=Path, required=True)
    parser.add_argument(
        "--source-root", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument("--app-server", type=Path, required=True)
    parser.add_argument("--app-server-sha256", required=True)
    parser.add_argument("--app-server-cli", action="store_true")
    parser.add_argument("--tui", type=Path, required=True)
    parser.add_argument("--source-commit", help="Original commit for a hash-checked source snapshot without Git metadata")
    parser.add_argument("--managed-launcher", action="store_true", help="Launch actual registered codex-modded and let it bootstrap its account daemon")
    parser.add_argument(
        "--history-mode", choices=("legacy", "paginated"), default="legacy"
    )
    probes = parser.add_mutually_exclusive_group()
    probes.add_argument("--governor-ui-only", action="store_true", help="Qualify actual /wake controls and persistent governor UI with the existing private native fixture")
    probes.add_argument("--supervision-loss-only", action="store_true")
    probes.add_argument("--observation-recovery-only", action="store_true")
    raise SystemExit(qualify(parser.parse_args()))
