"""Real stock recovery of three unbound same-directory zsh views from an old pin."""
import hashlib
import json
import shlex
import shutil
import subprocess
import time


def run_case(tmux,bindings,ids,windows,workspace,report,cli,root,env,prefix,wake,binary,seed_native):
    from codex_wake.environment_roster import EnvironmentRoster
    from codex_wake.restore_history import RecoveryHistory
    manifest=root/'builds.json';manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=dict(
        executable=str(binary.resolve()),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),selection='pinned',
        upstream_version='unseen-capability-qualified',revision='fixture',source='https://github.com/openai/codex/releases/download/fixture/native')))))
    with (wake/'controller-accounts.toml').open('a') as out:out.write('\n[builds]\nmanifest='+json.dumps(str(manifest))+'\n')
    # Seed from real native observations; finite monitor refresh does not create
    # the persistent observer's binding journal in this fixture.
    from codex_wake.session_bindings import BindingHistory
    from codex_wake.sessions import observe
    import socket
    native_endpoint='unix://'+str((root/'native.sock').resolve())
    mux=tmux('display-message','-p','#{socket_path}')
    scope=dict(host=socket.gethostname(),environment='posix',home=env['CODEX_HOME'],
        endpoint=native_endpoint,server=mux,server_generation='synthetic-rollover-generation')
    def sample():
        return observe(endpoint=native_endpoint,socket_path=mux,timeout=5,shell_metadata=True)
    store=BindingHistory(wake);store.observe(sample(),scope=scope)
    pointer=wake/'tab-bindings/current.json'
    history=json.loads(pointer.read_text());history['next_sequence']=10001
    pointer.write_text(json.dumps(history))
    legacy_events={p:p.read_bytes() for p in (wake/'tab-bindings/events').glob('*.json')}
    tmux('rename-window','-t',windows[0],'rollover-fixture')
    store.observe(sample(),scope=scope)
    tmux('rename-window','-t',windows[0],'native-0')
    store.observe(sample(),scope=scope)
    for target in windows[1:]:tmux('kill-window','-t',target)
    cli('monitor-refresh')
    assert all(p.read_bytes()==content for p,content in legacy_events.items())
    assert list((wake/'tab-bindings/events').glob('segment-*/*.json'))
    report['checks'].append('real-native-observation-crosses-10000-with-legacy-events-preserved')
    def restore(*args):
        return json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),
            'restore','--session','fixture',*args,'--json'],env=env,text=True,timeout=45))
    initial=restore('--state','latest');state=initial['selected_state']
    RecoveryHistory(EnvironmentRoster(wake).directory,initial['server']).start(state)
    tmux('respawn-pane','-k','-t',windows[0],'-c',str(workspace),'zsh -f')
    tmux('rename-window','-t',windows[0],'im1')
    targets=[windows[0]]
    for name in ('im2','im3'):
        targets.append(tmux('new-window','-dP','-F','#{window_id}','-t','fixture:','-n',name,'-c',str(workspace),'zsh -f'))
    # Simulate bindings unavailable before rollout; disposable fixture history only.
    shutil.rmtree(wake/'tab-bindings',ignore_errors=True)
    newest=[]
    for name in ('Current project A','Current project B','Current project C'):
        identifier,_=seed_native(name);ids.append(identifier);newest.append(identifier)
    catalog=json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'),'sessions','catalog','list',
        '--home',env['CODEX_HOME'],'--cwd',str(workspace),'--limit','3','--json'],env=env,text=True))
    expected=[r['id'] for r in catalog['sessions']];assert set(expected)==set(newest)
    before=tmux('list-windows','-a','-F','#{window_id} #{window_name}')
    output=root/'here-preview.json'
    command=shlex.join([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),'restore','--here','--preview','--json'])
    tmux('send-keys','-t',targets[1],'-l',command+' > '+shlex.quote(str(output)));tmux('send-keys','-t',targets[1],'Enter')
    until=time.monotonic()+30
    while not output.exists() or not output.stat().st_size:
        assert time.monotonic()<until;time.sleep(.05)
    here=json.loads(output.read_text());report['here_preview']=here
    assert 'outcomes' in here,here
    assert here['outcomes'][0]['conversation_id']==expected[1],here
    assert here['outcomes'][0]['status']=='restoreable',here
    preview=restore('--all','--preview');rows=[r for r in preview['outcomes'] if r.get('conversation_id')]
    assert [r['conversation_id'] for r in rows]==expected,preview
    assert [r['status'] for r in rows]==['restoreable']*3,preview
    report['checks']+=['real-here-in-zsh-matches-global-shared-cwd-pool','old-one-view-pin-discovers-three-current-shell-views-with-distinct-newest-sessions']
    applied=restore('--all');rows=[r for r in applied['outcomes'] if r.get('conversation_id')]
    assert [r['status'] for r in rows]==['resumed']*3,applied
    assert {r['actual']['window_id'] for r in rows}==set(targets),applied
    assert tmux('list-windows','-a','-F','#{window_id} #{window_name}')==before
    report['checks'].append('three-real-native-resumes-reuse-original-names-and-window-count')
    repeated=restore('--all','--preview');rows=[r for r in repeated['outcomes'] if r.get('conversation_id')]
    assert [r['status'] for r in rows]==['already_attached']*3,repeated
    assert [r['conversation_id'] for r in rows]==expected,repeated
    assert all(len(bindings()[identifier])==1 for identifier in expected)
    report['checks'].append('repeat-retains-exact-bindings-no-recency-reshuffle-or-duplicate-client')

    # A retained historical attempt may name a conversation independently
    # restored into a current view. --here must select the current binding.
    from copy import deepcopy
    from codex_wake.restore_recent import resolve
    from codex_wake.restore_batch import select_current
    from codex_wake.process import process_identity
    old=deepcopy(next(t for g in initial['sessions'] for t in g['tabs'] if t['panes'][0].get('binding')))
    old.update(index=99,title='old-pending',window_id='@old',server_generation='old-epoch')
    old['panes'][0]['pane_id']='%old';old['panes'][0]['binding']['conversation_id']=expected[1]
    groups=[dict(name='fixture',server=initial['server'],workspace='fixture',tabs=[old])]
    observed=resolve(EnvironmentRoster(wake),groups)[0]['tabs'][0]
    retained=wake/'tab-recovery/restore-pending-alias-fixture.json'
    retained.write_text(json.dumps(dict(schema_version=1,status='partial',selection=dict(
        binding_selection=dict(logical_tab_key=observed['binding_selection']['logical_tab_key'],selected_conversation_id=expected[1]),
        selected_panes=old['panes']),rows=[dict(conversation_id=expected[1],status='uncertain',effects_attempted=1)])))
    retained.chmod(0o600)
    raw=tmux('display-message','-p','-t',targets[1],'#{window_id}\t#{pane_id}\t#{pane_pid}\t#{window_index}\t#{window_name}\t#{session_id}').split('\t')
    window,pane,pid,index,title,session=raw;birth=process_identity(int(pid))
    target=dict(server=initial['server'],session='fixture',session_id=session,window_id=window,pane_id=pane,
        pane_pid=int(pid),pane_start_ticks=str(birth['start_time_ticks']),boot_id=birth['boot_id'],index=int(index),title=title,cwd=str(workspace))
    resolved=resolve(EnvironmentRoster(wake),groups)
    selected=select_current(wake,resolved,target)
    assert selected['title']=='im2' and selected['panes'][0]['binding']['conversation_id']==expected[1],selected
    report['checks'].append('old-pending-id-cannot-shadow-exact-current-tab-selection')

    # Batch recovery must also reconcile that retained historical alias, even
    # when its selected conversation differs from the original saved binding.
    from codex_wake.restore_local import capture_record, manual_receipt
    from codex_wake.restore_batch import reconcile_selection
    record,_=capture_record(old)
    intent,receipt=manual_receipt(wake/'tab-recovery',old,record['identity'])
    attempt=json.loads(retained.read_text())
    attempt.update(intent=intent,target=dict(workspace_identity='old-workspace'))
    attempt['rows'][0].update(namespace=record['identity']['namespace'],placement=dict(
        window_id='@999999',pane_id='%999999',session='fixture',index=99,title='old-pending'))
    retained.unlink()
    receipt.write_text(json.dumps(attempt));receipt.chmod(0o600)
    old['panes'][0]['binding']['conversation_id']=expected[0]
    resolved=resolve(EnvironmentRoster(wake),groups)
    selected=[t for g in resolved for t in g['tabs']]
    outcomes=reconcile_selection(wake,selected,resolved,preview=True)
    historical=next(r for r in outcomes if r['title']=='old-pending')
    assert historical['status']=='already_attached',historical
    assert historical['actual']['pane_id']==pane,historical
    applied=reconcile_selection(wake,selected,resolved,preview=False)
    assert next(r for r in applied if r['title']=='old-pending')['status']=='already_attached',applied
    completed=json.loads(receipt.read_text())
    assert completed['status']=='completed' and completed['rows'][0]['effects_attempted']==1,completed
    assert tmux('list-windows','-a','-F','#{window_id} #{window_name}')==before
    assert all(len(bindings()[identifier])==1 for identifier in expected)
    report['checks'].append('pending-historical-alias-reconciles-current-client-without-inventing-a-mirror')
