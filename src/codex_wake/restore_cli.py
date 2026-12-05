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
            args = ['tmux', '-S', current[0], 'display-message', '-p', '-t', pane, '#{session_name}']
            try:
                result = subprocess.run(args, capture_output=True, text=True, timeout=2)
                if result.returncode == 0 and result.stdout.strip():
                    return current[0], result.stdout.strip(), True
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
    if server:
        result['sessions'] = [s for s in result['sessions'] if s['server'] == server]
    result.update(default_session=session, current_session=session if attached else None, server=server)
    if args.as_json:
        emit(result, args)
    else:
        print(f"Host {_text(result['host'])}   Saved state {_text(result['selected_state'])}"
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
