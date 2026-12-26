"""Independent bounded scheduler recovery; durable operator intent wins.

The systemd timer invokes one tick. Restart acceptance is deliberately separate
from completed poll progress and from recipient identity qualification.
"""
from contextlib import contextmanager
import fcntl
import json
import math
import os
import stat
from pathlib import Path
from uuid import uuid4

from . import measurements
from .records import WakeError


def _path(config):
    return config.state_dir / 'recovery.json'


def _private_file(fd):
    metadata = os.fstat(fd)
    if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid()
            or metadata.st_mode & 0o077):
        raise WakeError('recovery_file_not_private_regular_owned')
    return metadata


@contextmanager
def _locked(config):
    config.state_dir.mkdir(parents=True, exist_ok=True)
    path = config.state_dir / 'recovery.lock'
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        metadata = _private_file(fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        current = path.lstat()
        if (current.st_dev, current.st_ino) != (metadata.st_dev, metadata.st_ino):
            raise WakeError('recovery_lock_changed')
        yield
    finally:
        os.close(fd)


def _initial():
    return dict(version=1, intent=dict(mode='running'), attempts=0, failures=0,
                progress={}, journal=[], status='unobserved', last_tick=None,
                notified=False)


def _read(config):
    try:
        fd = os.open(_path(config), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return _initial()
    try:
        metadata = _private_file(fd)
        if metadata.st_size > 1048576:
            raise WakeError('recovery_state_oversized')
        with os.fdopen(fd, 'r', closefd=False) as handle:
            value = json.load(handle)
    finally:
        os.close(fd)
    if (not isinstance(value, dict) or value.get('version') != 1
            or not isinstance(value.get('intent'), dict)
            or value['intent'].get('mode') not in ('running', 'stopped', 'maintenance')
            or any(type(value.get(k)) is not int or value[k] < 0 for k in ('attempts', 'failures'))
            or not isinstance(value.get('progress'), dict)
            or not isinstance(value.get('journal'), list)
            or type(value.get('notified')) is not bool
            or (value.get('last_tick') is not None and not _number(value['last_tick']))
            or (value['intent']['mode'] == 'maintenance' and not _number(value['intent'].get('until')))):
        raise WakeError('recovery_state_invalid')
    return value


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _save(config, state):
    from .supervisor import _atomic_write_json
    _atomic_write_json(_path(config), state)
    incident = state.get('incident_id') or state.get('recovered_incident_id')
    if incident:
        # Keep independent incident receipts beyond the rolling status journal.
        from uuid import UUID
        identifier = str(UUID(incident))
        _atomic_write_json(config.state_dir / 'recovery-incidents' / (identifier + '.json'),
                           dict(state, incident_id=identifier))


def _event(state, status, now, **extra):
    state['status'] = status
    state['journal'] = (state['journal'] + [dict(status=status, observed_at=now, **extra)])[-100:]
    return state


def _bounds():
    lower, upper = measurements.utc_bounds()
    if not _number(lower) or not _number(upper) or lower > upper:
        raise WakeError('recovery_time_unqualified')
    return lower, upper


def set_recovery_intent(config, mode='running', seconds=900):
    if mode not in ('running', 'stopped', 'maintenance'):
        raise WakeError('recovery_intent_invalid')
    if mode == 'maintenance' and (not _number(seconds) or seconds <= 0 or seconds > 900):
        raise WakeError('maintenance_duration_must_be_at_most_900_seconds')
    with _locked(config):
        state = _read(config)
        # A stop must remain available even when time authority is unavailable.
        if mode == 'maintenance':
            if state['intent']['mode'] == 'stopped':
                raise WakeError('explicit_start_required_before_maintenance')
            _, upper = _bounds()
            intent = dict(mode=mode, until=upper + seconds)
        else:
            intent = dict(mode=mode)
        state['intent'] = intent
        if mode == 'running':
            state.update(attempts=0, failures=0, notified=False, last_tick=None)
            state.pop('incident_id', None)
            state.pop('notification', None)
        _event(state, mode, None)
        _save(config, state)
        return state


def recovery_status(config):
    try:
        with _locked(config):
            return _read(config)
    except (OSError, ValueError, TypeError, WakeError) as exc:
        return dict(status='held', reason=str(exc))


def startup_hold_reason(config):
    # State is atomically replaced. Do not wait on the watchdog's lock while
    # systemd is starting the service in response to that watchdog.
    try:
        intent = _read(config)['intent']
        if intent['mode'] == 'stopped':
            return 'explicit_stop'
        if intent['mode'] == 'maintenance' and _bounds()[0] < intent['until']:
            return 'maintenance'
    except (OSError, ValueError, TypeError, WakeError):
        return 'recovery_evidence_unavailable'
    return None


def _has_active_wake(root):
    from .records import classify_record

    # Canonical intents retain their terminal records in pending until archived.
    # Inspect the persisted status, without blocking on an invalid path.
    for directory in ('pending', 'firing'):
        for path in (root / directory).glob('*.json'):
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd, 'r', encoding='utf-8') as handle:
                    if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                        continue
                    record = json.load(handle)
                if (isinstance(record, dict) and record.get('id') == path.stem
                        and record.get('status') in ('pending', 'firing')
                        and classify_record(record) != 'hold'):
                    return True
            except (OSError, ValueError):
                continue
    return False


def _marker_generation(marker):
    # Reading the marker can update atime without changing the hold.
    info = marker.lstat()
    return info.st_dev, info.st_ino, info.st_ctime_ns, info.st_mtime_ns, info.st_size


def _observe(config, lower, upper, previous, *, expected_build=None):
    from .supervisor import iter_registry_entries
    from .recurring_schedules import ScheduleStore
    from .monitor import read_monitor_health, parse_health_time
    from .supervisor_scheduler import interrupted_root_restartable
    roots, progress, held = [], {}, []
    enrollments = {}
    for entry in iter_registry_entries(config.registry_dir):
        if entry.get('enabled'):
            root = Path(entry['wake_root']).expanduser().resolve()
            enrollments.setdefault(root, []).append(entry)

    for root, aliases in enrollments.items():
        if not (any(record['state'] == 'enabled' for record in ScheduleStore(root).records())
                or _has_active_wake(root)):
            continue
        key = str(root)
        marker = root / 'monitor-reconciliation.json'
        if marker.exists() or marker.is_symlink():
            # An alias may qualify only the generation observed for this root.
            try:
                generation = _marker_generation(marker)
                qualified = any(interrupted_root_restartable(config, alias) for alias in aliases)
                stable = generation == _marker_generation(marker)
            except OSError:
                stable = False
            if stable and qualified:
                # Demand a new supervisor poll; an earlier healthy poll cannot
                # account for the interrupted admission.
                roots.append(key)
            else:
                held.append(key)
            continue
        roots.append(key)
        health = read_monitor_health(root, config.state_dir.parent / 'monitors')
        if not isinstance(health, dict):
            continue
        if expected_build is not None and health.get('supervisor_build_digest') != expected_build:
            continue
        checked = parse_health_time(health.get('checked_at'))
        result = health.get('poll_result')
        if (checked is None or health.get('source') != 'supervisor'
                or health.get('wake_root') != key or health.get('last_error') or health.get('time_status') == 'not_observed'
                or not isinstance(result, dict) or result.get('skip_reason')):
            continue
        timestamp = checked.timestamp()
        # Never accept future evidence or freshness that depends on uncertainty.
        interval = max(float(alias.get('poll_interval') or 1) for alias in aliases)
        if timestamp > lower or upper - timestamp > max(120, interval * 2):
            continue
        progress[key] = health['checked_at']
    changed = bool(roots) and all(key in progress and (previous.get(key) is None or parse_health_time(progress[key]) > parse_health_time(previous[key])) for key in roots)
    return roots, progress, held, changed


def _notice(config, state, field, notify, event):
    # A process loss after this durable boundary leaves an explicit uncertain
    # delivery outcome. Never repeat it without operator reconciliation.
    state[field] = dict(status='outcome_unknown', incident_id=event['incident_id'])
    _save(config, state)
    try:
        receipt = notify(event)
        accepted = dict(status='accepted')
        if isinstance(receipt, dict):
            accepted['receipt'] = {key: value for key, value in receipt.items()
                if key in ('status', 'id', 'ts') and isinstance(value, (str, int, float))
                and len(str(value)) <= 256}
        state[field] = accepted
    except Exception as exc:
        state[field] = dict(status='outcome_unknown', error=type(exc).__name__)


def recovery_tick(config, runner=None, notify=None):
    """Observe once, at least 60 qualified seconds apart; never replay work."""
    from .service import systemctl
    try:
        with _locked(config):
            state = _read(config)
            if state['intent']['mode'] == 'stopped':
                return dict(state, status='stopped')
            lower, upper = _bounds()
            if state['intent']['mode'] == 'maintenance':
                if lower < state['intent']['until']:
                    return dict(state, status='maintenance')
                state['intent'] = dict(mode='running')
            if state['last_tick'] is not None and lower - state['last_tick'] < 60:
                return dict(state, status='waiting')
            state['last_tick'] = upper
            roots, progress, held, changed = _observe(config, lower, upper, state['progress'])
            state['held_roots'] = held
            if not roots:
                _event(state, 'held' if held else 'idle', upper, reason='reconciliation_required' if held else 'no_active_wake_demand')
            elif changed:
                recovered_incident = state.get('incident_id') if state['attempts'] else None
                state.update(attempts=0, failures=0, notified=False, progress=progress)
                _event(state, 'healthy', upper)
                if recovered_incident:
                    state.pop('incident_id', None)
                    state['recovered_incident_id'] = recovered_incident
                    _save(config, state)
                    if notify is not None:
                        _notice(config, state, 'recovery_notification', notify,
                            dict(incident_id=recovered_incident, service=config.name, roots=roots,
                                 reason='scheduler_progress_recovered', attempts=0))
            elif not state['attempts'] and all(key in progress for key in roots):
                # Completed evidence is still within each root's configured
                # cadence. Lack of another poll at the watchdog's faster
                # cadence is not a failure, nor is it new recovery proof.
                state['failures'] = 0
                _event(state, 'waiting_for_poll', upper)
            elif state['attempts'] >= 3:
                _event(state, 'escalated', upper, reason='recovery_attempts_exhausted')
                if not state['notified']:
                    # Commit escalation before any external callback. Ambiguous
                    # delivery is never retried automatically.
                    state['notified'] = True
                    state.setdefault('incident_id', str(uuid4()))
                    _save(config, state)
                    if notify is None:
                        state['notification'] = 'local_incident_only'
                    else:
                        _notice(config, state, 'notification', notify,
                            dict(incident_id=state['incident_id'], service=config.name, roots=roots,
                                 reason='scheduler_progress_missing', attempts=3))
            else:
                state['failures'] += 1
                if state['failures'] < 2:
                    _event(state, 'suspect', upper)
                else:
                    state['attempts'] += 1
                    state.setdefault('incident_id', str(uuid4()))
                    _event(state, 'recovering', upper, attempt=state['attempts'])
                    # Persist before dispatch: an ambiguous restart consumes its
                    # attempt and cannot turn into unbounded repeated effects.
                    _save(config, state)
                    try:
                        systemctl(['restart', config.name], runner)
                    except Exception as exc:
                        state['restart_error'] = type(exc).__name__
            _save(config, state)
            return state
    except (OSError, ValueError, TypeError, KeyError, WakeError) as exc:
        return dict(status='held', reason=str(exc))


def verify_recovery(config):
    """Read-only upgrade acceptance: fresh completed polls, never PID presence."""
    try:
        with _locked(config):
            state = _read(config)
            if state['intent']['mode'] == 'stopped':
                return dict(ready=False, intentional=True, reason='explicit_stop')
            lower, upper = _bounds()
            if state['intent']['mode'] == 'maintenance' and lower < state['intent']['until']:
                return dict(ready=False, intentional=True, reason='maintenance')
            upgrade = state.get('upgrade', {})
            anchor = upgrade.get('started_upper')
            from .supervisor import supervisor_build_digest
            roots, progress, held, changed = _observe(config, lower, upper, upgrade.get('progress', {}),
                                                    expected_build=supervisor_build_digest())
            from .monitor import parse_health_time
            changed = changed and _number(anchor) and all(
                parse_health_time(progress[key]).timestamp() > anchor for key in roots)
            return dict(ready=changed and not held, intentional=False,
                        reason='verified' if changed and not held else 'scheduler_progress_unverified',
                        roots=roots, completed_progress=progress, held_roots=held)
    except (OSError, ValueError, TypeError, KeyError, WakeError) as exc:
        return dict(ready=False, reason='recovery_evidence_unavailable', error=type(exc).__name__)


def begin_upgrade(config):
    """Persist a post-upgrade acceptance watermark before native activation."""
    with _locked(config):
        state = _read(config)
        try:
            lower, upper = _bounds()
            _, progress, _, _ = _observe(config, lower, upper, {})
        except measurements.TimeUnavailable:
            # Installing definitions is not a time-dependent authorization.
            # Without a qualified anchor verification must remain held.
            upper, progress = None, {}
        state['upgrade'] = dict(id=str(uuid4()), started_upper=upper, progress=progress)
        _save(config, state)
        return state['upgrade']
