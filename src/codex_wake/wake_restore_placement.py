"""Read and recover the saved tmux placement without replacing its old shell."""
from pathlib import Path
import os
import re

from .records import WakeError
from .errors import InventoryError


def valid_placement(saved):
    return (isinstance(saved, dict) and set(saved) == {'session', 'title', 'index'}
            and type(saved['index']) is int and 0 <= saved['index'] <= 2147483647
            and all(isinstance(saved[key], str) and saved[key] and len(saved[key]) <= 256
                    and all(ord(char) >= 32 for char in saved[key]) for key in ('session', 'title')))


def capture_terminal_binding(thread_id, profile):
    from .sessions import observe, revalidate_attachment

    socket = profile.get('tmux_socket')
    if not socket:
        return None
    snapshot = observe(endpoint=profile['app_server'], socket_path=socket, timeout=profile['timeout'])
    matches = [row for row in snapshot['sessions'] if row.get('thread_id') == thread_id]
    if (not snapshot.get('complete') or len(matches) != 1
            or any(thread_id in row.get('candidates', []) for row in snapshot['sessions'])):
        return None
    row = matches[0]
    attachments = row.get('attachments', [])
    if row.get('binding_status') not in ('metadata_matched','identity_matched') or len(attachments) != 1:
        return None
    attachment = attachments[0]
    if (attachment.get('socket') != socket or attachment.get('pane_current_path') != profile['cwd']
            or not revalidate_attachment(attachment)):
        return None
    saved = dict(session=attachment['session_name'], title=attachment['window_name'],
                 index=int(attachment['window_index']))
    if not valid_placement(saved):
        return None
    result = {'placement': saved}
    from .process import process_identity
    pid = attachment['client_pid']
    identity = process_identity(pid)
    if (identity and identity.get('boot_id')
            and identity['start_time_ticks'] == attachment['client_start_time_ticks']):
        result['terminal_origin'] = dict(pid=pid, identity=identity, pane_id=attachment['pane_id'], socket=socket)
    return result


_FIELDS = ('session_id', 'window_id', 'window_index', 'window_name', 'pane_id',
           'pane_pid', 'pane_current_path', 'pane_current_command', 'pane_tty', 'pane_in_mode',
           'alternate_on', 'window_linked')


def _panes(terminal, runtime, session):
    rendered = '\t'.join('#{' + field + '}' for field in _FIELDS)
    output = terminal(runtime, 'list-panes', '-s', '-t', session, '-F', rendered)
    rows = []
    for line in output.splitlines():
        fields = line.split('\t')
        if len(fields) != len(_FIELDS):
            raise WakeError('live_restore_terminal_inventory_unverified')
        row = dict(zip(_FIELDS, fields))
        if any(not re.fullmatch(pattern, row[key]) for key, pattern in (
                ('session_id', r'\$\d+'), ('window_id', r'@\d+'), ('pane_id', r'%\d+'),
                ('window_index', r'\d+'), ('pane_pid', r'[1-9]\d*'))):
            raise WakeError('live_restore_terminal_inventory_unverified')
        rows.append(row)
    if not rows or len({row['session_id'] for row in rows}) != 1:
        raise WakeError('live_restore_terminal_inventory_unverified')
    return rows


def _idle_shell(row):
    if (row['pane_current_command'] not in {'bash', 'dash', 'fish', 'sh', 'zsh'}
            or row['pane_in_mode'] != '0' or row['alternate_on'] != '0'
            or row['window_linked'] != '0'):
        return False
    pid = row['pane_pid']
    proc = Path('/proc') / pid
    try:
        if proc.stat().st_uid != os.geteuid():
            return False
        stat = (proc / 'stat').read_text().rsplit(')', 1)[1].split()
        return (stat[0] in ('S', 'I') and stat[2] == stat[5] == pid
                and (proc / 'fd/0').resolve(strict=True) == Path(row['pane_tty'])
                and not (proc / 'task' / pid / 'children').read_text().strip())
    except (OSError, ValueError, IndexError):
        return False


def _candidate(rows, saved, cwd, *, require_title=False):
    windows = {}
    for row in rows:
        windows.setdefault(row['window_id'], []).append(row)
    ranked = []
    for panes in windows.values():
        row = panes[0]
        title_match = row['window_name'] == saved['title']
        index_match = int(row['window_index']) == saved['index']
        if not index_match and not saved.get('unique_saved_title', True):
            continue
        if (len(panes) == 1 and row['pane_current_path'] == cwd and (title_match or (index_match and not require_title))
                and _idle_shell(row)):
            ranked.append((title_match + index_match, row))
    ranked.sort(key=lambda candidate: candidate[0], reverse=True)
    if ranked and (len(ranked) == 1 or ranked[0][0] > ranked[1][0]):
        return ranked[0][1]
    return None


