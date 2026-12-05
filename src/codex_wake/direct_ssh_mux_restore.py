"""Explicit recovery of a destination-owned managed tmux layout."""
import os
from pathlib import Path
import re
import subprocess
import uuid

from .direct_ssh_mux import identity_path, snapshot, target, tmux
from .restore_history import digest, valid_id
from .shortcut_store import locked, read, write
from .ssh_views import ViewError, _receiver


def _directory(config):
    owner = digest([config['owner'], config['account']])
    return Path(config['_directory']) / 'direct-ssh-mux' / 'scopes' / owner / 'rebuilds'


def previous(config, layout):
    """The trusted destination receipt binds a rebuilt generation to its saved IDs."""
    try:
        value = read(_directory(config) / (digest(layout['identity']) + '.json'))
    except FileNotFoundError:
        return None
    if value['current'] != layout['identity']:
        raise ViewError('destination_mux_rebuild_receipt_changed')
    return value


def current_window(config, layout, binding):
    if digest(layout['identity']) == binding['session']:
        wanted = binding['window']
    else:
        receipt = previous(config, layout)
        if not receipt or receipt['original'] != binding['session']:
            raise ViewError('destination_mux_generation_changed')
        wanted = receipt['windows'].get(binding['window'])
    return next((w for w in layout['windows'] if w['id'] == wanted), None)


def retain(config, request):
    from .direct_ssh_receiver import inventory, scope
    refs = request.get('refs')
    if (not config.get('managed_tmux') or request.get('scope') != scope(config) or
            not isinstance(refs, list) or len(refs) != 1 or not all(valid_id(r) for r in refs)):
        raise ViewError('destination_mux_layout_unverified')
    layouts = inventory(config).get('nested_layouts', {})
    for ref in refs:
        if ref not in layouts or digest(layouts[ref]) != ref:
            raise ViewError('destination_mux_layout_changed_during_capture')
        path = _directory(config).parent / 'layouts' / (ref + '.json')
        if not path.exists():
            write(path, dict(scope=request['scope'], layout=layouts[ref]))
        pin = identity_path(config)
        try:
            current = read(pin)
        except FileNotFoundError:
            current = None
        if current != layouts[ref]['identity']:
            write(pin, layouts[ref]['identity'])
    return dict(owner=config['owner'], retained=refs)


def verify_lost(config, request):
    """A surviving linked window still owns its foreground conversations."""
    from .process import process_identity
    from .sessions import explicit_terminal_absent
    socket, _ = target(config)
    if explicit_terminal_absent(str(socket)):
        return
    nested = request['nested']
    try:
        admitted = read(_directory(config).parent / 'layouts' / (nested['layout'] + '.json'))
    except FileNotFoundError:
        raise ViewError('destination_saved_mux_layout_unavailable') from None
    layout = admitted['layout']
    if admitted['scope'] != request['scope'] or digest(layout) != nested['layout']:
        raise ViewError('destination_mux_layout_unverified')
    identity = layout['identity']
    info = socket.stat()
    if (identity['socket_identity'] != [info.st_dev, info.st_ino] or
            process_identity(identity['server_pid']) != identity['birth']):
        return
    wanted = {w['id'] for w in layout['windows']} if request.get('rebuild') is True else {nested['window']}
    if wanted.intersection(tmux(socket, 'list-windows', '-a', '-F', '#{window_id}').splitlines()):
        raise ViewError('destination_mux_window_survives_in_another_session')


