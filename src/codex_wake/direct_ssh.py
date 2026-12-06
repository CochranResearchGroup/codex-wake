"""Join a local OpenSSH connection to a destination-owned foreground terminal."""
from contextlib import closing
import base64
import functools
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import sqlite3
import struct
import subprocess
import time

from .message_owner import _private
from .message_owner_registry import environment_record
from .process import boot_id_value, process_identity
from .shortcut_store import read
from .ssh_views import _capture, ViewError


def route(root, alias, login=None):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,252}', alias):
        raise ViewError('direct_ssh_route_unregistered')
    try:
        routes = root / 'direct-ssh' / 'routes'
        if login and not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}', login):
            raise ViewError('source_ssh_account_unregistered')
        qualified = routes / (login + '@' + alias + '.json') if login else None
        config = read(qualified if qualified and qualified.exists() else routes / (alias + '.json'))
    except FileNotFoundError:
        raise ViewError('direct_ssh_route_unregistered') from None
    owner = config['owner']
    with closing(sqlite3.connect(_private(Path(config['registry'])).as_uri() + '?mode=ro', uri=True)) as db:
        record = environment_record(db, owner['host'], owner['environment'])
    if (not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}', config['account'])
            or login and login != config['account'] or not record or record['target'] != owner
            or record['transport']['destination'].rsplit('@', 1)[-1] != alias):
        raise ViewError('direct_ssh_route_changed')
    destination = record['transport']['destination']
    if '@' in destination and destination.split('@', 1)[0] != config['account']:
        raise ViewError('direct_ssh_account_changed')
    if record['kind'] in ('windows', 'windows-elevated'):
        raise ViewError('windows_destination_ssh_tty_correlation_unavailable')
    if record['kind'] not in ('linux', 'wsl'):
        raise ViewError('direct_ssh_route_changed')
    # Existing HostRegistry routes can keep their controller receiver. The
    # optional SSH-view override supports only this installed read/present CLI.
    receiver = config.get('receiver_argv') or shlex.split(record['transport']['command'])
    if (not isinstance(receiver, list) or len(receiver) != 5 or Path(receiver[0]).name != 'codex-wake'
            or receiver[1:4] != ['ssh-views', 'destination', '--config']
            or not Path(receiver[4]).is_absolute()):
        raise ViewError('direct_ssh_receiver_unregistered')
    return dict(config, registered=record['transport'], receiver_argv=receiver)


def command(config, verb, request=None):
    transport = config['registered']
    argv = [transport['executable']]
    if config.get('ssh_config'):
        argv += ['-F', str(_private(Path(config['ssh_config'])))]
    argv += ['-S', 'none', '-oBatchMode=yes', '-oStrictHostKeyChecking=yes', '-oConnectTimeout=3',
             '-l', config['account'], '-tt' if verb == 'present' else '-T', '--', transport['destination']]
    args = [verb]
    if request:
        args.append(base64.urlsafe_b64encode(json.dumps(request).encode()).decode())
    return [*argv, shlex.join([*config['receiver_argv'], *args])]


def query(config, verb, request=None):
    from .direct_ssh_observation import observations
    gate = getattr(observations.local, 'launch_gate', None)
    acquired = False
    timeout = 6
    try:
        if gate is not None:
            deadline = time.monotonic() + timeout
            acquired = gate.acquire(timeout=timeout)
            timeout = max(0., deadline - time.monotonic())
            if not acquired or timeout <= 0:
                raise subprocess.TimeoutExpired('ssh inventory resource gate', 6)
        return json.loads(_capture(command(config, verb, request), timeout=timeout, limit=1024*1024))
    except (OSError, ValueError, subprocess.SubprocessError):
        raise ViewError('direct_ssh_destination_unavailable') from None
    finally:
        if acquired:
            gate.release()


def _endpoint(raw):
    address, port = raw.split(':')
    packed = b''.join(struct.pack('=I', int(address[i:i+8], 16)) for i in range(0, len(address), 8))
    ip = ipaddress.ip_address(packed)
    return str(getattr(ip, 'ipv4_mapped', None) or ip), str(int(port, 16))


@functools.lru_cache(maxsize=2048)
def connection(pid, start_ticks, boot_id):
    proc = Path('/proc') / str(pid)
    stat = (proc / 'stat').read_text().rsplit(')', 1)[1].split()
    if (proc.stat().st_uid != os.getuid() or stat[2] != stat[5] or int(stat[4]) <= 0
            or (proc / 'fd/0').stat().st_rdev != int(stat[4])):
        raise ViewError('source_ssh_generation_changed')
    inodes = set()
    for fd in (proc / 'fd').iterdir():
        try:
            link = os.readlink(fd)
        except FileNotFoundError:
            continue
        if link.startswith('socket:['):
            inodes.add(link[8:-1])
    found = []
    for name in ('tcp', 'tcp6'):
        try:
            with (proc / 'net' / name).open() as table:
                next(table, None)
                for line in table:
                    fields = line.split()
                    if fields[3] == '01' and fields[9] in inodes:
                        found.append([*_endpoint(fields[1]), *_endpoint(fields[2])])
        except FileNotFoundError:
            continue
    if (len(found) != 1 or process_identity(pid) != dict(start_time_ticks=start_ticks, boot_id=boot_id)):
        raise ViewError('source_ssh_connection_unverified')
    return found[0]


