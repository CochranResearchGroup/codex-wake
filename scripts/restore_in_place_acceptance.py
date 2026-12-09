"""One-to-one in-place restoration assertions on the existing native fixture."""
import time


def run_case(tmux, restore, bindings, ids, windows, workspace, report):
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
    result = restore('--title', 'native-0')['outcomes'][0]
    assert result['status'] == 'resumed', result
    actual = result['actual']
    assert (actual['window_id'], actual['index'], actual['title']) == (target, 7, 'native-0'), result
    assert tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').splitlines() == before
    again = restore('--title', 'native-0')['outcomes'][0]
    assert again['status'] == 'already_attached', again
    assert len(bindings()[ids[0]]) == 1
    report['checks'].append('moved-existing-tab-name-and-count-retained-idempotent')