def _title(rows, desired):
    taken = {row['window_name'] for row in rows}
    if desired not in taken:
        return desired
    index = 1
    while True:
        suffix = '-restored' if index == 1 else f'-restored-{index}'
        title = desired[:256 - len(suffix)] + suffix
        if title not in taken:
            return title
        index += 1



def _invocation_shell(row, target):
    """Accept only this command's ancestry, never arbitrary work in a shell."""
    from .process import process_identity
    if not target or target.get('invoker_pid') != os.getpid():
        return False
    own = process_identity(os.getpid())
    if not own or str(own['start_time_ticks']) != str(target.get('invoker_start_ticks')):
        return False
    current, chain = os.getpid(), []
    try:
        for _ in range(64):
            process = Path('/proc') / str(current)
            if process.stat().st_uid != os.geteuid():
                return False
            fields = (process / 'stat').read_text().rsplit(')', 1)[1].split()
            chain.append((current, process))
            if current == int(row['pane_pid']):
                break
            current = int(fields[1])
        else:
            return False
        for index, (pid, process) in enumerate(chain):
            children = (process / 'task' / str(pid) / 'children').read_text().split()
            expected = [] if index == 0 else [str(chain[index-1][0])]
            if children != expected:
                return False
        shell = chain[-1][1]
        fields = (shell / 'stat').read_text().rsplit(')', 1)[1].split()
        return (fields[0] in ('S', 'I') and int(fields[5]) == os.getpgrp()
                and (shell / 'fd/0').resolve(strict=True) == Path(row['pane_tty']))
    except (OSError, ValueError, IndexError):
        return False


def _manual_candidate(rows, saved, cwd):
    from .process import process_identity
    target = saved.get('restore_target')
    if target:
        matches = [row for row in rows if row['window_id'] == target['window_id'] and row['pane_id'] == target['pane_id']]
        if len(matches) != 1:
            raise InventoryError('restore_target_changed', 'restore_target_changed')
        candidate = matches[0]
        birth = process_identity(int(candidate['pane_pid']))
        if (candidate['session_id'] != target['session_id'] or int(candidate['window_index']) != target['index']
                or candidate['window_name'] != target['title'] or int(candidate['pane_pid']) != target['pane_pid']
                or not birth or str(birth['start_time_ticks']) != str(target['pane_start_ticks'])
                or birth.get('boot_id') != target.get('boot_id')):
            raise InventoryError('restore_target_changed', 'restore_target_changed')
    else:
        matches = [row for row in rows if row['window_name'] == saved['title']]
        exact = [row for row in matches if int(row['window_index']) == saved['index']]
        candidates = exact or matches
        if not candidates:
            return None
        if len(candidates) != 1:
            raise InventoryError('restore_target_ambiguous', 'restore_target_ambiguous')
        candidate = candidates[0]
    if len([row for row in rows if row['window_id'] == candidate['window_id']]) != 1:
        raise InventoryError('restore_target_multiple_panes', 'restore_target_multiple_panes')
    if (candidate['pane_in_mode'] != '0' or candidate['alternate_on'] != '0' or candidate['window_linked'] != '0'
            or not (_idle_shell(candidate) or _invocation_shell(candidate, target))):
        raise InventoryError('restore_target_busy', 'restore_target_busy')
    if not _invocation_shell(candidate, target):
        # An idle readline process may still own an unsent draft. Only the
        # explicit invoking command proves that its own prompt was submitted.
        raise InventoryError('restore_invoker_unqualified', 'Only the invoking restore command may replace this shell.')
    return candidate



def cleanup_manual_placeholder(terminal, runtime, placement, target=None):
    """Remove only a journaled displaced idle shell, with generation readback."""
    from .process import process_identity
    old = placement.get('pending_cleanup')
    if not old:
        return
    rows = _panes(terminal, runtime, placement['session_id'])
    members = [row for row in rows if row['window_id'] == old['window_id']]
    if not members:
        return
    if len(members) != 1:
        raise InventoryError('restore_placeholder_changed', 'Displaced placeholder has changed.')
    row = members[0]
    birth = process_identity(int(row['pane_pid']))
    if (row['pane_id'] != old['pane_id'] or int(row['pane_pid']) != old['pane_pid'] or not birth
            or str(birth['start_time_ticks']) != str(old['start_ticks']) or birth.get('boot_id') != old['boot_id']
            or not _invocation_shell(row, target)):
        raise InventoryError('restore_placeholder_changed', 'Displaced placeholder is not the same eligible shell.')
    checks = dict(window_id=old['window_id'], pane_id=old['pane_id'], pane_pid=str(old['pane_pid']),
                  window_panes='1', pane_current_command=row['pane_current_command'], pane_in_mode='0', alternate_on='0')
    condition = '1'
    for field, expected in checks.items():
        condition = '#{&&:' + condition + ',#{==:#{' + field + '},' + expected + '}}'
    terminal(runtime, 'if-shell', '-F', '-t', row['pane_id'], condition, 'kill-window -t ' + old['window_id'])
    final = _panes(terminal, runtime, placement['session_id'])
    if any(row['window_id'] == old['window_id'] or row['pane_id'] == old['pane_id'] for row in final):
        raise InventoryError('restore_placeholder_cleanup_unverified', 'Displaced placeholder cleanup was not observed.')