def login_account(argv):
    """Explicit OpenSSH account, if present. Options may precede user@host."""
    users = set()
    i = 1
    while i < len(argv) and argv[i]:
        arg = argv[i]
        i += 1
        if arg == '--':
            if i >= len(argv):
                break
            arg = argv[i]
        if not arg.startswith('-'):
            if '@' in arg:
                users.add(arg.rsplit('@', 1)[0])
            break
        if arg[1:2] in set('BbcDEeFIiJLlmOopQRSWw'):
            value = arg[2:]
            if not value and i < len(argv):
                value = argv[i]
                i += 1
            if arg[1] == 'l':
                users.add(value)
            if arg[1] == 'o':
                match = re.fullmatch(r'user(?:=|\s+)(\S+)', value, re.I)
                if match:
                    users.add(match[1])
    if len(users) > 1:
        raise ViewError('source_ssh_account_ambiguous')
    return next(iter(users), None)


def source(row):
    process = row['process']
    if Path(row['executable']).name.lower() == 'ssh.exe':
        raise ViewError('windows_source_ssh_tty_correlation_unavailable')
    if Path(row['executable']).name != 'ssh':
        raise ViewError('source_ssh_process_unverified')
    return dict(connection=connection(process['pid'], process['start_ticks'], process['boot_id']),
                process=process)


def qualify_nested(payload):
    """Verify each physical layout once, then bind each client to a saved window."""
    from .restore_history import digest
    layouts = payload.get('nested_layouts', {})
    if not isinstance(layouts, dict):
        raise ViewError('destination_mux_layout_unverified')
    windows = {}
    for ref, layout in layouts.items():
        if digest(layout) != ref:
            raise ViewError('destination_mux_layout_unverified')
        identity = layout['identity']
        windows[ref] = digest(identity), layout.get('name', identity['name']), {w['id']: w for w in layout['windows']}
    live = set()
    for row in payload['clients']:
        if nested := row.get('nested'):
            ref = nested['layout']
            if ref not in windows:
                raise ViewError('destination_mux_layout_unverified')
            session, name, members = windows[ref]
            window = members.get(nested['window'])
            if nested['session'] != session or not window:
                raise ViewError('destination_mux_layout_unverified')
            row['nested'] = dict(nested, name=name, title=window['name'], index=window['index'])
            live.add(ref)
    if 'nested_layouts' in payload:
        payload['nested_layouts'] = {ref: layouts[ref] for ref in live}
    return live


