"""Operator-facing recovery inventory for the selected tmux server."""
import os
import errno
import sys
from pathlib import Path
import subprocess

from .cli_output import _text, emit
from .environment_roster import EnvironmentRoster
from .shortcut_store import default_root, locked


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
    args.restore_output_tty = sys.stdout.isatty()
    snapshot = None
    if (root / 'tab-monitor' / 'snapshot.json').is_file():
        from .tab_monitor import TabMonitor
        snapshot = TabMonitor(root).status()['snapshot']
    roster = EnvironmentRoster(root)
    server, session, attached = terminal_context()
    from .restore_selection import selected_server
    from .restore_history import RecoveryHistory, tab_key
    try:
        if getattr(args, 'here', False):
            if args.selectors or args.title or args.all or args.session or args.history or args.abandon:
                raise ValueError('--here cannot be combined with other tab/session selectors, --history or --abandon.')
            from .restore_here import current_target
            args.restore_target = current_target()
            server, session, attached = args.restore_target['server'], args.restore_target['session'], True
        latest = roster.inventory(snapshot)
        requested = args.state if args.state != 'latest' else latest['selected_state']
        result = roster.inventory(snapshot, state=requested) if requested else latest
        server = server or selected_server(result['sessions'], args.session or session)
        history = RecoveryHistory(roster.directory, server)
        progress = history.read()
        candidate = roster.candidate(server)
        if candidate == progress['dismissed']:
            candidate = None
        selected = requested or progress['active'] or candidate
        if selected and selected != result['selected_state']:
            result = roster.inventory(snapshot, state=selected)
        result = dict(result)
        if server:
            result['sessions'] = [s for s in result['sessions'] if s['server'] == server]
        if not args.state and not args.history and not args.abandon:
            from .restore_recent import resolve
            from .environment_roster import project
            current = [tab for group in latest['sessions'] for tab in group['tabs']]
            current.extend(row for resource in (snapshot or {}).get('resources', []) if (row := project(resource)))
            complete = bool(snapshot and snapshot.get('status') == 'complete'
                            and snapshot.get('freshness') == 'fresh' and not snapshot.get('unavailable'))
            result['sessions'] = resolve(roster, result['sessions'], current=current, current_complete=complete)
        result.update(default_session=session, current_session=session if attached else None, server=server,
                      latest_state=latest['selected_state'], pinned_state=progress['active'])
        if getattr(args, 'rebuild_nested', False) and (args.history or args.abandon or not (args.all or args.selectors or args.title or getattr(args, 'here', False))):
            raise ValueError('--rebuild-nested requires an explicit tab selection or --all.')
        if args.history:
            if args.selectors or args.title or args.all or args.preview or args.abandon:
                raise ValueError('--history lists saved states and cannot dispatch a selection.')
            emit(dict(status='history', states=roster.history(server), server=server,
                      selected_state=result['selected_state'], pinned_state=progress['active']), args)
            return 0
        if args.abandon:
            if args.selectors or args.title or args.all or args.preview:
                raise ValueError('--abandon releases a recovery and cannot dispatch a selection.')
            state = result['selected_state']
            if not state or (state not in progress['states'] and state != candidate):
                raise ValueError('No unfinished recovery for this state.')
            with locked(history.directory / 'dispatch'):
                history.abandon(state, candidate)
            emit(dict(status='abandoned', selected_state=state, server=server), args)
            return 0
        if args.selectors or args.title or args.all or args.preview or getattr(args, 'here', False):
            _recover(root, args, result, history, roster)
            return 0
    except ValueError as error:
        failure = dict(status='invalid_selection', reason=str(error))
        if getattr(error,'recovery',None):failure['recovery']=error.recovery
        if getattr(args, 'restore_target', None):
            failure['current_target'] = {key: args.restore_target[key] for key in
                                         ('server', 'session', 'session_id', 'window_id', 'pane_id', 'index', 'title')}
        emit(failure, args)
        return 2
    if result['selected_state'] != latest['selected_state']:
        result['latest_sessions'] = [s for s in latest['sessions'] if not server or s['server'] == server]
    if args.session:
        for key in ('sessions', 'latest_sessions'):
            if key in result:
                result[key] = [item for item in result[key] if item['name'] == args.session]
        if not result['sessions']:
            emit(dict(status='invalid_selection', reason='No saved session matches this selection'), args)
            return 2
    for item in result['sessions']:
        for tab in item['tabs']:
            last = progress['states'].get(result['selected_state'], {}).get(tab_key(tab), {})
            closed = history.closed(progress, tab)
            if last:
                tab['last_recovery'] = last['status']
            if closed:
                tab['deliberately_closed'] = True
    all_layouts = dict(latest.get('nested_layouts', {}), **result.get('nested_layouts', {}))
    if all_layouts:
        refs = {(pane.get('direct_ssh') or {}).get('nested', {}).get('layout')
                for group in result['sessions'] + result.get('latest_sessions', [])
                for tab in group['tabs'] for pane in tab['panes']}
        result['nested_layouts'] = {ref: layout for ref, layout in all_layouts.items() if ref in refs}
    if args.as_json:
        emit(result, args)
    else:
        print(f"Host {_text(result['host'])}   Server {_text(server)}   Saved state {_text(result['selected_state'])}"
              f"   Default session {_text(session)}")
        _print_sessions(result['sessions'], session if attached else None)
        for source in result.get('unavailable', []):
            print(f"Unavailable workspace {_text(source.get('workspace', 'unknown'))}"
                  f"   {_text(source.get('reason') or source.get('code') or 'observation_unavailable')}")
        if 'latest_sessions' in result:
            print(f"Latest observed layout {_text(result['latest_state'])}")
            _print_sessions(result['latest_sessions'], session if attached else None)
    return 0


