"""Destination-owned inventory and exact native presentation for direct SSH."""
import argparse
import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
import sys
import stat

from .runtime_identity_key import codex_identity
from .process import process_identity
from .shortcut_store import private_directory, read
from .shared_app_server import SharedAppServerReader
from .ssh_views import ViewError, _receiver

THREAD = re.compile(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}')


def scope(config):
    account = pwd.getpwuid(os.geteuid()).pw_name
    if account != config['account'] or config['hostname'] != os.uname().nodename:
        raise ViewError('destination_scope_changed')
    profile = config.get('harness')
    if profile is None and config.get('managed_tmux'):
        return dict(owner=config['owner'], account=account, harness='tmux')
    home = Path(profile['codex_home'])
    executable = Path(profile['codex'])
    if (not home.is_absolute() or home != home.resolve(strict=True) or not home.is_dir()
            or home.stat().st_uid != os.geteuid() or not executable.is_absolute()
            or not executable.is_file() or not profile['endpoint'].startswith('unix:///')):
        raise ViewError('destination_harness_scope_changed')
    def generation(path):
        info = Path(path).stat()
        return [info.st_dev, info.st_ino]
    return dict(owner=config['owner'], account=account, harness='codex',
                native_account=Path(profile['codex_home']).name,
                home=profile['codex_home'], home_generation=generation(profile['codex_home']),
                executable=profile['codex'], executable_generation=[*generation(executable),
                    executable.stat().st_size, executable.stat().st_ctime_ns],
                endpoint=profile['endpoint'])


def client(process, profile):
    if process.stat().st_uid != os.geteuid() or not (process / 'exe').samefile(profile['codex']):
        return None
    pid = int(process.name)
    birth = process_identity(pid)
    env = dict(pair.split(b'=', 1) for pair in (process / 'environ').read_bytes().split(b'\0')
               if pair.startswith((b'SSH_CONNECTION=', b'SSH_TTY=', b'CODEX_HOME=', b'HOME=')))
    if b'SSH_CONNECTION' not in env or b'SSH_TTY' not in env:
        return None
    connection = env[b'SSH_CONNECTION'].decode().split()
    tty = env[b'SSH_TTY'].decode()
    if len(connection) != 4 or not re.fullmatch(r'/dev/pts/\d+', tty):
        return None
    if not (process / 'fd/0').samefile(tty):
        return None
    fields = (process / 'stat').read_text().rsplit(')', 1)[1].split()
    if fields[2] != fields[5] or int(fields[4]) != os.stat(tty).st_rdev:
        return None
    result = dict(connection=connection, tty=tty, process=dict(pid=pid, birth=birth))
    argv = [os.fsdecode(arg) for arg in (process / 'cmdline').read_bytes().split(b'\0') if arg]
    identifiers = [arg for arg in argv[argv.index('resume') + 1:] if THREAD.fullmatch(arg)] if 'resume' in argv else []
    if len(identifiers) > 1:
        return result
    identifier = identifiers[0] if identifiers else None
    from .restore_local import _client_scope
    if not _client_scope(process, dict(codex_home=profile['codex_home'], app_server=profile['endpoint']), identifier):
        return None
    if birth and process_identity(pid) == birth:
        result['candidate'] = dict(id=identifier, cwd=str((process / 'cwd').resolve(strict=True)))
    return result


def _ssh_processes():
    """Walk this listener's children only; unrelated SSH services are out of scope."""
    pid, listener = os.getpid(), None
    while pid > 1:
        process = Path('/proc') / str(pid)
        name = (process / 'comm').read_text().strip()
        if name in ('sshd', 'sshd-session', 'sshd-auth'):
            listener = pid
        elif listener is not None:
            break
        pid = int((process / 'stat').read_text().rsplit(')', 1)[1].split()[1])
    if listener is None:
        raise ViewError('destination_ssh_listener_unverified')
    pending = [listener]
    visited = set()
    while pending:
        pid = pending.pop()
        if pid in visited:
            continue
        visited.add(pid)
        if len(visited) > 16384:
            raise ViewError('destination_inventory_capacity')
        process = Path('/proc') / str(pid)
        try:
            children = (process / 'task' / str(pid) / 'children').read_text().split()
        except FileNotFoundError:
            continue
        pending.extend(int(child) for child in children)
        yield process