def _plan(config, request):
    from .direct_ssh_receiver import THREAD
    binding = request['nested']
    try:
        admitted = read(_directory(config).parent / 'layouts' / (binding['layout'] + '.json'))
    except FileNotFoundError:
        raise ViewError('destination_saved_mux_layout_unavailable') from None
    if admitted['scope'] != request['scope']:
        raise ViewError('destination_scope_changed')
    saved = admitted['layout']
    socket, name = target(config)
    if (not isinstance(saved, dict) or digest(saved) != binding['layout']
            or digest(saved['identity']) != binding['session'] or saved['identity']['socket'] != str(socket)
            or saved['identity']['name'] != name):
        raise ViewError('destination_mux_layout_unverified')
    windows = saved['windows']
    if not 1 <= len(windows) <= 128 or sum(len(w['panes']) for w in windows) > 256:
        raise ViewError('destination_mux_capacity')
    if (len({w['id'] for w in windows}) != len(windows) or len({w['index'] for w in windows}) != len(windows)
            or sum(w['active'] is True for w in windows) != 1 or not any(w['id'] == binding['window'] for w in windows)):
        raise ViewError('destination_mux_layout_unverified')
    native = {}
    for window in windows:
        if (not re.fullmatch(r'@[0-9]+', window['id']) or type(window['index']) != int
                or not 0 <= window['index'] <= 99999 or not window['panes'] or not window['name']
                or sum(p['active'] is True for p in window['panes']) != 1
                or any(ord(c) < 32 for c in window['name'])
                or not re.fullmatch(r'[0-9a-f]{4},[0-9x,{}\[\]]+', window['layout'])):
            raise ViewError('destination_mux_layout_unverified')
        for pane in window['panes']:
            cwd = Path(pane['cwd'])
            if not cwd.is_absolute() or cwd != cwd.resolve() or not cwd.is_dir():
                raise ViewError('destination_workspace_changed')
            exact = pane.get('conversation')
            if not exact:
                continue
            if not THREAD.fullmatch(exact['thread_id']) or exact['thread_id'] in native:
                raise ViewError('destination_mux_native_ambiguous')
            result, command, _, _ = _receiver(dict(view='nested', destination=config['owner'], conversation=exact,
                allow_saved_resume=config.get('allow_saved_resume') is True,
                harness=dict(config['harness'], cwd=exact['cwd'])), resume=True)
            if not result['allowed']:
                raise ViewError('destination_exact_resume_unqualified')
            native[exact['thread_id']] = command
    if native:
        from .direct_ssh_receiver import inventory
        for row in inventory(config)['clients']:
            conversations = [row.get('conversation') or {}, *(o['conversation'] for o in row.get('candidates', []))]
            if any(exact.get('thread_id') in native for exact in conversations):
                raise ViewError('destination_presentation_already_started')
    return saved, native


def _rebuild(config, saved, native):
    socket, name = target(config)
    # Session IDs are allocated by the server. Build privately under a fresh
    # staging name, then publish only after every saved window exists.
    stage = 'wake-rebuild-' + uuid.uuid4().hex
    original = digest(saved['identity'])
    session_id = None
    windows = {}
    pending = _directory(config) / ('pending-' + original + '.json')
    if pending.exists():
        raise ViewError('destination_mux_previous_rebuild_unverified')
    write(pending, dict(original=original, stage=stage))
    try:
        for idx, window in enumerate(saved['windows']):
            target_index = str(window['index'])
            # tmux expands -n and -c as formats, including literal user titles.
            title = window['name'].replace('#', '##')
            panes = []
            for n, pane in enumerate(window['panes']):
                cwd = pane['cwd'].replace('#', '##')
                command = ['/bin/sh']
                exact = pane.get('conversation')
                if exact:
                    command = ['env', 'CODEX_HOME=' + config['harness']['codex_home'], *native[exact['thread_id']]]
                if n == 0 and idx == 0:
                    size = re.match(r'[0-9a-f]+,(\d+)x(\d+)', window['layout'])
                    if not size:
                        raise ViewError('destination_mux_layout_unverified')
                    output = tmux(socket, 'new-session', '-d', '-P', '-F', '#{session_id} #{window_id} #{pane_id}',
                                  '-x', size[1], '-y', size[2], '-s', stage, '-n', title, '-c', cwd, *command)
                    session_id, wid, pid = output.split()
                    if tmux(socket, 'display-message', '-p', '-t', wid, '#{window_index}') != target_index:
                        tmux(socket, 'move-window', '-d', '-s', wid, '-t', session_id + ':' + target_index)
                elif n == 0:
                    output = tmux(socket, 'new-window', '-d', '-P', '-F', '#{window_id} #{pane_id}',
                                  '-t', session_id + ':' + target_index, '-n', title, '-c', cwd, *command)
                    wid, pid = output.split()
                else:
                    pid = tmux(socket, 'split-window', '-d', '-P', '-F', '#{pane_id}', '-t', wid, '-c', cwd, *command)
                    tmux(socket, 'select-layout', '-t', wid, 'tiled')
                panes.append((pane, pid))
            tmux(socket, 'select-layout', '-t', wid, window['layout'])
            active = next(pid for pane, pid in panes if pane['active'])
            tmux(socket, 'select-pane', '-t', active)
            windows[window['id']] = wid
        focused = next(w['id'] for w in saved['windows'] if w['active'])
        tmux(socket, 'select-window', '-t', session_id + ':' + windows[focused])
        tmux(socket, 'rename-session', '-t', session_id, name)
        current = snapshot(config)
        if not current or current[0]['identity']['session_id'] != session_id:
            raise ViewError('destination_mux_rebuild_unverified')
        layout = current[0]
        receipt = dict(current=layout['identity'], original=original, windows=windows)
        write(_directory(config) / (digest(layout['identity']) + '.json'), receipt)
        write(identity_path(config), layout['identity'])
        pending.unlink()
        return layout
    except BaseException:
        if session_id:
            # Only the staging session we own can be rolled back. An uncertain
            # publication remains visible and will hold generation reconciliation.
            try:
                if tmux(socket, 'display-message', '-p', '-t', session_id, '#{session_name}') == stage:
                    tmux(socket, 'kill-session', '-t', session_id)
                    pending.unlink()
            except (ValueError, OSError, subprocess.SubprocessError):
                pass
        raise