def _print_sessions(sessions, current):
    for item in sessions:
        marker = ' (current)' if item['name'] == current else ''
        print(f"{_text(item['name'])}{marker}   {_text(item['observation'])}")
        for tab in item['tabs']:
            labels = []
            for pane in tab['panes']:
                remote = pane.get('direct_ssh')
                if remote:
                    scope = remote.get('scope') or {}
                    conversation = remote.get('conversation') or {}
                    destination = remote.get('alias') or pane.get('remote_host') or 'unknown'
                    login = remote.get('login_account') or scope.get('account')
                    fields = ['ssh', f'{login}@{destination}' if login else destination,
                              remote.get('status'), remote.get('reason'), remote.get('tty'),
                              scope.get('native_account'), conversation.get('thread_id')]
                    if remote.get('nested'):
                        nested = remote['nested']
                        fields.extend(['tmux', nested.get('name'), nested.get('window'), nested.get('title')])
                    if remote.get('verified_at') is not None:
                        fields.extend(['verified', remote['verified_at'], remote.get('time_basis')])
                else:
                    binding = pane.get('binding') or {}
                    fields = [pane.get('harness') or 'unknown', binding.get('conversation_id')]
                labels.append(' '.join(str(v) for v in fields if v))
            status = ('deliberately closed' if tab.get('deliberately_closed') else
                      'last restore: ' + tab['last_recovery'] if tab.get('last_recovery') else '')
            print(f"  {_text(tab['index'])}  {_text(tab['title'])}  {_text(', '.join(labels))}"
                  f"  {_text(tab['observation'])}  {_text(status)}".rstrip())


def _print_recovery(result):
    from collections import Counter
    counts = Counter(row['status'] for row in result['outcomes'])
    labels = {'resumed': 'resumed', 'already_attached': 'already attached',
              'restoreable': 'to restore', 'layout_present': 'layouts present',
              'held': 'held', 'uncertain': 'uncertain', 'skipped_closed': 'previously closed'}
    summary = ', '.join(f'{count} {labels.get(status, status)}' for status, count in counts.items())
    print(('Preview: ' if result['mode'] == 'preview' else 'Restore: ') + (summary or 'nothing selected') + '.')
    for row in result['outcomes']:
        if row['status'] in ('held', 'uncertain'):
            print(f"  {_text(row['session'])}:{row['index']} {_text(row['title'])}: {_text(row.get('reason'))}")
        elif result['mode'] == 'preview' and row['status'] == 'restoreable':
            target = row['expected']
            action = 'reuse' if row.get('preserve_shell') else 'create'
            print(f"  {action} {_text(target['session'])}:{target['index']} {_text(target['title'])}")
    if any(row['status'] in ('held', 'uncertain') for row in result['outcomes']):
        print('Unresolved tabs were preserved. Use --json for full details.')


