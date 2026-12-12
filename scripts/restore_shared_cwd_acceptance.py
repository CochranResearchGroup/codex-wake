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
    for target in windows[1:]:tmux('kill-window','-t',target)
    cli('monitor-refresh')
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
