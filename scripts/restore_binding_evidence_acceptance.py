"""Per-tab recovery and mirrored views in the existing installed native fixture."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import time


def run_case(tmux,bindings,ids,windows,workspace,report,cli,root,env,prefix,wake,seed,endpoint):
    def wait(predicate,label):
        deadline=time.monotonic()+20
        while True:
            value=predicate()
            if value:return value
            assert time.monotonic()<deadline,label
            time.sleep(.05)
    def restore(*args,extra_env=None,all_sessions=False):
        value=subprocess.run([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),'restore',
            *(() if all_sessions else ('--session','fixture')),*args,'--json'],env=extra_env or env,text=True,capture_output=True,timeout=35)
        assert value.returncode==0,(value.stdout,value.stderr)
        return json.loads(value.stdout)
    def observe():
        value=subprocess.run([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),'sessions','bindings','list',
            '--home',env['CODEX_HOME'],'--app-server',endpoint,'--tmux-socket',str(Path(env['TMUX_TMPDIR'])/('tmux-'+str(os.getuid()))/'default'),'--json'],
            env=env,text=True,capture_output=True,timeout=10)
        assert value.returncode==0,(value.stdout,value.stderr)
        return json.loads(value.stdout)
    def switch(window,identifier):
        tmux('send-keys','-t',window,'-l','/resume '+identifier)
        wait(lambda:('/resume '+identifier) in tmux('capture-pane','-p','-t',window),'resume command not rendered')
        tmux('send-keys','-t',window,'Enter')
        try:
            return wait(lambda:next((r for r in observe()['bindings'] if r['state']=='confirmed' and r['conversation_id']==identifier and r['location']['window_id']==window),None),'native switch identity unavailable')
        except AssertionError:
            report['switch_failure']=dict(expected=identifier,window=window,bindings=observe(),pane=tmux('capture-pane','-p','-t',window))
            raise
    def shell(window):
        tmux('respawn-pane','-k','-t',window,'-c',str(workspace),"env PS1='fixture$ ' bash --noprofile --norc -i")
        wait(lambda:'fixture$' in tmux('capture-pane','-p','-t',window),'shell not ready')
    def qualified_capture(label):
        # Capture is asynchronous and may be partial within its existing deadline.
        # Establish the fixture's intended views before exercising restore.
        def probe():
            cli('monitor-refresh')
            inventory=restore('--state','latest',all_sessions=True)
            observed=[((tab['session'],tab['window_id'],pane.get('pane_id')),pane['binding']['conversation_id'])
                for session in inventory['sessions'] for tab in session['tabs']
                for pane in tab['panes'] if pane.get('binding')]
            panes={pane:identifier for identifier,locations in bindings().items() for pane in locations}
            current={}
            for line in tmux('list-panes','-a','-F','#{session_name}\t#{window_id}\t#{pane_id}').splitlines():
                session,window,pane=line.split('\t')
                if pane in panes:current[session,window,pane]=panes[pane]
            ready=(inventory.get('observation_status')=='complete' and len(current)==3
                and list(current.values()).count(ids[0])==2 and list(current.values()).count(ids[2])==1
                and len(observed)==3 and dict(observed)==current)
            report.setdefault('capture_readiness',{}).setdefault(label,[]).append(dict(
                status=inventory.get('observation_status'),saved_views=len(observed),
                live_views=len(current),ready=ready))
            return inventory['selected_state'] if ready else None
        return wait(probe,'qualified '+label+' capture unavailable')
    original=restore('--state','latest')['selected_state']
    # An unchanged pre-gap observation must not hide newer unassigned work.
    observe()
    unassigned,_=seed('unassigned-after-old-pin');ids.append(unassigned)
    shell(windows[0]);observe()
    count=tmux('list-windows','-a','-F','#{window_id}:#{window_name}')
    uncertain=restore('1','--preview')['outcomes'][0]
    assert uncertain['status']=='held' and uncertain['reason']=='recent_session_assignment_ambiguous',uncertain
    assert tmux('list-windows','-a','-F','#{window_id}:#{window_name}')==count
    exact=restore('--state',original,'1')['outcomes'][0]
    assert exact['conversation_id']==ids[0] and exact['status']=='resumed' and exact['actual']['window_id']==windows[0],exact
    observe()
    report['checks'].append('unchanged-historical-pin-holds-newer-unassigned-work-and-explicit-state-restores-in-place')
    # Keep original recovery geometry pinned, then switch to a non-newest ID.
    restore('1')
    newer,_=seed('native-switched');ids.append(newer)
    newest,_=seed('unassigned-newest');ids.append(newest)
    switched=switch(windows[0],newer)
    shell(windows[0]);observe()
    preview=restore('1','--preview')['outcomes'][0]
    assert preview['conversation_id']==newer and preview['status']=='restoreable',preview
    historical=restore('--state',original,'1','--preview')['outcomes'][0]
    assert historical['conversation_id']==ids[0],historical
    pane=tmux('display-message','-p','-t',windows[0],'#{pane_id}')
    def correction(verb,extra=()):
        value=subprocess.run([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),'sessions','bindings',verb,
            '--home',env['CODEX_HOME'],'--workspace','fixture','--pane',pane,'--thread-id',ids[0],*extra,'--json'],env=env,text=True,capture_output=True,timeout=10)
        assert value.returncode==0,(value.stdout,value.stderr)
        return json.loads(value.stdout)
    plan=correction('preview');correction('correct',('--expected-snapshot',plan['snapshot'],'--idempotency-key','restore-own-view'))
    assert restore('1','--preview')['outcomes'][0]['conversation_id']==ids[0]
    tmux('send-keys','-t',pane,'-l','retained-draft')
    wait(lambda:'retained-draft' in tmux('capture-pane','-p','-t',pane),'draft not visible')
    held=restore('1')['outcomes'][0];assert held['status']=='held',held
    assert 'retained-draft' in tmux('capture-pane','-p','-t',pane)
    tmux('send-keys','-t',pane,'C-u')
    before=tmux('list-windows','-a','-F','#{window_id}:#{window_name}')
    intercept=root/'bound-intercept';intercept.mkdir();pidfile=root/'bound-cli-pid'
    wrapper=intercept/'tmux';real=shutil.which('tmux')
    wrapper.write_text('#!/bin/sh\nfor arg in "$@"; do\ncase "$arg" in *swap-pane*) kill -KILL "$(cat '
        +shlex.quote(str(pidfile))+')"; exit 99 ;; esac\ndone\nexec '+shlex.quote(real)+' "$@"\n')
    wrapper.chmod(0o700)
    command=[str(prefix/'bin/codex-wake'),'--wake-root',str(wake),'restore','--session','fixture','1','--json']
    with (root/'bound-crash.log').open('w') as log:
        child=subprocess.Popen(command,env=dict(env,PATH=str(intercept)+os.pathsep+env['PATH']),stdout=log,stderr=log)
        pidfile.write_text(str(child.pid));assert child.wait(timeout=35)==-9
    staged=wait(lambda:bindings().get(ids[0]),'staged native client not observed')[0]
    survivor=tmux('display-message','-p','-t',staged,'#{pane_pid}')
    restored=restore('1')['outcomes'][0];assert restored['status']=='resumed' and restored['actual']['window_id']==windows[0],restored
    assert tmux('display-message','-p','-t',staged,'#{pane_pid}')==survivor
    report['checks'].append('interrupted-per-tab-intent-reuses-staged-client-before-another-launch')
    assert restore('1')['outcomes'][0]['status']=='already_attached'
    assert tmux('list-windows','-a','-F','#{window_id}:#{window_name}')==before
    report['checks']+=['confirmed-post-pin-non-newest-own-id-wins-over-global-recency','explicit-historical-state-keeps-original-id',
        'explicit-correction-controls-restore-without-live-fabrication','draft-held-with-no-extra-window','existing-tab-name-and-retry-preserved']
    # Later same-process work must follow the pane transferred by recovery.
    switch(windows[0],newer)
    current=restore('1','--preview')['outcomes'][0]
    assert current['conversation_id']==newer and current['status']=='already_attached',current
    report['checks'].append('post-recovery-pane-transfer-retains-later-conversation-switch')
    # Save two real views of A, with duplicate labels and the same project.
    switch(windows[0],ids[0]);switch(windows[1],ids[0])
    for window in windows[:2]:tmux('rename-window','-t',window,'same')
    mirror_state=qualified_capture('mirror')
    shell(windows[0]);tmux('kill-window','-t',windows[1])
    wait(lambda:len(bindings().get(ids[0],[]))==0,'original mirrored clients not gone')
    preview=restore('--state',mirror_state,'--all','--preview')['outcomes']
    assert sum(r['status']=='restoreable' for r in preview)==2,preview
    result=restore('--state',mirror_state,'--all')['outcomes']
    assert sum(r['status']=='resumed' for r in result)==2,result
    assert len(bindings()[ids[0]])==2,bindings()
    count=tmux('list-windows','-a','-F','#{window_id}:#{window_name}')
    processes=tmux('list-panes','-s','-t','fixture','-F','#{pane_id}:#{pane_pid}')
    repeated=restore('--state',mirror_state,'--all')['outcomes']
    assert all(r['status'] in ('already_attached','layout_present') for r in repeated),repeated
    assert tmux('list-windows','-a','-F','#{window_id}:#{window_name}')==count
    assert tmux('list-panes','-s','-t','fixture','-F','#{pane_id}:#{pane_pid}')==processes
    report['checks']+=['saved-intentional-mirrors-restored-per-attachment','only-one-genuinely-missing-tab-recreated',
        'duplicate-name-shared-project-views-stay-distinct','mirror-retry-preserves-all-client-identities']
    switch(windows[0],ids[1])
    count=tmux('list-windows','-a','-F','#{window_id}:#{window_name}')
    processes=tmux('list-panes','-s','-t','fixture','-F','#{pane_id}:#{pane_pid}')
    conflict=restore('--state',mirror_state,'1')['outcomes'][0]
    assert conflict['status']=='held',conflict
    assert tmux('list-windows','-a','-F','#{window_id}:#{window_name}')==count
    assert tmux('list-panes','-s','-t','fixture','-F','#{pane_id}:#{pane_pid}')==processes
    report['checks'].append('active-conflicting-client-held-without-fallback-tab')
    # Save a real mirrored view in each of two registered terminal sessions.
    tmux('new-session','-d','-s','mirror-cross','-n','anchor','exec sleep 120')
    tmux('move-window','-s',windows[0],'-t','mirror-cross:1')
    config=wake/'controller-tabs.json';configured=json.loads(config.read_text())
    configured['workspaces']['cross']=dict(kind='tmux',socket_path=str(root/('tmux-'+str(os.getuid()))/'default'),
        session_id=tmux('display-message','-p','-t','mirror-cross:','#{session_id}'))
    config.write_text(json.dumps(configured))
    switch(windows[0],ids[0])
    cross_state=qualified_capture('cross')
    shell(windows[0])
    wait(lambda:len(bindings().get(ids[0],[]))==1,'cross-session fixture retained extra view')
    result=restore('--state',cross_state,'--all',all_sessions=True)['outcomes']
    views=[r for r in result if r.get('conversation_id')==ids[0]]
    assert len(views)==2 and sorted(r['status'] for r in views)==['already_attached','resumed'],views
    assert len(bindings()[ids[0]])==2,bindings()
    count=tmux('list-windows','-a','-F','#{window_id}:#{window_name}')
    processes=tmux('list-panes','-a','-F','#{pane_id}:#{pane_pid}')
    again=restore('--state',cross_state,'--all',all_sessions=True)['outcomes']
    assert all(r['status'] in ('already_attached','layout_present') for r in again),again
    assert tmux('list-windows','-a','-F','#{window_id}:#{window_name}')==count
    assert tmux('list-panes','-a','-F','#{pane_id}:#{pane_pid}')==processes
    shell(windows[0])
    wait(lambda:len(bindings().get(ids[0],[]))==1,'selected-session mirror fixture retained extra view')
    scoped=restore('--state',cross_state,'--session','mirror-cross','--all',all_sessions=True)['outcomes']
    assert any(r.get('conversation_id')==ids[0] and r['status']=='resumed' for r in scoped),scoped
    assert len(bindings()[ids[0]])==2,bindings()
    report['checks'].append('cross-session-mirrors-recover-missing-view-with-survivor-and-retry')
    # Re-pin pre-move geometry; latest identity follows the exact physical view.
    switch(windows[0],ids[1]);restore('--state',mirror_state,'1')
    moved=restore('1','--preview')['outcomes'][0]
    assert moved['conversation_id']==ids[1] and moved['status']=='already_attached' and moved['actual']['session']=='mirror-cross',moved
    report['checks'].append('post-pin-moved-tab-retains-current-id-and-client-without-extra-tab')
