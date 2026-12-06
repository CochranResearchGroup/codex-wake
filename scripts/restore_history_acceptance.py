"""The installed 40/5/2/1 journey for restore_selection_acceptance --partial-history."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import time


def history_case(root, env, prefix, base_wake, workspace, endpoint, seed_native):
    from codex_wake.process import process_identity
    from codex_wake.tab_traits import session_rows

    private = root / 'history'
    private.mkdir(mode=0o700)
    wake = private / 'wake'
    wake.mkdir(mode=0o700)
    directory = private / ('tmux-' + str(os.getuid()))
    directory.mkdir(mode=0o700)
    mux = directory / 'default'
    state_dir = private / 'byobu-state'
    state_dir.mkdir(mode=0o700)
    session = 'history'
    (state_dir / 'shared-session').write_text(session + '\n')
    env = env | dict(TMUX_TMPDIR=str(private), BYOBU_SESSION_STATE_DIR=str(state_dir),
                     BYOBU_RESTORE_SESSION=session)
    Path(env['HOME']).mkdir(exist_ok=True)
    (wake / 'controller-accounts.toml').write_bytes((base_wake / 'controller-accounts.toml').read_bytes())
    monitor = wake / 'tab-monitor'
    monitor.mkdir(mode=0o700)
    (monitor / 'settings.json').write_text(json.dumps(dict(probe_timeout=5, cycle_timeout=10)))

    def run(*cmd, timeout=100):
        proc = subprocess.run(cmd, env=env, cwd=workspace, text=True, capture_output=True, timeout=timeout)
        assert proc.returncode == 0, (cmd, proc.stderr[-1200:], proc.stdout[-1200:])
        return proc.stdout.strip()

    def tm(*args):
        return run('tmux', '-S', mux, *args)

    def cli(*args):
        return json.loads(run(prefix / 'bin/codex-wake', '--wake-root', wake, *args, '--json'))

    def restore(*args):
        return cli('restore', *args)

    def snapshot():
        return {str(p.relative_to(wake)): (p.stat().st_size, p.stat().st_mtime_ns)
                for p in wake.rglob('*') if p.is_file()}

    def restart(name):
        run('byobu-session-state', 'save', name, session)
        pid = int(tm('display-message', '-p', '#{pid}'))
        birth = process_identity(pid)
        tm('kill-server')
        deadline = time.monotonic() + 8
        while process_identity(pid) == birth:
            assert time.monotonic() < deadline, 'disposable terminal server survived kill-server'
            time.sleep(.05)
        run('byobu-session-state', 'restore', '--no-restart-processes', name, session)
        tm('set-option', '-g', 'automatic-rename', 'off')
        session_id = tm('display-message', '-p', '-t', session + ':', '#{session_id}')
        cli('tabs', 'monitor-refresh')
        frame = json.loads((monitor / 'snapshot.json').read_text())
        assert frame['status'] == 'complete', (frame['unavailable'], session_id)
        return dict(pid=pid, start_ticks=birth['start_time_ticks'])

    ids = []
    try:
        for i in range(40):
            name = 'history-native-' + str(i) if i < 6 else 'shell-' + str(i)
            command = 'exec bash --noprofile --norc'
            if i < 6:
                identifier, command = seed_native(name)
                ids.append(identifier)
            if i == 0:
                tm('new-session', '-d', '-s', session, '-x', '140', '-y', '45', '-n', name, '-c', str(workspace), command)
                tm('set-option', '-g', 'automatic-rename', 'off')
            else:
                tm('new-window', '-d', '-t', session + ':', '-n', name, '-c', str(workspace), command)
        def attached():
            view = session_rows(wake, socket_path=str(mux), endpoints=[endpoint], deadline=time.monotonic()+5)
            return {r['thread_id']: len(r['attachments']) for r in view['sessions'] if r['thread_id'] in ids}

        deadline = time.monotonic() + 20
        while attached() != dict.fromkeys(ids, 1):
            assert time.monotonic() < deadline, 'original six exact attachments unavailable'
            time.sleep(.1)
        cli('tabs', 'monitor-refresh')
        original = restore()
        tabs = original['sessions'][0]['tabs']
        assert len(tabs) == 40 and sorted(p['binding']['conversation_id'] for tab in tabs for p in tab['panes']
                                          if 'binding' in p) == sorted(ids), tabs
        state = original['selected_state']
        first_drop = restart('original')
        listing = restore('--session', session)
        assert listing['selected_state'] == state and listing['latest_state'] != state, (state, listing['latest_state'], listing['selected_state'])
        first_new = listing['latest_state']
        before = snapshot()
        assert len(restore('--history')['states']) >= 2
        assert len(restore('--state', 'latest')['sessions'][0]['tabs']) == 40
        assert Counter(r['status'] for r in restore('--preview', '0-4')['outcomes']) == {'restoreable': 5}
        assert snapshot() == before
        initial = restore('0-4')
        assert [o['status'] for o in initial['outcomes']] == ['resumed'] * 5, initial
        assert not initial['recovery_complete'] and initial['pinned_state'] == state
        assert attached() == {identifier: int(i < 5) for i, identifier in enumerate(ids)}
        for name in ('new-work-a', 'new-work-b'):
            tm('new-window', '-d', '-t', session + ':', '-n', name, '-c', str(workspace))
        closed = initial['outcomes'][4]['actual']['window_id']
        close = cli('tabs', 'close', '--session', session, '--window', closed, '--force')
        close_result = close['result']['operation']['result']
        assert close_result['status'] == 'applied', close_result
        second_drop = restart('partial')
        again = restore()
        assert again['pinned_state'] == again['selected_state'] == state, again
        assert {'new-work-a', 'new-work-b'} <= {tab['title'] for group in again['latest_sessions'] for tab in group['tabs']}
        fmt = '#{window_id} #{window_index} #{pane_id} #{pane_pid}'
        newer = {name: tm('display-message', '-p', '-t', session + ':' + name, fmt) for name in ('new-work-a', 'new-work-b')}
        tm('select-window', '-t', session + ':new-work-a')
        pane = newer['new-work-a'].split()[2]
        tm('send-keys', '-l', '-t', pane, 'HISTORY_816_DRAFT')
        before = snapshot()
        preview = restore('--all', '--preview')
        assert preview['outcomes'][4]['status'] == 'skipped_closed', preview['outcomes'][4]
        assert snapshot() == before
        bulk = restore('--all')
        counts = Counter(row['status'] for row in bulk['outcomes'])
        assert counts == {'layout_present': 34, 'resumed': 5, 'skipped_closed': 1}, (counts, bulk)
        assert bulk['recovery_complete'] and bulk['pinned_state'] is None
        assert bulk['outcomes'][4]['close_receipt'] == close_result['receipt_id']
        assert attached() == {identifier: int(i != 4) for i, identifier in enumerate(ids)}
        assert restore()['selected_state'] != state
        assert [o['status'] for o in restore('--state', state, '4')['outcomes']] == ['resumed']
        assert attached() == dict.fromkeys(ids, 1)
        assert restore()['pinned_state'] == state
        assert restore('--abandon')['status'] == 'abandoned'
        assert restore()['pinned_state'] is None
        assert tm('display-message', '-p', '-t', session + ':', '#{window_id}') == newer['new-work-a'].split()[0]
        assert 'HISTORY_816_DRAFT' in tm('capture-pane', '-p', '-t', pane)
        for name, identity in newer.items():
            assert tm('display-message', '-p', '-t', session + ':' + name, fmt) == identity
        return dict(original_state=state, restored_shell_state=first_new, second_shell_state=again['latest_state'],
                    original_tabs=40, native_conversations=6, ordinary_shells=34, first_restored=5,
                    newer_windows_preserved=2, deliberate_close_receipt=close_result['receipt_id'],
                    two_terminal_servers_stopped=[first_drop, second_drop], bulk_outcomes=counts,
                    explicit_closed_restored=1, final_exact_client_counts=list(attached().values()),
                    read_only_store_unchanged=True, focus_and_draft_preserved=True)
    finally:
        subprocess.run(['tmux', '-S', mux, 'kill-server'], env=env, capture_output=True, timeout=5)