def recover(config, request, verb, directory):
    from .direct_ssh_receiver import _presentation_lock, scope
    if not config.get('managed_tmux') or request.get('scope') != scope(config):
        raise ViewError('destination_scope_changed')
    nested = request['nested']
    if not valid_id(nested.get('session')) or not valid_id(nested.get('layout')) or not re.fullmatch(r'@[0-9]+', nested['window']):
        raise ViewError('destination_mux_layout_unverified')
    captured = snapshot(config)
    layout = captured[0] if captured else None
    result = dict(owner=config['owner'], nested=nested, allowed=False)
    if layout is None:
        verify_lost(config, request)
    if layout is None and request.get('rebuild') is not True:
        return dict(result, state='lost', reason='destination_mux_lost')
    if layout is None:
        if (_directory(config) / ('pending-' + nested['session'] + '.json')).exists():
            raise ViewError('destination_mux_previous_rebuild_unverified')
        saved, native = _plan(config, request)
        if verb == 'check':
            return dict(result, state='rebuild', allowed=True)
    elif not current_window(config, layout, nested):
        raise ViewError('destination_mux_window_missing')
    if verb == 'check':
        return dict(result, state='surviving', allowed=True)
    if not os.isatty(0) or not os.isatty(1):
        raise ViewError('destination_mux_interactive_terminal_required')
    fd = _presentation_lock(directory, dict(scope=request['scope'], session=nested['session'], window=nested['window']))
    try:
        with locked(_directory(config)):
            captured = snapshot(config)
            if captured is None:
                verify_lost(config, request)
                if request.get('rebuild') is not True:
                    raise ViewError('destination_mux_lost')
                saved, native = _plan(config, request)
                layout = _rebuild(config, saved, native)
            else:
                layout = captured[0]
            window = current_window(config, layout, nested)
            if not window:
                raise ViewError('destination_mux_window_missing')
            from .direct_ssh_receiver import inventory
            for client in inventory(config)['clients']:
                other = client.get('nested') or {}
                if other.get('session') == digest(layout['identity']) and other.get('window') == window['id']:
                    raise ViewError('destination_presentation_already_started')
        from .direct_ssh_window import present
        present(directory, layout, window['id'])
        return dict(result, state='detached')
    finally:
        os.close(fd)
