"""Destination-owned managed tmux inventory for ordinary SSH client views."""
import os
from pathlib import Path
import re
import stat
import subprocess
import time

from .process import process_identity
from .restore_history import digest
from .shortcut_store import read
from .ssh_views import ViewError


def target(config):
    profile = config['managed_tmux']
    socket = Path(profile['socket'])
    name = profile['session']
    if (not socket.is_absolute() or socket != socket.resolve()
            or not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_-]{0,95}', name)):
        raise ViewError('destination_mux_profile_unqualified')
    info = socket.parent.stat()
    if info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ViewError('destination_mux_directory_unqualified')
    if socket.exists():
        info = socket.lstat()
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid():
            raise ViewError('destination_mux_socket_unqualified')
    return socket, name


def tmux(socket, *args):
    result = subprocess.run(['tmux', '-f', '/dev/null', '-S', str(socket), *args], capture_output=True,
                            check=True, timeout=3, text=True)
    if len(result.stdout) > 1024 * 1024:
        raise ViewError('destination_mux_capacity')
    return result.stdout.rstrip('\n')


def rows(socket, args, fields):
    output = tmux(socket, *args, '-F', '\t'.join('#{' + key + '}' for key in fields))
    result = []
    for line in output.splitlines():
        values = line.split('\t')
        if len(values) != len(fields):
            raise ViewError('destination_mux_ambiguous_metadata')
        result.append(dict(zip(fields, values)))
    return result


def identity_path(config):
    socket, name = target(config)
    key = digest([config['owner'], config['account'], str(socket), name])
    return Path(config['_directory']) / 'direct-ssh-mux' / 'managed' / (key + '.json')


def snapshot(config, *, native=False):
    """One full layout per managed session, independent of its attached clients."""
    socket, name = target(config)
    from .sessions import explicit_terminal_absent
    if explicit_terminal_absent(str(socket)):
        return None
    sessions = rows(socket, ['list-sessions'], ['session_name', 'session_id', 'session_group', 'pid'])
    pid = int(sessions[0]['pid']) if sessions else 0
    birth = process_identity(pid)
    if not birth or not birth.get('boot_id'):
        raise ViewError('destination_mux_generation_unavailable')
    info = socket.stat()
    socket_generation = [info.st_dev, info.st_ino]
    session = next((row for row in sessions if row['session_name'] == name), None)
    if config.get('_directory'):
        try:
            pinned = read(identity_path(config))
        except FileNotFoundError:
            pinned = {}
        if (pinned.get('birth') == birth and pinned.get('server_pid') == pid
                and pinned.get('socket_identity') == socket_generation):
            session = next((row for row in sessions if row['session_id'] == pinned['session_id']), session)
    if session is None:
        return None
    identity = dict(socket=str(socket), name=name, server_pid=pid, birth=birth,
                    socket_identity=socket_generation, session_id=session['session_id'])
    fields = ['window_id', 'window_index', 'window_name', 'window_layout', 'window_active',
              'pane_id', 'pane_index', 'pane_current_path', 'pane_active', 'pane_tty', 'pane_title', 'pane_pid']
    panes = rows(socket, ['list-panes', '-s', '-t', session['session_id']], fields)
    conversations = native_bindings(config['harness'], panes) if native and config.get('harness') else {}
    windows = {}
    for pane in panes:
        wid = pane['window_id']
        if not re.fullmatch(r'@[0-9]+', wid) or not re.fullmatch(r'%[0-9]+', pane['pane_id']):
            raise ViewError('destination_mux_unqualified_id')
        window = windows.setdefault(wid, dict(id=wid, index=int(pane['window_index']),
            name=pane['window_name'], layout=pane['window_layout'], active=pane['window_active'] == '1', panes=[]))
        window['panes'].append(dict(id=pane['pane_id'], index=int(pane['pane_index']),
            cwd=pane['pane_current_path'], active=pane['pane_active'] == '1',
            **({'conversation': conversations[pane['pane_tty']]} if pane['pane_tty'] in conversations else {})))
    if not windows or len(panes) > 512:
        raise ViewError('destination_mux_capacity')
    layout = dict(identity=identity, name=session['session_name'], windows=list(windows.values()))
    # A grouped Byobu frontend shares physical windows but has independent focus.
    aliases = {item['session_id'] for item in sessions if item == session or
               session['session_group'] and session['session_group'] == item['session_group']}
    clients = rows(socket, ['list-clients'], ['client_pid', 'client_tty', 'session_id', 'window_id'])
    current = socket.stat()
    if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino) or process_identity(pid) != birth:
        raise ViewError('destination_mux_generation_changed')
    return layout, [c for c in clients if c['session_id'] in aliases and c['window_id'] in windows]


def ssh_terminal(process):
    """Require a foreground process and both SSH terminal and transport evidence."""
    if process.stat().st_uid != os.geteuid():
        return None
    pid = int(process.name)
    birth = process_identity(pid)
    env = dict(pair.split(b'=', 1) for pair in (process / 'environ').read_bytes().split(b'\0')
               if pair.startswith((b'SSH_CONNECTION=', b'SSH_TTY=')))
    tty = os.fsdecode(env.get(b'SSH_TTY', b''))
    connection = os.fsdecode(env.get(b'SSH_CONNECTION', b'')).split()
    if len(connection) != 4 or not re.fullmatch(r'/dev/pts/\d+', tty):
        return None
    fields = (process / 'stat').read_text().rsplit(')', 1)[1].split()
    if (fields[2] != fields[5] or int(fields[4]) != os.stat(tty).st_rdev
            or not birth or not (process / 'fd/0').samefile(tty) or process_identity(pid) != birth):
        return None
    return dict(connection=connection, tty=tty, process=dict(pid=pid, birth=birth))


