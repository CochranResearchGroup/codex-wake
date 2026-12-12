"""Real native recency recovery after one intended coding view is replaced."""
import hashlib
import json
import subprocess
import time


def current_views_case(tmux,bindings,ids,windows,workspace,report,cli,root,env,prefix,wake,binary,seed_native):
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
            'restore','--session','fixture',*args,'--json'],env=env,text=True,timeout=30))
    snapshot=restore('--state','latest');state=snapshot['selected_state']
    coding=[t for s in snapshot['sessions'] for t in s['tabs'] if t['panes'][0].get('binding')]
    assert len(coding)==1,coding
    RecoveryHistory(EnvironmentRoster(wake).directory,snapshot['server']).start(state)
    tmux('kill-window','-t',windows[0])
    destination=tmux('new-window','-dP','-F','#{window_id}','-t','fixture:17','-n','renamed-current','-c',str(workspace),
        "env PS1='fixture$ ' bash --noprofile --norc -i")
    newest,_=seed_native('Latest current task');ids.append(newest)
    before=tmux('list-windows','-a','-F','#{window_id} #{window_name}')
    preview=restore('--title','native-0','--preview')['outcomes'][0]
    assert preview['conversation_id']==newest and preview['status']=='restoreable',preview
    assert preview['binding_selection']['evidence']=='current_single_tab_cwd',preview
    assert preview['expected']['index']==17 and preview['expected']['title']=='renamed-current',preview
    report['checks'].append('fresh-single-view-selects-newest-after-pinned-view-replacement-and-rename')
    applied=restore('--title','native-0')['outcomes'][0]
    assert applied['status']=='resumed' and applied['conversation_id']==newest and applied['actual']['window_id']==destination,applied
    assert tmux('list-windows','-a','-F','#{window_id} #{window_name}')==before
    repeated=restore('--title','native-0')['outcomes'][0]
    assert repeated['status']=='already_attached' and repeated['conversation_id']==newest,repeated
    assert len(bindings()[newest])==1
    assert tmux('list-windows','-a','-F','#{window_id} #{window_name}')==before
    report['checks']+=['actual-resume-uses-existing-renamed-window-without-duplicate',
        'repeat-recognizes-exact-newest-client-despite-stale-pinned-index-and-title']