def _launch_manual(terminal, runtime, rows, saved, cwd, launch, reserved_indices, on_placement, resume_stage=None):
    import signal
    from .process import process_identity
    candidate, name, destination = plan_placement(rows, saved, cwd, reserved_indices, manual=True)
    invoking = bool(candidate and _invocation_shell(candidate, saved.get('restore_target')))
    previous = signal.getsignal(signal.SIGHUP) if invoking else None
    detached = False
    if invoking:
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
    try:
        if resume_stage is None:
            result = launch(name, rows[0]['session_id'] + ':' + str(destination))
            ids = result.split('\t')
            if len(ids) != 2 or not re.fullmatch(r'@\d+', ids[0]) or not re.fullmatch(r'%\d+', ids[1]):
                raise WakeError('live_restore_launch_identity_unverified')
            window, pane = ids
        else:
            window, pane = resume_stage['window_id'], resume_stage['pane_id']
        current = _panes(terminal, runtime, rows[0]['session_id'])
        stage_rows = [row for row in current if row['window_id'] == window]
        if len(stage_rows) != 1 or stage_rows[0]['pane_id'] != pane:
            raise InventoryError('restore_staging_changed', 'Journaled staging window changed.')
        staged = stage_rows[0]
        birth = process_identity(int(staged['pane_pid']))
        if not birth:
            raise InventoryError('restore_staging_changed', 'Journaled staging process exited.')
        stage = dict(window_id=window, pane_id=pane, pane_pid=int(staged['pane_pid']),
                     start_ticks=str(birth['start_time_ticks']), boot_id=birth.get('boot_id'))
        if resume_stage is not None and stage != resume_stage:
            raise InventoryError('restore_staging_changed', 'Journaled staging process changed.')
        # This identity is durable before any move. An interrupted caller can
        # reuse this exact client; it never gets authority to launch another.
        staged_placement = dict(phase='staged', session=saved['session'], session_id=staged['session_id'],
            window_id=window, pane_id=pane, index=int(staged['window_index']), title=staged['window_name'],
            restore_target=saved.get('restore_target'), staging=stage, placeholder=None)
        if on_placement is not None:
            on_placement(staged_placement)
        if candidate:
            original = [row for row in current if row['window_id'] != window]
            baseline = rows if resume_stage is None else [row for row in rows if row['window_id'] != window]
            if original != baseline or _manual_candidate(original, saved, cwd) != candidate:
                raise InventoryError('restore_target_changed', 'restore_target_changed')
            terminal(runtime, 'swap-pane', '-d', '-s', pane, '-t', candidate['pane_id'])
            detached = True
            current = _panes(terminal, runtime, rows[0]['session_id'])
            actual = [row for row in current if row['pane_id'] == pane]
            displaced = [row for row in current if row['pane_id'] == candidate['pane_id']]
            if (len(actual) != 1 or actual[0]['window_id'] != candidate['window_id'] or
                    len(displaced) != 1 or displaced[0]['window_id'] != window or
                    displaced[0]['pane_pid'] != candidate['pane_pid']):
                raise InventoryError('restore_placement_unverified', 'restore_placement_unverified')
            if not _invocation_shell(displaced[0], saved.get('restore_target')):
                raise InventoryError('restore_placeholder_changed', 'restore_placeholder_changed')
            row = actual[0]
        else:
            row = staged
        placement = dict(phase='swapped', session=saved['session'], session_id=row['session_id'], window_id=row['window_id'],
                         pane_id=row['pane_id'], index=int(row['window_index']), title=row['window_name'], placeholder=None)
        if candidate:
            birth = process_identity(int(candidate['pane_pid']))
            if not birth:
                raise InventoryError('restore_placeholder_changed', 'Displaced placeholder exited.')
            placement['pending_cleanup'] = dict(window_id=window, pane_id=candidate['pane_id'],
                pane_pid=int(candidate['pane_pid']), start_ticks=str(birth['start_time_ticks']), boot_id=birth.get('boot_id'))
        if on_placement is not None:
            on_placement(placement)
        cleanup_manual_placeholder(terminal, runtime, placement, saved.get('restore_target'))
        placement.pop('pending_cleanup', None)
        placement.pop('phase', None)
        return placement
    finally:
        # Once detached, a delayed PTY hangup may still arrive. This dedicated
        # restore process must finish its durable result after retiring its shell.
        if invoking and not detached:
            signal.signal(signal.SIGHUP, previous)


