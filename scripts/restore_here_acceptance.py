"""Current-tab cases for the existing installed, provider-free restore journey."""
import json
from pathlib import Path
import shlex
import subprocess
import time


def here_case(root, env, prefix, wake, workspace, tmux, identifiers, windows, bindings, cli):
    checks = []
    def wait_for(read, label):
        until = time.monotonic() + 20
        while True:
            result = read()
            if result:
                return result
            assert time.monotonic() < until, label
            time.sleep(.05)

    def inside(window, *arguments, background=False):
        output = root / ('here-' + str(time.monotonic_ns()) + '.json')
        command = shlex.join([str(prefix/'bin/codex-wake'), '--wake-root', str(wake),
                              'restore', '--here', *arguments, '--json'])
        before = ''
        if background:
            job = root / 'background.pid'
            before = 'sleep 100 & echo $! > ' + shlex.quote(str(job)) + '; '
        command = before + command + ' > ' + shlex.quote(str(output))
        tmux('send-keys', '-t', window, '-l', command)
        tmux('send-keys', '-t', window, 'Enter')
        wait_for(lambda: output.exists() and output.stat().st_size, 'in-tab command produced no JSON')
        return json.loads(output.read_text())

    selected = windows[1]
    tmux('respawn-pane', '-k', '-t', selected, '-c', str(workspace), '/bin/bash --noprofile --norc')
    wait_for(lambda: not bindings().get(identifiers[1]), 'lost native client remained attached')
    tmux('move-window', '-s', selected, '-t', 'fixture:5')
    tmux('select-window', '-t', windows[0])
    original = tmux('display-message', '-p', '-t', selected, '#{window_id} #{window_index} #{window_name}')
    before = tmux('list-windows', '-a', '-F', '#{session_id}:#{window_id}:#{window_index}:#{window_name}')
    cli('monitor-refresh')
    preview = inside(selected, '--preview')
    assert len(preview['outcomes']) == 1, preview
    outcome = preview['outcomes'][0]
    assert outcome['status'] == 'restoreable' and outcome['conversation_id'] == identifiers[1], preview
    assert preview['current_target']['window_id'] == selected, preview
    assert outcome['expected']['index'] == 5 and outcome['expected']['title'] == 'Common', preview
    assert tmux('list-windows', '-a', '-F', '#{session_id}:#{window_id}:#{window_index}:#{window_name}') == before
    assert not list((wake/'tab-recovery').glob('restore-*.json'))
    checks.append('preview-invoking-tab-after-renumber-no-layout-or-recovery-effects')

    busy = inside(selected, '--preview', background=True)
    assert busy['outcomes'][0]['status'] == 'held' and busy['outcomes'][0]['reason'] == 'restore_target_busy', busy
    assert tmux('list-windows', '-a', '-F', '#{session_id}:#{window_id}:#{window_index}:#{window_name}') == before
    job = int((root/'background.pid').read_text())
    subprocess.run(['kill', str(job)], check=True)
    checks.append('background-job-held-with-no-extra-window')

    sibling = tmux('split-window', '-d', '-P', '-F', '#{pane_id}', '-t', selected, 'sleep 100')
    split = inside(selected, '--preview')
    assert split['outcomes'][0]['status'] == 'held', split
    assert tmux('display-message', '-p', '-t', sibling, '#{pane_current_command}') == 'sleep'
    tmux('kill-pane', '-t', sibling)
    checks.append('split-pane-held-with-sibling-intact')

    applied = inside(selected)
    assert applied['outcomes'][0]['status'] == 'resumed', applied
    assert applied['outcomes'][0]['actual']['window_id'] == selected, applied
    assert applied['outcomes'][0]['actual']['index'] == 5, applied
    assert tmux('display-message', '-p', '-t', selected, '#{window_id} #{window_index} #{window_name}') == original
    assert tmux('list-windows', '-a', '-F', '#{session_id}:#{window_id}:#{window_index}:#{window_name}') == before
    wait_for(lambda: len(bindings().get(identifiers[1], [])) == 1, 'exact conversation did not reattach once')
    checks.append('calling-shell-replaced-in-place-exact-native-no-suffix-no-staging')

    # The resumed TUI now owns the selected pane. Its normal explicit restore
    # selector exercises the same journal/binding idempotence without injecting
    # a shell command into the live Codex conversation.
    repeat = json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'), '--wake-root', str(wake),
                        'restore', '--session', 'fixture', '2', '--json'], env=env, text=True, timeout=20))
    assert repeat['outcomes'][0]['status'] == 'already_attached', repeat
    assert len(bindings()[identifiers[1]]) == 1
    assert tmux('list-windows', '-a', '-F', '#{session_id}:#{window_id}:#{window_index}:#{window_name}') == before
    checks.append('same-recovery-journal-retry-keeps-single-native-client')

    # Exercise nonredirected TTY output: closing the displaced shell's PTY must
    # not abort the caller before its durable outcome is completed.
    tty_window = windows[2]
    tmux('respawn-pane', '-k', '-t', tty_window, '-c', str(workspace), '/bin/bash --noprofile --norc')
    wait_for(lambda: not bindings().get(identifiers[2]), 'second lost client remained attached')
    tty_before = tmux('list-windows', '-a', '-F', '#{session_id}:#{window_id}:#{window_index}:#{window_name}')
    command = shlex.join([str(prefix/'bin/codex-wake'), '--wake-root', str(wake), 'restore', '--here'])
    tmux('send-keys', '-t', tty_window, '-l', command)
    tmux('send-keys', '-t', tty_window, 'Enter')
    wait_for(lambda: len(bindings().get(identifiers[2], [])) == 1, 'TTY restore did not reattach')
    wait_for(lambda: len(list((wake/'tab-recovery').glob('restore-*.json'))) == 2 and all(
        json.loads(p.read_text())['status'] == 'completed' for p in (wake/'tab-recovery').glob('restore-*.json')),
        'TTY restore did not finish durable receipt')
    assert tmux('list-windows', '-a', '-F', '#{session_id}:#{window_id}:#{window_index}:#{window_name}') == tty_before
    checks.append('real-tty-hangup-completes-journal-without-extra-window')
    return dict(checks=checks, restored=applied['outcomes'], redirected_json_valid=True,
                final_bindings={identifier: len(bindings().get(identifier, [])) for identifier in identifiers})
