"""Manual correction in the existing installed native/tmux acceptance fixture."""
import json
import subprocess
import time


def run_case(tmux, bindings, ids, windows, workspace, report, cli, root, env, prefix, wake):
    pane=tmux('display-message','-p','-t',windows[0],'#{pane_id}')
    before=tmux('list-windows','-t','fixture','-F','#{window_id}:#{window_name}')
    def call(verb,identifier,*,extra=(),expected=0):
        value=subprocess.run([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),'sessions','bindings',verb,
            '--home',env['CODEX_HOME'],'--workspace','fixture','--pane',pane,'--thread-id',identifier,*extra,'--json'],
            env=env,capture_output=True,text=True,timeout=10)
        assert value.returncode==expected,(value.stdout,value.stderr)
        return json.loads(value.stdout)
    blocked=call('preview',ids[1])
    assert blocked['status']=='preview' and not blocked['readiness']['can_record'],blocked
    assert blocked['readiness']['reason'] in ('active_client_unverified','active_conversation_conflict'),blocked
    assert not (wake/'tab-binding-corrections').exists()
    denied=call('correct',ids[1],extra=('--expected-snapshot',blocked['snapshot'],'--idempotency-key','live-conflict'),expected=2)
    assert denied['error']['code'] in ('active_client_unverified','active_conversation_conflict'),denied
    assert tmux('list-windows','-t','fixture','-F','#{window_id}:#{window_name}')==before
    report['checks'].extend(['live-native-conflict-preview-readable-with-separate-readiness','contradictory-live-native-correction-held-without-terminal-effects'])
    tmux('respawn-pane','-k','-t',windows[0],'-c',str(workspace),"env PS1='fixture$ ' bash --noprofile --norc -i")
    until=time.monotonic()+5
    while bindings().get(ids[0]):
        assert time.monotonic()<until,'original fixture client still present'
        time.sleep(.05)
    preview=call('preview',ids[0]);assert preview['selected']['id']==ids[0]
    from codex_wake.session_binding_corrections import Corrections
    assert Corrections(wake).list()==[]
    tmux('send-keys','-t',pane,'-l','echo retained-native-fixture-draft')
    until=time.monotonic()+5
    while 'retained-native-fixture-draft' not in tmux('capture-pane','-p','-t',pane):
        assert time.monotonic()<until;time.sleep(.05)
    contents=tmux('capture-pane','-p','-t',pane)
    first=call('correct',ids[0],extra=('--expected-snapshot',preview['snapshot'],'--idempotency-key','native-first'))
    assert first['status']=='corrected' and first['live_verified'] is False
    repeated=call('correct',ids[0],extra=('--expected-snapshot',preview['snapshot'],'--idempotency-key','native-first'))
    assert repeated['receipt_id']==first['receipt_id']
    next_preview=call('preview',ids[1])
    second=call('correct',ids[1],extra=('--expected-snapshot',next_preview['snapshot'],'--idempotency-key','native-second'))
    assert second['correction']['supersedes']==first['receipt_id']
    assert tmux('capture-pane','-p','-t',pane)==contents
    assert tmux('list-windows','-t','fixture','-F','#{window_id}:#{window_name}')==before
    from codex_wake.mcp_server import CommandRunner
    runner=CommandRunner(wake_root=wake)
    saved,error=runner.call('wake_environment_discovery_bindings_list',dict(home=env['CODEX_HOME'],saved=True))
    assert not error and saved['corrections'][0]['conversation_id']==ids[1],saved
    history,error=runner.call('wake_environment_discovery_bindings_history',dict(home=env['CODEX_HOME'],selector=second['correction']['role']))
    assert not error and [v['conversation_id'] for v in history['correction_events']]==[ids[0],ids[1]],history
    old=call('correct',ids[0],extra=('--expected-snapshot',preview['snapshot'],'--idempotency-key','stale'),expected=2)
    assert old['error']['code']=='stale_target'
    report['checks'].extend(['read-only-candidate-preview-exact-native-store-id',
        'explicit-correction-and-supersession-are-not-fabricated-live-bindings',
        'retry-reuses-correction-receipt-without-any-client-launch',
        'draft-and-window-count-names-preserved',
        'public-mcp-inspection-retains-attributable-correction-history',
        'stale-correction-preview-held'])
