"""Manual recovery placement in an existing idle terminal window."""
import hashlib
import re

from .agent_resume import ResumeError as PlacementError
from .process import process_identity
from .wake_restore_placement import _idle_shell, _panes


def input_proof(terminal, row):
    """Qualify an empty visible shell prompt without retaining terminal text."""
    cursor = terminal(None, 'display-message', '-p', '-t', row['pane_id'], '#{cursor_x}\t#{cursor_y}').strip()
    x, y = cursor.split('\t')
    if not x.isdigit() or not y.isdigit():
        return None
    text = terminal(None, 'capture-pane', '-p', '-J', '-t', row['pane_id'], '-S', '0', '-E', y)
    if len(text) > 65536:
        return None
    lines = text.rstrip('\n').splitlines()
    prompt = lines[-1].rstrip() if lines else ''
    # A command draft after the prompt prevents this match. Multiple prompt
    # delimiters are ambiguous, so do not guess from the final character alone.
    if not re.search(r'[$%#❯]$', prompt) or len(re.findall(r'[$%#❯](?: |$)', prompt)) != 1:
        return None
    return dict(cursor_x=x, cursor_y=y, digest=hashlib.sha256(prompt.encode()).hexdigest())


def plan(rows, saved, cwd, terminal):
    windows = {}
    for row in rows:
        windows.setdefault(row['window_id'], []).append(row)
    assigned = saved.get('window_id')
    candidates = [panes for wid, panes in windows.items() if wid == assigned] if assigned else []
    if not candidates and not saved.get('assigned'):
        candidates = [panes for panes in windows.values() if panes[0]['window_name'] == saved['title']]
    if not candidates:
        return None
    exact = [panes for panes in candidates if int(panes[0]['window_index']) == saved['index']]
    if len(candidates) > 1:
        candidates = exact
    if len(candidates) != 1:
        raise PlacementError('restore_destination_ambiguous')
    panes = candidates[0]
    row = panes[0]
    if len(panes) != 1 or row['pane_current_path'] != cwd or not _idle_shell(dict(row, alternate_on='0')):
        raise PlacementError('restore_destination_busy')
    proof = input_proof(terminal, row)
    if proof is None:
        raise PlacementError('restore_destination_input_unqualified')
    return dict(row=row, process=process_identity(int(row['pane_pid'])), input=proof)


def _native_condition(row, proof):
    checks = {key: row[key] for key in ('session_id', 'window_id', 'pane_id', 'pane_pid', 'pane_current_command')}
    checks.update(window_panes='1', window_linked='0', pane_in_mode='0',
                  cursor_x=proof['cursor_x'], cursor_y=proof['cursor_y'])
    condition = '1'
    for key, value in checks.items():
        if not re.fullmatch(r'[a-zA-Z0-9_$@%.-]+', str(value)):
            raise PlacementError('restore_destination_changed')
        condition = '#{&&:' + condition + ',#{==:#{' + key + '},' + str(value) + '}}'
    return condition


def transfer(terminal, saved, staged, destination):
    row = destination['row']
    current = _panes(terminal, None, row['session_id'])
    locations = [p for p in current if p['pane_id'] == staged['pane_id']]
    if len(locations) != 1:
        raise PlacementError('restore_staged_client_changed')
    if locations[0]['window_id'] == staged['window_id']:
        if (row not in current or process_identity(int(row['pane_pid'])) != destination['process']
                or not _idle_shell(dict(row, alternate_on='0')) or input_proof(terminal, row) != destination['input']):
            raise PlacementError('restore_destination_changed')
        terminal(None, 'if-shell', '-F', '-t', row['pane_id'], _native_condition(row, destination['input']),
                 f"swap-pane -d -s {staged['pane_id']} -t {row['pane_id']}")
        swapped = [p for p in _panes(terminal, None, row['session_id']) if p['pane_id'] == staged['pane_id']]
        if len(swapped) != 1 or swapped[0]['window_id'] != row['window_id']:
            raise PlacementError('restore_destination_changed')
    elif locations[0]['window_id'] != row['window_id']:
        raise PlacementError('restore_staged_client_changed')
    # The staged window now contains the exact, qualified placeholder shell.
    current = _panes(terminal, None, row['session_id'])
    displaced = [p for p in current if p['window_id'] == staged['window_id']]
    if displaced and (len(displaced) != 1 or displaced[0]['pane_id'] != row['pane_id']
            or process_identity(int(displaced[0]['pane_pid'])) != destination['process']
            or not _idle_shell(dict(displaced[0], alternate_on='0'))
            or input_proof(terminal, displaced[0]) != destination['input']):
        raise PlacementError('restore_placeholder_cleanup_changed')
    if displaced:
        terminal(None, 'if-shell', '-F', '-t', row['pane_id'], _native_condition(displaced[0], destination['input']),
                 f"kill-pane -t {row['pane_id']}")
        if any(p['pane_id'] == row['pane_id'] for p in _panes(terminal, None, row['session_id'])):
            raise PlacementError('restore_placeholder_cleanup_changed')
    actual = next(p for p in _panes(terminal, None, row['session_id']) if p['pane_id'] == staged['pane_id'])
    return dict(session=saved['session'], session_id=row['session_id'], window_id=actual['window_id'],
                pane_id=actual['pane_id'], index=int(actual['window_index']), title=actual['window_name'], placeholder=None)


def launch(terminal, saved, cwd, start, destination, reserved_indices=(), retain=None):
    rows = _panes(terminal, None, '=' + saved['session'])
    occupied = {int(p['window_index']) for p in rows}
    index = max(occupied.union(reserved_indices)) + 1
    if destination is None and saved['index'] not in occupied:
        index = saved['index']
    name = destination['row']['window_name'] if destination else saved['title']
    window, pane = start(name, rows[0]['session_id'] + ':' + str(index)).split('\t')
    if not re.fullmatch(r'@\d+', window) or not re.fullmatch(r'%\d+', pane):
        raise PlacementError('live_restore_launch_identity_unverified')
    staged = dict(session=saved['session'], session_id=rows[0]['session_id'], window_id=window, pane_id=pane,
                  index=index, title=name, placeholder=None)
    actual=[row for row in _panes(terminal,None,rows[0]['session_id'])
            if row['window_id']==window and row['pane_id']==pane]
    birth=process_identity(int(actual[0]['pane_pid'])) if len(actual)==1 else None
    if birth:
        staged['staging']=dict(window_id=window,pane_id=pane,pane_pid=int(actual[0]['pane_pid']),
            start_ticks=str(birth['start_time_ticks']),boot_id=birth['boot_id'])
    if retain:
        retain(dict(staged, destination=destination))
    if not birth:raise PlacementError('restore_staging_changed')
    return transfer(terminal, saved, staged, destination) if destination else staged
