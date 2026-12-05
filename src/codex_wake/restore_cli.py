"""Operator-facing recovery inventory for the selected tmux server."""
import os
from pathlib import Path
import subprocess

from .cli_output import _text, emit
from .environment_roster import EnvironmentRoster
from .shortcut_store import default_root


def terminal_context():
    current = os.environ.get('TMUX', '').rsplit(',', 2)
    if len(current) == 3 and current[0]:
        pane = os.environ.get('TMUX_PANE', '')
        if pane.startswith('%') and pane[1:].isdigit():
            args = ['tmux', '-S', current[0], 'list-panes', '-a', '-f', '#{==:#{pane_id},' + pane + '}',
                    '-F', '#{session_id}\t#{session_name}']
            try:
                result = subprocess.run(args, capture_output=True, text=True, timeout=2)
                if result.returncode == 0:
                    matches = dict(line.split('\t', 1) for line in result.stdout.splitlines() if '\t' in line)
                    session = matches.get('$' + current[2])
                    if session is None and len(matches) == 1:
                        session = next(iter(matches.values()))
                    return current[0], session, True
            except (OSError, subprocess.TimeoutExpired):
                pass
        return current[0], None, True
    session = os.environ.get('BYOBU_RESTORE_SESSION')
    if not session:
        directory = Path(os.environ.get('BYOBU_SESSION_STATE_DIR') or
                         Path.home() / '.local/state/byobu-session-state')
        if directory.parent.name == 'autosave':
            directory = directory.parent.parent
        try:
            session = (directory / 'shared-session').read_text().splitlines()[0]
        except (FileNotFoundError, IndexError):
            session = None
    return None, session or 'default', False


def command(args):
    root = default_root(args.wake_root)
    snapshot = None
    if (root / 'tab-monitor' / 'snapshot.json').is_file():
        from .tab_monitor import TabMonitor
        snapshot = TabMonitor(root).status()['snapshot']
    result = EnvironmentRoster(root).inventory(snapshot)
    server, session, attached = terminal_context()
    from .restore_selection import select, selected_server
    try:
        server = server or selected_server(result['sessions'], args.session or session)
    except ValueError as error:
        emit(dict(status='invalid_selection', reason=str(error)), args)
        return 2
    if server:
        result['sessions'] = [s for s in result['sessions'] if s['server'] == server]
    result.update(default_session=session, current_session=session if attached else None, server=server)
    if args.selectors or args.title or args.session or args.all or args.preview:
        try:
            tabs = select(result['sessions'], args, session)
        except ValueError as error:
            emit(dict(status='invalid_selection', reason=str(error)), args)
            return 2
        from .restore_local import LocalRecovery
        recovery = LocalRecovery(root)
        indices = {group['workspace']: [t['index'] for t in group['tabs']] for group in result['sessions']}
        outcomes = [recovery.reconcile(tab, preview=args.preview, reserved_indices=indices[tab['workspace']])
                    for tab in tabs]
        result.pop('sessions')
        result.update(mode='preview' if args.preview else 'restore', outcomes=outcomes,
                      status='partial' if any(o['status'] in ('held', 'uncertain') for o in outcomes)
                      else 'completed')
        emit(result, args)
        return 0
    if args.as_json:
        emit(result, args)
    else:
        print(f"Host {_text(result['host'])}   Server {_text(server)}   Saved state {_text(result['selected_state'])}"
              f"   Default session {_text(session)}")
        for item in result['sessions']:
            marker = ' (current)' if attached and item['name'] == session else ''
            print(f"{_text(item['name'])}{marker}   {_text(item['observation'])}")
            for tab in item['tabs']:
                labels = []
                for pane in tab['panes']:
                    binding = pane.get('binding') or {}
                    labels.append(' '.join(str(v) for v in (pane.get('harness') or 'unknown',
                                                            binding.get('conversation_id')) if v))
                print(f"  {_text(tab['index'])}  {_text(tab['title'])}  {_text(', '.join(labels))}"
                      f"  {_text(tab['observation'])}")
    return 0