def discover(config, processes):
    captured = snapshot(config, native=True)
    if captured is None:
        return {}, []
    layout, clients = captured
    ref = digest(layout)
    result = []
    for item in clients:
        pid = int(item['client_pid'])
        if not item['client_tty'] and config.get('_directory'):
            from .direct_ssh_window import identify
            found = identify(config['_directory'], item, processes)
            if found:
                row, record = found
                if record['identity'] == layout['identity'] and any(w['id'] == record['window'] for w in layout['windows']):
                    row['nested'] = dict(session=digest(layout['identity']), layout=ref, window=record['window'])
                    result.append(row)
            continue
        if pid not in processes:
            continue
        try:
            row = ssh_terminal(Path('/proc') / str(pid))
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
        if row and row['tty'] == item['client_tty']:
            row['nested'] = dict(session=digest(layout['identity']), layout=ref, window=item['window_id'])
            result.append(row)
    from .direct_ssh_mux_restore import previous
    receipt = previous(config, layout) if config.get('_directory') else None
    for row in result:
        if receipt:
            prior = [old for old, new in receipt['windows'].items() if new == row['nested']['window']]
            if len(prior) == 1:
                row['nested']['previous'] = dict(session=receipt['original'], window=prior[0])
        window = next(w for w in layout['windows'] if w['id'] == row['nested']['window'])
        active = next((p for p in window['panes'] if p['active']), {})
        if active.get('conversation'):
            row['conversation'] = active['conversation']
    return {ref: layout}, result


def native_bindings(profile, panes):
    """Read native metadata in pages shared by all the window panes."""
    from .direct_ssh_receiver import THREAD
    from .records import _canonical_tmux_title
    from .tab_traits import _processes
    from .restore_local import _client_scope
    from .runtime_identity_key import codex_identity
    from .shared_app_server import SharedAppServerReader, SharedSourceError

    deadline = time.monotonic() + 2
    candidates = {}
    for pane in panes:
        tty = pane['pane_tty']
        try:
            shell = Path('/proc') / pane['pane_pid']
            foreground = int((shell / 'stat').read_text().rsplit(')', 1)[1].split()[5])
            if foreground <= 0:
                continue
            tasks, complete = _processes(foreground, deadline)
            possible = [r for r in tasks if Path(r['executable']).samefile(profile['codex'])]
            if not complete or len(possible) != 1:
                continue
            pid = possible[0]['pid']
            ticks = possible[0]['process']['start_ticks']
            process = Path('/proc') / str(pid)
            if (not (process / 'exe').samefile(profile['codex']) or
                    process.stat().st_uid != os.geteuid() or not (process / 'fd/0').samefile(tty)):
                continue
            fields = (process / 'stat').read_text().rsplit(')', 1)[1].split()
            if fields[2] != fields[5] or int(fields[4]) != os.stat(tty).st_rdev:
                continue
            args = [os.fsdecode(arg) for arg in (process / 'cmdline').read_bytes().split(b'\0') if arg]
            ids = [a for a in args[args.index('resume')+1:] if THREAD.fullmatch(a)] if 'resume' in args else []
            if len(ids) > 1:
                continue
            thread = ids[0] if ids else None
            if not _client_scope(process, dict(codex_home=profile['codex_home'], app_server=profile['endpoint']), thread):
                continue
            candidates[tty] = (pid, ticks, thread, _canonical_tmux_title(pane['pane_title']),
                               str((process / 'cwd').resolve(strict=True)))
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
    if not candidates:
        return {}
    try:
        with SharedAppServerReader(profile['endpoint'], timeout=3) as reader:
            if reader.server_metadata.get('codexHome') != profile['codex_home']:
                return {}
            # Use the batch history page, then verify loaded membership. An
            # incomplete census cannot establish uniqueness for anonymous clients.
            def pages(method, parameters, wanted=None):
                values = []
                cursor = None
                for _ in range(10):
                    page = reader.request(method, dict(parameters, cursor=cursor, limit=100))
                    values.extend(page['data'])
                    if wanted is not None:
                        wanted.difference_update(row['id'] for row in page['data'])
                        if not wanted:
                            return values
                    cursor = page.get('nextCursor')
                    if not cursor:
                        return values
                if wanted is not None and len(wanted) <= 256:
                    values.extend(reader.read_thread(identifier) for identifier in sorted(wanted))
                    return values
                raise ViewError('destination_mux_native_capacity')
            loaded = set(pages('thread/loaded/list', {}))
            explicit = {entry[2] for entry in candidates.values()}
            wanted = loaded.copy() if None in explicit else explicit.intersection(loaded)
            histories = pages('thread/list', dict(archived=False), wanted) if wanted else []
            options = []
            for thread in histories:
                if thread['id'] in loaded:
                    namespace, identifier, cwd = codex_identity(thread, reader.server_metadata)
                    options.append((thread.get('name'), dict(namespace=namespace, thread_id=identifier, cwd=cwd)))
    except (OSError, ValueError, KeyError, SharedSourceError):
        return {}
    result = {}
    for tty, (pid, ticks, identifier, title, cwd) in candidates.items():
        matches = [exact for name, exact in options if exact['cwd'] == cwd and
                   (exact['thread_id'] == identifier if identifier else bool(title) and name == title)]
        birth = process_identity(pid) or {}
        if len(matches) == 1 and birth.get('start_time_ticks') == ticks:
            result[tty] = matches[0]
    return result