def _named_loaded_threads(reader, loaded):
    """One paginated destination census shared by all anonymous foreground clients."""
    found = {}
    cursor = None
    for _ in range(20):
        page = reader.request('thread/list', dict(cursor=cursor, limit=100, archived=False))
        for thread in page['data']:
            if thread['id'] in loaded:
                found[thread['id']] = thread
        if found.keys() == loaded:
            break
        cursor = page.get('nextCursor')
        if not cursor:
            break
    # A missing loaded thread may have the same title as a visible thread.
    if found.keys() != loaded:
        return []
    options = []
    for identifier in sorted(found):
        thread = found[identifier]
        if thread.get('name'):
            namespace, thread_id, cwd = codex_identity(thread, reader.server_metadata)
            options.append(dict(name=thread['name'], conversation=dict(namespace=namespace, thread_id=thread_id, cwd=cwd)))
    return options


def inventory(config, seen=()):
    profile = config.get('harness')
    owner = scope(config)
    rows = []
    mux_processes = set() if config.get('managed_tmux') else None
    for process in _ssh_processes():
        if mux_processes is not None:
            mux_processes.add(int(process.name))
        if profile is None:
            continue
        try:
            row = client(process, profile)
        except (FileNotFoundError, ProcessLookupError):
            continue
        except PermissionError:
            try:
                if ((process / 'comm').read_text().strip() == Path(profile['codex']).name[:15]
                        and process.stat().st_uid == os.geteuid()):
                    raise ViewError('destination_client_unobservable')
            except FileNotFoundError:
                pass
            continue
        if row:
            rows.append(row)
    candidates = [row for row in rows if row.get('candidate')]
    if candidates:
        with SharedAppServerReader(profile['endpoint'], timeout=4) as reader:
            if reader.server_metadata.get('codexHome') != profile['codex_home']:
                raise ViewError('destination_home_changed')
            loaded = set()
            cursor = None
            for _ in range(100):
                page = reader.request('thread/loaded/list', dict(cursor=cursor, limit=100))
                loaded.update(page['data'])
                cursor = page.get('nextCursor')
                if not cursor:
                    break
            metadata = {}
            anonymous_options = None
            for row in candidates:
                candidate = row.pop('candidate')
                process = row['process']
                if process_identity(process['pid']) != process['birth']:
                    continue
                if candidate['id']:
                    ids = [candidate['id']] if candidate['id'] in loaded else []
                else:
                    # Anonymous native launches require an independent title/cwd
                    # match at the source terminal; a lone thread is insufficient.
                    if anonymous_options is None:
                        anonymous_options = _named_loaded_threads(reader, loaded) if 0 < len(loaded) <= 256 else []
                    options = [opt for opt in anonymous_options if opt['conversation']['cwd'] == candidate['cwd']]
                    if options:
                        signature = hashlib.sha256(json.dumps([owner, row, candidate, options], sort_keys=True).encode()).hexdigest()
                        row.update(signature=signature, candidates=options)
                    continue
                if not ids:
                    continue
                # An unchanged client needs only the destination-wide membership
                # check. The source may reuse only metadata it verified for this
                # exact process, terminal, connection, cwd, thread and scope.
                digest = hashlib.sha256(json.dumps([owner, row, candidate, ids], sort_keys=True).encode()).hexdigest()
                if digest in seen:
                    row['previously_observed'] = digest
                    continue
                options = []
                for thread_id in ids:
                    if thread_id not in metadata:
                        thread = reader.read_thread(thread_id)
                        namespace, identifier, cwd = codex_identity(thread, reader.server_metadata)
                        metadata[thread_id] = dict(name=thread.get('name'), conversation=dict(
                            namespace=namespace, thread_id=identifier, cwd=cwd))
                    option = metadata[thread_id]
                    if option['conversation']['cwd'] == candidate['cwd']:
                        options.append(option)
                if candidate['id'] and len(options) == 1:
                    row.update(signature=digest, conversation=options[0]['conversation'],
                               native_title=options[0]['name'])
    result = dict(scope=owner, clients=rows)
    if mux_processes is not None:
        from .direct_ssh_mux import discover
        try:
            layouts, attached = discover(config, mux_processes)
        except (OSError, ValueError, TypeError, subprocess.SubprocessError) as error:
            result['nested_capability'] = dict(status='unavailable', reason=str(error) if isinstance(error, ViewError)
                                               else 'destination_mux_unavailable')
        else:
            result['nested_layouts'] = layouts
            rows.extend(attached)
    return result


