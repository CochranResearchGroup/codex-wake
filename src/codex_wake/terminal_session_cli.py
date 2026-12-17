"""Human presentation and terminal-only selection over the portable session API."""
import os
import sys

from .managed_inventory import InventoryError


def sessions(owner):
    return owner.execute('tabs.session.list', {})['sessions']


def _pane_session(socket, inherited):
    """Return the session that holds this pane's tab now.

    TMUX keeps the session a pane was born in, even after its tab moves to
    another session. The inherited session is kept while it still holds the
    tab, which also covers a tab linked into several sessions. Returns None
    when the pane cannot be resolved, and '' when several other sessions hold it.
    """
    import re
    import subprocess
    pane = os.environ.get('TMUX_PANE', '')
    if not re.fullmatch(r'%[0-9]+', pane):
        return None
    def tmux(*argv):
        result = subprocess.run(['tmux', '-S', socket, *argv], capture_output=True, text=True, timeout=2)
        return result.stdout if result.returncode == 0 else ''
    try:
        window = tmux('display-message', '-p', '-t', pane, '#{window_id}').strip()
        if not re.fullmatch(r'@[0-9]+', window):
            return None
        rows = [line.split() for line in tmux('list-windows', '-a', '-F', '#{session_id} #{window_id}').splitlines()]
    except (OSError, subprocess.SubprocessError):
        return None
    holders = sorted({row[0] for row in rows if len(row) == 2 and row[1] == window})
    if not holders:
        return None
    if inherited in holders:
        return inherited
    return holders[0] if len(holders) == 1 else ''


def select_workspace(owner, selector=None, *, server=None, interactive=False):
    from .terminal_session_contract import split_selector
    selector,server=split_selector(selector,server)
    records = sessions(owner)
    if selector is not None:
        matches = [r for r in records if selector in (r['id'], r['name'], r.get('workspace'))
                   and (server is None or r['server'] == server)]
    else:
        context = os.environ.get('TMUX', '').rsplit(',', 2)
        matches = []
        if len(context) == 3:
            inherited = '$' + context[2]
            session = _pane_session(context[0], inherited)
            if session is None:
                session = inherited
            matches = [r for r in records if r['server'] == context[0]
                       and (r.get('snapshot') or {}).get('session_id') == session]
        if not matches:
            matches = [r for r in records if r.get('workspace')]
    if len(matches) != 1 and matches and interactive and sys.stdin.isatty() and sys.stderr.isatty():
        for n, record in enumerate(matches, 1):
            print(f"{n}. {record['name']} ({record['backend']}, {record['server']})", file=sys.stderr)
        print('Session number: ', end='', file=sys.stderr, flush=True)
        answer = sys.stdin.readline().strip()
        if answer.isdigit() and 1 <= int(answer) <= len(matches):
            matches = [matches[int(answer)-1]]
    if len(matches) != 1 or not matches[0].get('workspace'):
        error = InventoryError('ambiguous_target' if len(matches)>1 else 'target_not_found',
                               'Select a running terminal session with --session NAME and --server when needed.')
        error.candidates = [{k:r.get(k) for k in ('id','name','server','backend','state')} for r in matches or records]
        raise error
    return matches[0]['workspace']


def render(value):
    """Render successful session records, including journal-wrapped mutation results."""
    from .tab_result import exit_status
    if exit_status(value):return None
    current = value
    for _ in range(5):
        if not isinstance(current, dict): return None
        if 'sessions' in current or 'session' in current: break
        if isinstance(current.get('result'), dict): current = current['result']
        elif isinstance(current.get('operation'), dict): current = current['operation']
        else: return None
    records = current.get('sessions', [current['session']] if 'session' in current else [])
    from .terminal_session_summary import format_summary
    rows = [('NAME','BACKEND','SERVER','STATE','TABS','HEALTH / ACTIVITY')]
    for r in records:
        rows.append((r['name'],r['backend'],str(r.get('server','?')),r.get('state','unknown'),str(r.get('tab_count') if r.get('tab_count') is not None else '?'),
                     ' / '.join(f'{name}: {format_summary(r.get(name + "_summary"))}' for name in ('health','activity','error'))))
    widths = [max(len(row[i]) for row in rows) for i in range(6)]
    return '\n'.join('  '.join(cell.ljust(widths[i]) for i,cell in enumerate(row)).rstrip() for row in rows)