def _recover(root, args, result, history, roster):
    from contextlib import nullcontext
    from .restore_batch import reconcile_selection
    from .restore_history import SETTLED, tab_key
    from .restore_selection import select

    sessions = result['sessions']
    if getattr(args, 'here', False):
        from .restore_batch import select_current
        tabs = [select_current(root, sessions, args.restore_target)]
        result['current_target'] = {key: args.restore_target[key] for key in
                                    ('server', 'session', 'session_id', 'window_id', 'pane_id', 'index', 'title')}
    else:
        tabs = select(sessions, args, result['default_session'])
    state = result['selected_state']
    all_tabs = [tab for group in sessions for tab in group['tabs']]
    explicit = bool(args.selectors or args.title or getattr(args, 'here', False))
    with nullcontext() if args.preview else locked(history.directory / 'dispatch'):
        if not args.preview:
            history.start(state)
        progress = history.read()

        def reconcile(rows, preview, allow_closed):
            selected = []
            skipped = {}
            for tab in rows:
                closed = history.closed(progress, tab)
                if closed and not allow_closed:
                    skipped[tab_key(tab)] = dict(session=tab['session'], index=tab['index'], title=tab['title'],
                        status='skipped_closed', reason='verified_deliberate_close', close_receipt=closed)
                else:
                    selected.append(tab)
            options = {'rebuild_nested': True} if getattr(args, 'rebuild_nested', False) else {}
            destinations = [dict(tab, restore_target=args.restore_target) for tab in selected] if getattr(
                args, 'here', False) else selected
            observed = reconcile_selection(root, destinations, sessions, preview=preview, **options) if selected else []
            results = {tab_key(tab): outcome for tab, outcome in zip(selected, observed, strict=True)}
            results.update(skipped)
            return [results[tab_key(tab)] for tab in rows]

        outcomes = reconcile(tabs, args.preview, explicit)
        if not args.preview:
            selected = {tab_key(tab) for tab in tabs}
            others = [tab for tab in all_tabs if tab_key(tab) not in selected]
            previous = progress['states'][state]
            verified_tabs = list(tabs)
            verified = list(outcomes)
            if not getattr(args, 'here', False) and others and all(outcome['status'] in SETTLED or outcome['status'] == 'skipped_closed'
                              for outcome in outcomes) and all(
                    previous.get(tab_key(tab), {}).get('status') in SETTLED or history.closed(progress, tab)
                    for tab in others):
                verified += reconcile(others, True, False)
                verified_tabs += others
            complete = history.update(state, verified_tabs, verified, all_tabs, candidate=roster.candidate(result['server']))
            result.update(recovery_complete=complete, pinned_state=history.read()['active'])
    result.pop('sessions')
    result.pop('nested_layouts', None)
    expected = SETTLED | {'skipped_closed'}
    if args.preview:
        expected = expected | {'restoreable'}
    result.update(mode='preview' if args.preview else 'restore', outcomes=outcomes,
                  status='completed' if all(o['status'] in expected for o in outcomes) else 'partial')
    try:
        if args.as_json:
            emit(result, args)
        else:
            _print_recovery(result)
        sys.stdout.flush()
    except OSError as error:
        # Successful in-place restore removes the invoking shell's old PTY.
        # Redirected JSON output still has a live descriptor and must never be
        # suppressed. The durable recovery journal owns the outcome after effect.
        placed = any(row.get('status') in ('resumed', 'already_attached') or row.get('previous_placement')
                     for row in outcomes)
        if (not getattr(args, 'here', False) or not args.restore_output_tty or not placed
                or args.preview or error.errno not in (errno.EIO, errno.EPIPE, errno.ENXIO)):
            raise
        with open(os.devnull, 'w') as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