def _presentation_lock(directory, request):
    key = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
    path = private_directory(directory / 'direct-ssh-present') / (key + '.lock')
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ViewError('destination_presentation_lock_unavailable')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ViewError('destination_presentation_already_started') from None
        # The terminal client keeps the lock through exec. A second source
        # racing discovery cannot start another presentation in this scope.
        os.set_inheritable(fd, True)
    except BaseException:
        os.close(fd)
        raise
    return fd


def native(config, request, verb, directory):
    if not config.get('harness'):
        raise ViewError('destination_native_harness_unavailable')
    if request['scope'] != scope(config):
        raise ViewError('destination_scope_changed')
    exact = request['conversation']
    if set(exact) != {'namespace', 'thread_id', 'cwd'} or not THREAD.fullmatch(exact['thread_id']):
        raise ViewError('invalid_exact_conversation')
    frame = dict(view='direct', destination=config['owner'], conversation=exact,
                 allow_saved_resume=config.get('allow_saved_resume') is True,
                 harness=dict(config['harness'], cwd=exact['cwd']))
    result, argv, cwd, env = _receiver(frame, resume=True)
    if verb == 'present':
        if not result['allowed'] or not sys.stdin.isatty() or not sys.stdout.isatty():
            raise ViewError('remote_presentation_not_authorized')
        fd = _presentation_lock(directory, request)
        try:
            current = inventory(config)
            for row in current['clients']:
                if row.get('conversation') == exact or any(
                        option['conversation'] == exact for option in row.get('candidates', [])):
                    raise ViewError('destination_presentation_already_started')
            os.chdir(cwd)
            os.execve(argv[0], argv, env)
        finally:
            os.close(fd)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(prog='codex-wake ssh-views destination')
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('verb', choices=('inventory', 'retain-layouts', 'check', 'present'))
    parser.add_argument('request', nargs='?')
    args = parser.parse_args(argv)
    try:
        config = read(args.config)
        config['_directory'] = args.config.parent
        scope(config)
        if args.verb == 'inventory':
            seen = json.loads(base64.urlsafe_b64decode(args.request)) if args.request else []
            if (not isinstance(seen, list) or len(seen) > 512
                    or any(not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value) for value in seen)):
                raise ViewError('invalid_observation_references')
            result = inventory(config, set(seen))
        else:
            if not args.request or len(args.request) > 16384:
                raise ViewError('invalid_exact_conversation')
            request = json.loads(base64.urlsafe_b64decode(args.request))
            if args.verb == 'retain-layouts':
                from .direct_ssh_mux_restore import retain
                result = retain(config, request)
            elif 'nested' in request:
                from .direct_ssh_mux_restore import recover
                try:
                    result = recover(config, request, args.verb, args.config.parent)
                except ViewError as error:
                    if args.verb != 'check':
                        raise
                    result = dict(owner=config['owner'], nested=request['nested'], state='held',
                                  allowed=False, reason=str(error))
            else:
                result = native(config, request, args.verb, args.config.parent)
        encoded = json.dumps(result)
        if len(encoded) > 1024 * 1024:
            raise ViewError('destination_inventory_capacity')
        print(encoded)
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(json.dumps(dict(status='held', reason=str(error) if isinstance(error, ViewError)
                              else 'destination_observation_unavailable')), file=sys.stderr)
        return 2
