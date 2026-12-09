"""One-to-one in-place restoration assertions on the existing native fixture."""
import time
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess


def run_case(tmux, restore, bindings, ids, windows, workspace, report, cli, root, env, prefix, wake):
    target = windows[0]
    tmux('respawn-pane', '-k', '-t', target, '-c', str(workspace),
         "env PS1='fixture$ ' bash --noprofile --norc -i")
    tmux('move-window', '-s', target, '-t', 'fixture:7')
    deadline = time.monotonic() + 5
    while bindings().get(ids[0]):
        assert time.monotonic() < deadline, 'old client still attached'
        time.sleep(.05)
    before = tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').splitlines()
    preview = restore('--title', 'native-0', '--preview')['outcomes'][0]
    assert preview['status'] == 'restoreable', preview
    assert preview['expected'] == dict(session='fixture', index=7, title='native-0'), preview
    explicit = restore('7:native-0', '--preview')['outcomes'][0]
    assert explicit['expected'] == preview['expected'], explicit
    result = restore('--title', 'native-0')['outcomes'][0]
    assert result['status'] == 'resumed', result
    actual = result['actual']
    assert (actual['window_id'], actual['index'], actual['title']) == (target, 7, 'native-0'), result
    assert tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').splitlines() == before
    again = restore('--title', 'native-0')['outcomes'][0]
    assert again['status'] == 'already_attached', again
    assert len(bindings()[ids[0]]) == 1
    report['checks'].append('moved-existing-tab-name-and-count-retained-idempotent')

    # Rebuilt Byobu tabs have new window IDs and shifted numbers. Same-name
    # tabs still need a deterministic one-to-one assignment, not new windows.
    tmux('rename-window', '-t', windows[0], 'Common')
    tmux('rename-window', '-t', windows[1], 'Common')
    cli('monitor-refresh')
    saved = restore('--state', 'latest')
    state = saved['selected_state']
    common = sorted([t for s in saved['sessions'] for t in s['tabs'] if t['title'] == 'Common'],
                    key=lambda row: row['index'])
    expected_ids = [t['panes'][0]['binding']['conversation_id'] for t in common]
    tmux('kill-window', '-t', windows[0])
    tmux('kill-window', '-t', windows[1])
    destinations = [tmux('new-window', '-d', '-P', '-F', '#{window_id}', '-t', 'fixture:' + str(index),
                         '-n', 'Common', '-c', str(workspace),
                         "env PS1='fixture$ ' bash --noprofile --norc -i") for index in (1, 2)]
    deadline = time.monotonic() + 5
    while any(bindings().get(identifier) for identifier in expected_ids):
        assert time.monotonic() < deadline
        time.sleep(.05)
    before = tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').splitlines()
    preview = restore('--state', state, '--all', '--session', 'fixture', '--preview')
    common_preview = [r for r in preview['outcomes'] if r['title'] == 'Common']
    assert [r['status'] for r in common_preview] == ['restoreable', 'restoreable'], common_preview
    assert [r['expected']['index'] for r in common_preview] == [2, 1], common_preview
    subset = restore('--state', state, str(common[1]['index']), '--preview')['outcomes'][0]
    assert subset['expected']['index'] == 1, subset
    here_output = root / 'duplicate-here-preview.json'
    here_command = shlex.join([str(prefix/'bin/codex-wake'), '--wake-root', str(wake),
                               'restore', '--state', state, '--here', '--preview', '--json'])
    tmux('send-keys', '-t', destinations[1], '-l', here_command + ' > ' + shlex.quote(str(here_output)))
    tmux('send-keys', '-t', destinations[1], 'Enter')
    deadline = time.monotonic() + 10
    while not here_output.exists() or not here_output.stat().st_size:
        assert time.monotonic() < deadline, 'invoking-tab preview unavailable'
        time.sleep(.05)
    here_result = json.loads(here_output.read_text())
    assert 'outcomes' in here_result, here_result
    here = here_result['outcomes'][0]
    assert here['conversation_id'] == expected_ids[0], (here, common_preview)
    assert here['expected']['index'] == 2, here
    report['checks'].append('here-batch-subset-share-rebuilt-duplicate-title-assignment')
    applied = restore('--state', state, '--all', '--session', 'fixture')
    common_results = [r for r in applied['outcomes'] if r['title'] == 'Common']
    assert [r['status'] for r in common_results] == ['resumed', 'resumed'], common_results
    assert [r['conversation_id'] for r in common_results] == expected_ids
    assert [r['actual']['window_id'] for r in common_results] == list(reversed(destinations))
    assert tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').splitlines() == before
    again = restore('--state', state, '--all', '--session', 'fixture')
    assert all(r['status'] == 'already_attached' for r in again['outcomes'] if r['title'] == 'Common'), again
    report['checks'].append('rebuilt-duplicate-titles-pair-one-to-one-without-creating-tabs')

    target = windows[2]
    tmux('respawn-pane', '-k', '-t', target, '-c', str(workspace),
         "env PS1='fixture$ ' bash --noprofile --norc -i")
    deadline = time.monotonic() + 5
    while bindings().get(ids[2]):
        assert time.monotonic() < deadline
        time.sleep(.05)
    before = tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').splitlines()
    tmux('send-keys', '-t', target, '-l', 'DRAFT_TO_PRESERVE')
    held = restore('--state', state, '--title', 'native-2')['outcomes'][0]
    assert held['status'] == 'held' and held['reason'] == 'restore_destination_input_unqualified', held
    assert 'DRAFT_TO_PRESERVE' in tmux('capture-pane', '-p', '-t', target)
    assert tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').splitlines() == before
    tmux('send-keys', '-t', target, 'C-u')
    tmux('send-keys', '-t', target, '-l', 'sleep 30')
    tmux('send-keys', '-t', target, 'Enter')
    deadline = time.monotonic() + 5
    while tmux('display-message', '-p', '-t', target, '#{pane_current_command}') != 'sleep':
        assert time.monotonic() < deadline
        time.sleep(.05)
    held = restore('--state', state, '--title', 'native-2')['outcomes'][0]
    assert held['status'] == 'held' and held['reason'] == 'restore_destination_busy', held
    tmux('send-keys', '-t', target, 'C-c')
    deadline = time.monotonic() + 5
    while tmux('display-message', '-p', '-t', target, '#{pane_current_command}') != 'bash':
        assert time.monotonic() < deadline
        time.sleep(.05)
    tmux('send-keys', '-t', target, '-l', "printf '\\033[?1049h'")
    tmux('send-keys', '-t', target, 'Enter')
    deadline = time.monotonic() + 5
    while tmux('display-message', '-p', '-t', target, '#{alternate_on}') != '1':
        assert time.monotonic() < deadline
        time.sleep(.05)
    restored = restore('--state', state, '--title', 'native-2')['outcomes'][0]
    assert restored['status'] == 'resumed' and restored['actual']['window_id'] == target, restored
    assert tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').splitlines() == before
    report['checks'].append('draft-and-busy-targets-held-without-fallback-stale-alternate-shell-reused')
    tmux('kill-window', '-t', target)
    deadline = time.monotonic() + 5
    while bindings().get(ids[2]):
        assert time.monotonic() < deadline
        time.sleep(.05)
    count = len(tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').splitlines())
    restored = restore('--state', state, '--title', 'native-2')['outcomes'][0]
    assert restored['status'] == 'resumed' and restored['actual']['title'] == 'native-2', restored
    assert len(tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').splitlines()) == count + 1
    repeated = restore('--state', state, '--title', 'native-2')['outcomes'][0]
    assert repeated['status'] == 'already_attached' and repeated['actual']['pane_id'] == restored['actual']['pane_id'], repeated
    report['checks'].append('only-missing-tab-created-with-exact-title-repeat-reuses-client')

    target = restored['actual']['window_id']
    tmux('respawn-pane', '-k', '-t', target, '-c', str(workspace),
         "env PS1='fixture$ ' bash --noprofile --norc -i")
    deadline = time.monotonic() + 5
    while bindings().get(ids[2]):
        assert time.monotonic() < deadline
        time.sleep(.05)
    before = tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').splitlines()
    intercept = root / 'intercept'
    intercept.mkdir()
    pidfile = root / 'restore-pid'
    script = intercept / 'tmux'
    script.write_text('#!/bin/sh\nfor arg in "$@"; do\n'
                      'case "$arg" in *swap-pane*) kill -KILL "$(cat ' + shlex.quote(str(pidfile)) + ')"; exit 99 ;; esac\n'
                      'done\nexec ' + shlex.quote(shutil.which('tmux')) + ' "$@"\n')
    script.chmod(0o700)
    with (root / 'interrupted.log').open('w') as log:
        process = subprocess.Popen([str(prefix / 'bin/codex-wake'), '--wake-root', str(wake),
                                    'restore', '--state', state, '--title', 'native-2', '--json'],
                                   env=env | dict(PATH=str(intercept) + os.pathsep + env['PATH']),
                                   stdout=log, stderr=log)
        pidfile.write_text(str(process.pid))
        assert process.wait(timeout=30) == -9, 'fixture did not kill the original restorer'
    deadline = time.monotonic() + 15
    while not bindings().get(ids[2]):
        assert time.monotonic() < deadline, 'staged exact client did not attach'
        time.sleep(.1)
    staged_pane = bindings()[ids[2]][0]
    staged_pid = tmux('display-message', '-p', '-t', staged_pane, '#{pane_pid}')
    retried = restore('--state', state, '--title', 'native-2')['outcomes'][0]
    assert retried['status'] in ('resumed', 'already_attached'), retried
    assert retried['actual']['window_id'] == target, retried
    assert tmux('display-message', '-p', '-t', staged_pane, '#{pane_pid}') == staged_pid
    assert tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').splitlines() == before
    assert len(bindings()[ids[2]]) == 1
    report['checks'].append('sigkill-after-staging-retry-rehomes-original-client-without-relaunch')

    # An input race at the final native boundary must not move the draft.
    tmux('respawn-pane', '-k', '-t', target, '-c', str(workspace),
         "env PS1='fixture$ ' bash --noprofile --norc -i")
    deadline = time.monotonic() + 5
    while bindings().get(ids[2]):
        assert time.monotonic() < deadline
        time.sleep(.05)
    placeholder = tmux('display-message', '-p', '-t', target, '#{pane_id}')
    race = root / 'input-race'
    race.mkdir()
    once = root / 'input-injected'
    real = shlex.quote(shutil.which('tmux'))
    script = race / 'tmux'
    script.write_text('#!/bin/sh\nfor arg in "$@"; do\ncase "$arg" in *swap-pane*)\n'
                      'if [ ! -e ' + shlex.quote(str(once)) + ' ]; then\n'
                      + real + ' send-keys -t ' + shlex.quote(placeholder) + ' -l LATE_DRAFT\n'
                      'touch ' + shlex.quote(str(once)) + '\nfi ;; esac\ndone\nexec '
                      + real + ' "$@"\n')
    script.chmod(0o700)
    raced = restore('--state', state, '--title', 'native-2',
                    extra=dict(PATH=str(race) + os.pathsep + env['PATH']))['outcomes'][0]
    assert once.exists(), 'input race was not exercised'
    assert tmux('display-message', '-p', '-t', target, '#{pane_id}') == placeholder, raced
    assert 'LATE_DRAFT' in tmux('capture-pane', '-p', '-t', target)
    assert raced['status'] == 'uncertain', raced
    deadline = time.monotonic() + 15
    while not bindings().get(ids[2]):
        assert time.monotonic() < deadline, 'staged client not yet attached after protected input race'
        time.sleep(.1)
    staged_pane = bindings()[ids[2]][0]
    staged_pid = tmux('display-message', '-p', '-t', staged_pane, '#{pane_pid}')
    tmux('send-keys', '-t', placeholder, 'C-u')
    retried = restore('--state', state, '--title', 'native-2')['outcomes'][0]
    assert retried['status'] == 'resumed' and retried['actual']['window_id'] == target, retried
    assert tmux('display-message', '-p', '-t', staged_pane, '#{pane_pid}') == staged_pid
    assert len(bindings()[ids[2]]) == 1
    report['checks'].append('draft-arriving-at-swap-keeps-original-tab-and-retry-reuses-staged-client')

    human = subprocess.check_output([str(prefix / 'bin/codex-wake'), '--wake-root', str(wake),
                                     'restore', '--state', state, '--title', 'native-2'], env=env, text=True)
    assert human.splitlines()[0] == 'Restore: 1 already attached.', human
    assert len(human.splitlines()) <= 3 and ids[2] not in human, human
    report['checks'].append('human-restore-summarizes-result-json-retains-full-details')

    # A valid captured native image may disappear after an upgrade. Its failure
    # must not abort a different selected conversation in the same session.
    from codex_wake.environment_roster import EnvironmentRoster
    cli('monitor-refresh')
    sample = cli('monitor-status')['snapshot']
    retired = root / 'retired-native-image'
    changed = False
    for resource in sample['resources']:
        for pane in resource.get('traits', {}).get('panes', []):
            binding = pane.get('binding') or {}
            if binding.get('conversation_id') == ids[1]:
                native = binding['native_source']
                os.link(native['executable'], retired)
                native['executable'] = str(retired)
                changed = True
    assert changed, 'unselected native binding fixture missing'
    EnvironmentRoster(wake).observe(sample, sample['resources'])
    state = restore('--state', 'latest')['selected_state']
    retired.unlink()
    healthy = restore('--state', state, '--title', 'native-2')['outcomes'][0]
    assert healthy['status'] == 'already_attached', healthy
    assert len(bindings()[ids[2]]) == 1
    report['checks'].append('unselected-stale-native-image-does-not-abort-healthy-selection')

    tmux('respawn-pane', '-k', '-t', target, '-c', str(workspace),
         "env PS1='fixture$ ' bash --noprofile --norc -i")
    deadline = time.monotonic() + 10
    while bindings().get(ids[2]):
        assert time.monotonic() < deadline
        time.sleep(.05)
    output = root / 'unselected-here.json'
    command = shlex.join([str(prefix/'bin/codex-wake'), '--wake-root', str(wake),
                          'restore', '--state', state, '--here', '--preview', '--json'])
    tmux('send-keys', '-t', target, '-l', command + ' > ' + shlex.quote(str(output)))
    tmux('send-keys', '-t', target, 'Enter')
    deadline = time.monotonic() + 10
    while not output.exists() or not output.stat().st_size:
        assert time.monotonic() < deadline, 'healthy invoking-tab preview unavailable'
        time.sleep(.05)
    observed = json.loads(output.read_text())
    assert observed.get('outcomes', [{}])[0].get('status') == 'restoreable', observed
    assert observed['outcomes'][0]['conversation_id'] == ids[2], observed
    report['checks'].append('here-skips-unrelated-retired-native-image')


def home_store_case(tmux, bindings, ids, windows, workspace, report, cli, root, env, prefix, wake):
    """A saved filesystem generation never replaces exact native-store proof."""
    from codex_wake.environment_roster import EnvironmentRoster
    sample = cli('monitor-status')['snapshot']
    changed = False
    for resource in sample['resources']:
        for pane in resource.get('traits', {}).get('panes', []):
            binding = pane.get('binding') or {}
            if binding.get('conversation_id') == ids[0]:
                generation = binding['native_source']['home_generation']
                device, inode = map(int, generation.split(':'))
                binding['native_source']['home_generation'] = f'{device+1}:{inode+1}'
                changed = True
    assert changed, 'captured native store binding unavailable'
    EnvironmentRoster(wake).observe(sample, sample['resources'])
    def restore(*argv):
        return json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'), '--wake-root', str(wake),
            'restore', '--session', 'fixture', *argv, '--json'], env=env, text=True))
    state = restore('--state', 'latest')['selected_state']
    target = windows[0]
    tmux('respawn-pane', '-k', '-t', target, '-c', str(workspace),
         "env PS1='fixture$ ' bash --noprofile --norc -i")
    deadline = time.monotonic()+10
    while bindings().get(ids[0]):
        assert time.monotonic()<deadline
        time.sleep(.05)
    before = tmux('list-windows', '-t', 'fixture', '-F', '#{window_id} #{window_name}')
    preview = restore('--state', state, '--title', 'native-0', '--preview')['outcomes'][0]
    assert preview['status']=='restoreable' and preview['conversation_id']==ids[0], preview
    applied = restore('--state', state, '--title', 'native-0')['outcomes'][0]
    assert applied['status']=='resumed' and applied['actual']['window_id']==target, applied
    assert tmux('list-windows', '-t', 'fixture', '-F', '#{window_id} #{window_name}')==before
    assert restore('--state', state, '--title', 'native-0')['outcomes'][0]['status']=='already_attached'
    assert len(bindings()[ids[0]])==1
    report['checks'].append('exact-store-session-resumes-despite-changed-device-and-directory-generation')

    # A title or old roster row cannot substitute for a session missing from
    # the currently selected native store.
    import uuid
    missing = str(uuid.uuid4())
    for resource in sample['resources']:
        for pane in resource.get('traits', {}).get('panes', []):
            binding = pane.get('binding') or {}
            if binding.get('conversation_id') == ids[0]:
                binding['conversation_id'] = missing
    EnvironmentRoster(wake).observe(sample, sample['resources'])
    missing_state = restore('--state', 'latest')['selected_state']
    held = restore('--state', missing_state, '--title', 'native-0', '--preview')['outcomes'][0]
    assert held['status']=='held' and held['conversation_id']==missing, held
    assert len(bindings()[ids[0]])==1
    assert tmux('list-windows', '-t', 'fixture', '-F', '#{window_id} #{window_name}')==before
    report['checks'].append('missing-exact-store-session-held-with-live-conversation-untouched')