def plan_placement(rows, saved, cwd, reserved_indices=(), *, require_title=False, manual=False):
    candidate = _manual_candidate(rows, saved, cwd) if manual else _candidate(rows, saved, cwd, require_title=require_title)
    name = candidate['window_name'] if manual and candidate else saved['title'] if manual else _title(rows, saved['title'])
    occupied = {int(row['window_index']) for row in rows}
    destination = max(occupied.union(reserved_indices)) + 1
    if saved['index'] not in occupied and candidate is None:
        destination = saved['index']
    return candidate, name, destination


def launch_placed(terminal, runtime, saved, cwd, launch, *, reserved_indices=(), require_title=False, manual=False, on_placement=None, resume_stage=None):
    from .process import process_identity

    rows = _panes(terminal, runtime, '=' + saved['session'])
    session = rows[0]['session_id']
    candidate, name, destination = plan_placement(rows, saved, cwd, reserved_indices, require_title=require_title)
    if manual:
        return _launch_manual(terminal, runtime, rows, saved, cwd, launch, reserved_indices, on_placement, resume_stage)
    generation = process_identity(int(candidate['pane_pid'])) if candidate else None
    target = session + ':' + str(destination)
    result = launch(name, target)
    ids = result.split('\t')
    if len(ids) != 2 or not re.fullmatch(r'@\d+', ids[0]) or not re.fullmatch(r'%\d+', ids[1]):
        raise WakeError('live_restore_launch_identity_unverified')
    window, pane = ids
    current = _panes(terminal, runtime, session)
    reclaimed = None
    if candidate and generation:
        members = [row for row in current if row['window_id'] == candidate['window_id']]
        if members == [candidate] and process_identity(int(candidate['pane_pid'])) == generation and _idle_shell(candidate):
            # Stable tmux window IDs keep a racing index change from moving a
            # third window. Swapping keeps the original window and shell alive.
            checks = {
                'session_id': session,
                'window_id': candidate['window_id'],
                'window_index': candidate['window_index'],
                'window_panes': '1',
                'window_linked': '0',
                'pane_pid': candidate['pane_pid'],
                'pane_current_command': candidate['pane_current_command'],
                'pane_in_mode': '0',
                'alternate_on': '0',
            }
            condition = '1'
            for field, expected in checks.items():
                condition = '#{&&:' + condition + ',#{==:#{' + field + '},' + expected + '}}'
            focused = terminal(runtime, 'display-message', '-p', '-t', session + ':', '#{window_id}')
            if not re.fullmatch(r'@\d+', focused):
                raise WakeError('live_restore_focus_unverified')
            # A detached swap can still select its destination in tmux. Keep the
            # focus check, swap and restoration on the server's command queue.
            focus_target = session + ':' + focused
            swap = f"swap-window -d -s {window} -t {candidate['window_id']}"
            terminal(runtime, 'if-shell', '-F', '-t', candidate['pane_id'], condition,
                     f"if-shell -F -t '{focus_target}' '#{{window_active}}' "
                     f'\"{swap} ; select-window -t {focus_target}\"')
            current = _panes(terminal, runtime, session)
            shell = [row for row in current if row['pane_id'] == candidate['pane_id']]
            if len(shell) == 1 and shell[0]['window_id'] == candidate['window_id']:
                if int(shell[0]['window_index']) == destination:
                    reclaimed = dict(window_id=shell[0]['window_id'], pane_id=shell[0]['pane_id'],
                                     index=destination)
                    # The saved title belongs to the resumed conversation, not
                    # the shell displaced from its slot. Transfer it only after
                    # confirmed reclamation and without renaming another tab.
                    if (shell[0]['window_name'] == saved['title'] and not any(
                            row['window_name'] == saved['title']
                            and row['window_id'] != candidate['window_id'] for row in current)):
                        preserved = _title(current, saved['title'][:240] + '-preserved-shell')
                        terminal(runtime, 'rename-window', '-t', candidate['window_id'], preserved)
                        terminal(runtime, 'rename-window', '-t', window, saved['title'])
                        current = _panes(terminal, runtime, session)
    restored = [row for row in current if row['window_id'] == window and row['pane_id'] == pane]
    if len(restored) != 1:
        raise WakeError('live_restore_placement_readback_unverified')
    actual = restored[0]
    return dict(session=saved['session'], session_id=session, window_id=window, pane_id=pane,
                index=int(actual['window_index']), title=actual['window_name'], placeholder=reclaimed)
