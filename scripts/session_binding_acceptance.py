"""Exact-client binding journey on the existing installed native/tmux fixture."""
import shlex
import time


def binding_case(tmux, ids, windows, workspace, report, root, env, wake, binary, endpoint):
    from codex_wake.session_binding_cli import request
    from codex_wake.native_protocol import native_request
    home=env['CODEX_HOME']
    mux=str(root / ('tmux-'+str(__import__('os').getuid())) / 'default')
    def live():
        result=request(wake,'list',home=home,app_server=endpoint,tmux_socket=mux)
        assert result['complete'] and result['live_verified'],result
        return result['bindings']
    def target():
        return next(r for r in live() if r['location']['window_id']==windows[0])
    def until(predicate):
        deadline=time.monotonic()+15
        while True:
            row=target()
            if predicate(row):return row
            if time.monotonic()>=deadline:
                report['binding_failure_pane']=tmux('capture-pane','-p','-t',windows[0],'-S','-30')
                raise AssertionError(('native identity transition timeout',row))
            time.sleep(.05)
    def slash(text):
        tmux('send-keys','-t',windows[0],'-l',text)
        deadline=time.monotonic()+5
        while text not in tmux('capture-pane','-p','-t',windows[0],'-S','-12'):
            assert time.monotonic()<deadline, 'fixture composer did not display submitted slash command'
            time.sleep(.05)
        tmux('send-keys','-t',windows[0],'Enter')
    original=until(lambda row:row['state']=='confirmed' and row['conversation_id']==ids[0])
    before=tmux('list-windows','-t','fixture','-F','#{window_id}:#{window_name}').splitlines()
    key=original['attachment_key']
    slash('/new')
    fresh=until(lambda row:row['state']=='confirmed' and row['conversation_id']!=ids[0])
    assert fresh['process']==original['process'] and fresh['attachment_key']==key
    slash('/resume '+ids[1])
    resumed=until(lambda row:row['state']=='confirmed' and row['conversation_id']==ids[1])
    assert resumed['process']==original['process']
    mirrors=[row for row in live() if row['state']=='confirmed' and row['conversation_id']==ids[1]]
    assert len(mirrors)==2 and len({r['process']['pid'] for r in mirrors})==2,mirrors
    slash('/fork')
    fork=until(lambda row:row['state']=='confirmed' and row['conversation_id']!=ids[1])
    assert fork['forked_from_id']==ids[1] and fork['process']==original['process']
    for identifier in ids:
        native_request(endpoint,str(binary),'thread/name/set',dict(threadId=identifier,name='Common'),5)
    assert target()['conversation_id']==fork['conversation_id']
    tmux('respawn-pane','-k','-t',windows[0],'-c',str(workspace),'exec bash --noprofile --norc -i')
    missing=until(lambda row:row['state']!='confirmed')
    assert missing['last_confirmed_conversation_id']==fork['conversation_id']
    tmux('respawn-pane','-k','-t',windows[0],'-c',str(workspace),
         shlex.join([str(binary),'--remote',endpoint,'resume',ids[0],'--no-alt-screen']))
    restarted=until(lambda row:row['state']=='confirmed' and row['conversation_id']==ids[0])
    assert restarted['process']!=original['process'] and restarted['attachment_key']==key
    history=request(wake,'history',selector=key,home=home)['events']
    assert [row['conversation_id'] for row in history if row['state']=='confirmed'][:4]==[
        ids[0],fork['conversation_id'],ids[1],fresh['conversation_id']],history
    assert tmux('list-windows','-t','fixture','-F','#{window_id}:#{window_name}').splitlines()==before
    saved=request(wake,'show',saved=True,selector=key,home=home)
    assert saved['binding']['conversation_id']==ids[0] and not saved['live_verified']
    report['checks'].extend([
        'stock-id-output-distinguishes-shared-project-clients',
        'new-resume-fork-update-same-client-binding-history',
        'same-conversation-mirror-views-retained-independently',
        'duplicate-native-names-do-not-change-exact-id-binding',
        'client-exit-withdraws-live-certainty-retains-confirmed-history',
        'relaunch-reuses-logical-attachment-with-new-process-generation',
        'window-count-names-preserved-no-provider-requests'])