class Observations:
    """One bounded polling/backoff schedule per pinned destination and account."""
    def __init__(self):
        self.entries = {}

    def get(self, config, *, force=False):
        from .direct_ssh_observation import scope_key
        key = scope_key(config)
        prior = self.entries.get(key, {})
        if not force and time.monotonic() < prior.get('next', 0):
            return prior
        result = self.probe(config, prior, remember_layouts=False)
        if len(self.entries) >= 256 and key not in self.entries:
            self.entries.pop(next(iter(self.entries)))
        self.entries[key] = result
        return result

    @staticmethod
    def probe(config, prior, *, remember_layouts=True):
        try:
            # Linux process start ticks and CLOCK_BOOTTIME use boot-relative time.
            census_ticks = int(time.clock_gettime(time.CLOCK_BOOTTIME) * os.sysconf('SC_CLK_TCK'))
            previous = {row['signature']: row for row in prior.get('payload', {}).get('clients', [])
                        if row.get('signature') and (row.get('conversation') or row.get('candidates'))}
            payload = query(config, 'inventory', list(previous)[:512])
            if not isinstance(payload, dict) or not isinstance(payload.get('clients'), list) or not all(
                    isinstance(row, dict) and isinstance(row.get('connection'), list)
                    and len(row['connection']) == 4 and isinstance(row.get('process'), dict)
                    and isinstance(row.get('tty'), str) for row in payload['clients']):
                raise ViewError('destination_response_unverified')
            for row in payload['clients']:
                signature = row.pop('previously_observed', None)
                if signature:
                    known = previous.get(signature)
                    if known and all(row.get(field) == known.get(field) for field in ('connection', 'tty', 'process')):
                        row.update({k:known[k] for k in ('signature', 'conversation', 'native_title', 'candidates') if k in known})
            scope = payload['scope']
            if (scope['owner'] != config['owner'] or scope['account'] != config['account']
                    or not isinstance(payload['clients'], list)):
                raise ViewError('destination_scope_changed')
            layouts = qualify_nested(payload)
            retained = set(prior.get('retained_layouts', ())).intersection(layouts)
            if remember_layouts and layouts - retained:
                # This second, scope-wide request runs only for a changed layout.
                # The destination independently observes it before admitting it
                # as future rebuild authority. Preview requests never retain.
                refs = sorted(layouts - retained)
                try:
                    receipt = query(config, 'retain-layouts', dict(scope=scope, refs=refs))
                except ViewError:
                    receipt = None
                if receipt == dict(owner=config['owner'], retained=refs):
                    retained.update(refs)
            from .measurements import TimeUnavailable, utc_bounds
            try:
                lower, upper = utc_bounds()
                timing = dict(verified_at=upper, verified_at_lower=lower, time_basis='stable_time')
            except TimeUnavailable:
                # Display only. Recovery always revalidates both sides.
                timing = dict(verified_at=time.time(), time_basis='guest_wall_display_only')
            result = dict(payload=payload, status='observed', delay=30, source_boot=boot_id_value(),
                          source_ticks=census_ticks, **timing)
            # Each binding carries its last *changed* verified observation.
            # A destination heartbeat alone must never create N new tab objects.
            stamps = {}
            previous_stamps = prior.get('binding_times', {})
            for client in payload['clients']:
                signature = hashlib.sha256(json.dumps([scope, client], sort_keys=True).encode()).hexdigest()
                stamps[signature] = previous_stamps.get(signature, timing)
            result['binding_times'] = stamps
            if retained:
                result['retained_layouts'] = sorted(retained)
        except (ViewError, KeyError, TypeError) as error:
            reason = str(error) if isinstance(error, ViewError) else 'destination_response_unverified'
            result = dict(prior, reason=reason, status='stale' if prior.get('payload') else 'unknown',
                          delay=min(300, max(5, prior.get('delay', 0)*2)))
        result.update(next=time.monotonic() + result['delay'], boot=boot_id_value())
        return result


def conversation(remote, title):
    from .records import _canonical_tmux_title
    title = _canonical_tmux_title(title or '')
    if remote.get('conversation'):
        if remote.get('native_title') and remote['native_title'] != title:
            return None
        return remote['conversation']
    matches = [r['conversation'] for r in remote.get('candidates', []) if r['name'] == title]
    return matches[0] if len(matches) == 1 else None


def match(observation, local, title):
    if not observation:
        raise ViewError('destination_observation_pending')
    if observation['status'] == 'unknown':
        raise ViewError(observation.get('reason', 'direct_ssh_destination_unavailable'))
    process = local['process']
    if (process['boot_id'] != observation.get('source_boot')
            or process['start_ticks'] > observation.get('source_ticks', -1)):
        raise ViewError('destination_terminal_unverified')
    payload = observation.get('payload') or {}
    rows = [r for r in payload.get('clients', []) if r['connection'] == local['connection']]
    exact = conversation(rows[0], title) if len(rows) == 1 else None
    nested = rows[0].get('nested') if len(rows) == 1 else None
    shell = len(rows) == 1 and rows[0].get('terminal_kind') == 'shell'
    if not exact and not nested and not shell:
        detail = payload.get('nested_capability', {})
        raise ViewError(detail.get('reason', 'destination_terminal_unverified') if not rows else
                        'destination_terminal_unverified')
    remote = rows[0]
    key = hashlib.sha256(json.dumps([payload['scope'], remote], sort_keys=True).encode()).hexdigest()
    timing = observation['binding_times'][key]
    if observation['status'] == 'stale':
        timing = {k:observation[k] for k in ('verified_at', 'verified_at_lower', 'time_basis') if k in observation}
    return dict(scope=payload['scope'], **({'conversation': exact} if exact else {}),
                **({'nested': nested} if nested else {}), **({'terminal_kind': 'shell'} if shell else {}), tty=remote['tty'],
                destination_process=remote['process'], source=local, **timing,
                status=observation['status'], **({'reason': observation['reason']} if observation.get('reason') else {}))


def discover(root, alias, row, title, *, schedule=False, routes=None):
    login = None
    try:
        login = login_account(row['argv'])
        key = (alias, login)
        if routes is not None and key in routes:
            config = routes[key]
            if isinstance(config, ViewError):
                raise config
        else:
            try:
                config = route(root, alias, login)
            except ViewError as error:
                if routes is not None:
                    routes[key] = ViewError(str(error))
                raise
            if routes is not None:
                routes[key] = config
        local = source(row)
        from .direct_ssh_observation import observations
        observed = observations.get(root, alias, config, schedule=schedule)
        result = match(observed, local, title)
        return dict(result, alias=alias)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as error:
        return dict(alias=alias, status='unknown', **({'login_account': login} if login else {}), reason=str(error) if isinstance(error, ViewError)
                    else 'direct_ssh_binding_unavailable')
