"""Stored recency plus tab lineage through real restore/native/tmux and the internal catalog."""
import json
import os
import sys
from pathlib import Path
import shutil
import shlex
import subprocess
import time


def recent_case(tmux, bindings, ids, windows, workspace, report, cli, root, env, prefix, wake, seed):
    def restore(*argv):
        return json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'), '--wake-root', str(wake),
            'restore', '--session', 'fixture', *argv, '--json'], env=env, text=True))
    def wait(read, label):
        until=time.monotonic()+15
        while not read():
            assert time.monotonic()<until, label
            time.sleep(.05)
    old=ids[0]
    pinned=restore('--title','native-0')
    assert pinned['outcomes'][0]['status']=='already_attached'
    state=pinned['selected_state']
    new,command=seed('native-0-current')
    ids.append(new)
    # Reproduce the retained former binding through the public observation
    # store; the exact new session itself is seeded in the real native store.
    from codex_wake.environment_roster import EnvironmentRoster
    sample=cli('monitor-status')['snapshot']
    changed=False
    for resource in sample['resources']:
        for pane in resource.get('traits',{}).get('panes',[]):
            binding=pane.get('binding') or {}
            if binding.get('conversation_id')==old:
                resource['server_generation']=pinned['outcomes'][0]['actual']['server_generation']
                binding['conversation_id']=new
                changed=True
    assert changed, 'old recorded binding missing'
    EnvironmentRoster(wake).observe(sample,sample['resources'])
    catalog=json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'), 'sessions', 'catalog', 'list',
        '--home', env['CODEX_HOME'], '--cwd', str(workspace), '--limit', '128', '--json'],env=env,text=True))['sessions']
    assert catalog[0]['id']==new, catalog
    tmux('respawn-pane','-k','-t',windows[0],'-c',str(workspace),"env PS1='fixture$ ' bash --noprofile --norc -i")
    wait(lambda: not bindings().get(old),'lost native client remained attached')
    before=tmux('list-windows','-t','fixture','-F','#{window_id} #{window_name}')
    preview=restore('--title','native-0','--preview')['outcomes'][0]
    assert preview['conversation_id']==new and preview['status']=='restoreable', preview
    peers=restore('--all','--preview')['outcomes']
    assert {o['conversation_id'] for o in peers if o['status']=='already_attached'}==set(ids[1:3]), peers
    applied=restore('--title','native-0')['outcomes'][0]
    if applied.get('status')!='resumed':
        report['recent_failure'] = dict(expected=new, bindings=bindings(), pane=tmux('capture-pane','-p','-t',windows[0])[-1500:])
    assert applied['conversation_id']==new and applied['status']=='resumed', applied
    assert applied['actual']['window_id']==windows[0], applied
    assert tmux('list-windows','-t','fixture','-F','#{window_id} #{window_name}')==before
    assert len(bindings()[new])==1 and not bindings().get(old)
    repeated=restore('--title','native-0')['outcomes'][0]
    assert repeated['conversation_id']==new and repeated['status']=='already_attached', repeated
    historical=restore('--state',state,'--title','native-0','--preview')['outcomes'][0]
    assert historical['conversation_id']==old and historical['status']=='held', historical
    report['checks'].append('newest-per-tab-store-binding-supersedes-old-pin-with-shared-cwd-peers-distinct')
    report['checks'].append('explicit-historical-state-keeps-exact-older-session-without-replacing-active-client')

    # A real replacement tmux server invalidates old window generations. The
    # invoking tab retains its slot/cwd but its display title is now generic.
    from codex_wake.process import process_identity
    server=int(tmux('display-message','-p','#{pid}'))
    birth=process_identity(server)
    tmux('kill-server')
    wait(lambda: process_identity(server)!=birth,'old private server remained alive')
    socket=Path(env['TMUX_TMPDIR'])/('tmux-'+str(os.getuid()))/'default'
    socket.unlink(missing_ok=True)
    socket.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    tmux('new-session','-d','-s','fixture','-n','notes','-x','140','-y','45','exec sleep 180')
    tmux('set-option','-g','automatic-rename','off')
    tmux('new-session','-d','-s','other','-n','duplicate','sleep 180')
    tmux('new-window','-d','-t','other:','-n','duplicate','sleep 180')
    current=[]
    for index,title in enumerate(('codex','native-1','native-2'),1):
        current.append(tmux('new-window','-d','-P','-F','#{window_id}','-t','fixture:'+str(index),
            '-n',title,'-c',str(workspace),"env PS1='fixture$ ' bash --noprofile --norc -i"))
    wait(lambda: 'fixture$' in tmux('capture-pane','-p','-t',current[0]),'rebuilt invoking shell not ready')
    def inside(*argv):
        output=root/('recent-here-'+str(time.monotonic_ns())+'.json')
        command=shlex.join([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),'restore','--here',*argv,'--json'])
        tmux('send-keys','-t',current[0],'-l',command+' > '+shlex.quote(str(output)))
        tmux('send-keys','-t',current[0],'Enter')
        wait(lambda: output.exists() and output.stat().st_size,'rebuilt invoking restore did not return')
        return json.loads(output.read_text())
    preview=inside('--preview')
    assert preview.get('outcomes',[{}])[0].get('conversation_id')==new,preview
    assert preview['outcomes'][0]['expected']['title']=='codex',preview
    count=tmux('list-windows','-a','-F','#{window_id} #{window_name}')
    resumed=inside()['outcomes'][0]
    assert resumed['status']=='resumed' and resumed['conversation_id']==new,resumed
    assert resumed['actual']['window_id']==current[0] and resumed['actual']['title']=='codex',resumed
    assert tmux('list-windows','-a','-F','#{window_id} #{window_name}')==count
    report['checks'].append('rebuilt-renamed-invoking-tab-uses-unclaimed-index-cwd-and-newest-own-session')



def single_pin_case(tmux, ids, windows, workspace, report, cli, env, prefix, wake):
    """A historical one-tab layout cannot claim a newer same-cwd peer."""
    from codex_wake.environment_roster import EnvironmentRoster
    sample=cli('monitor-status')['snapshot']
    # Exercise duplicate labels at the public utility boundary without
    # altering the native observer's own session-name state.
    real_recent=shutil.which('codex-recent')
    tool_dir=wake.parent/'recent-tool'
    tool_dir.mkdir()
    tool=tool_dir/'codex-recent'
    tool.write_text('#!'+sys.executable+'\nimport json,subprocess,sys\n'
        +'rows=json.loads(subprocess.check_output(['+repr(real_recent)+',*sys.argv[1:]],text=True))\n'
        +'for row in rows:\n if row["id"]=='+repr(ids[2])+': row["name"]="native-0"\n'
        +'print(json.dumps(rows))\n')
    tool.chmod(0o700)
    env['PATH']=str(tool_dir)+os.pathsep+env['PATH']
    tmux('rename-window','-t',windows[2],'native-0')
    cli('monitor-refresh')
    sample=cli('monitor-status')['snapshot']
    resources=[r for r in sample['resources'] if r.get('window',{}).get('window_id')==windows[0]
               or r.get('terminal_session')=='other']
    assert any(r.get('window',{}).get('window_id')==windows[0] for r in resources)
    EnvironmentRoster(wake).observe(sample,resources)
    def restore(*argv):
        return json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),
            'restore','--session','fixture',*argv,'--json'],env=env,text=True))
    state=restore('--state','latest')['selected_state']
    pinned=restore('--state',state,'--title','native-0')
    assert pinned['outcomes'][0].get('conversation_id')==ids[0],pinned
    preview=restore('--title','native-0','--preview')['outcomes'][0]
    assert preview['conversation_id']==ids[0] and preview['actual']['window_id']==windows[0],preview
    report['checks'].append('historical-single-tab-pin-cannot-claim-newer-current-shared-cwd-peer')


def overlap_case(tmux, bindings, ids, windows, workspace, report, cli, env, prefix, wake, seed):
    """Shared historical ownership cannot be resolved by numeric tab order."""
    from codex_wake.environment_roster import EnvironmentRoster
    for window in windows[:2]:
        tmux('rename-window','-t',window,'Common')
    cli('monitor-refresh')
    def restore(*argv):
        return json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),
            'restore','--session','fixture',*argv,'--json'],env=env,text=True))
    state=restore('--state','latest')['selected_state']
    pinned=restore('--state',state,'1')
    generation=pinned['outcomes'][0]['actual']['server_generation']
    new,_=seed('newer-shared')
    ids.append(new)
    sample=cli('monitor-status')['snapshot']
    for window in windows[:2]:
        tmux('respawn-pane','-k','-t',window,'-c',str(workspace),"env PS1='fixture$ ' bash --noprofile --norc -i")
    until=time.monotonic()+10
    while any(bindings().get(identifier) for identifier in ids[:2]):
        assert time.monotonic()<until
        time.sleep(.05)
    unassigned=[row for row in restore('--all','--preview')['outcomes'] if row['title']=='Common']
    assert len(unassigned)==2 and all(row['status']=='held' and row.get('reason')=='recent_session_assignment_ambiguous'
                                      for row in unassigned),unassigned
    report['checks'].append('unassigned-newer-shared-cwd-session-prevents-silent-older-pin-fallback')
    changed=0
    for resource in sample['resources']:
        for pane in resource.get('traits',{}).get('panes',[]):
            binding=pane.get('binding') or {}
            if binding.get('conversation_id') in ids[:2]:
                resource['server_generation']=generation
                binding['conversation_id']=new
                changed+=1
    assert changed==2
    EnvironmentRoster(wake).observe(sample,sample['resources'])
    for window in windows[:2]:
        tmux('respawn-pane','-k','-t',window,'-c',str(workspace),"env PS1='fixture$ ' bash --noprofile --norc -i")
    until=time.monotonic()+10
    while any(bindings().get(identifier) for identifier in ids[:2]):
        assert time.monotonic()<until
        time.sleep(.05)
    outcomes=restore('--all','--preview')['outcomes']
    common=[row for row in outcomes if row['title']=='Common']
    assert len(common)==2 and all(row['status']=='held' and row.get('reason')=='recent_session_assignment_ambiguous'
                                 for row in common),common
    assert next(row for row in outcomes if row['title']=='native-2')['conversation_id']==ids[2]
    report['checks'].append('overlapping-same-title-lineages-held-without-assigning-new-session-by-tab-order')


def stale_context_case(tmux, bindings, ids, windows, workspace, report, cli, env, prefix, wake):
    """A peer created after the cached snapshot invalidates cwd-only selection."""
    sample=cli('monitor-status')['snapshot']
    native=next(p['binding']['native_source'] for r in sample['resources']
                for p in r.get('traits',{}).get('panes',[]) if (p.get('binding') or {}).get('conversation_id')==ids[2])
    for window in windows[1:]:
        tmux('kill-window','-t',window)
    until=time.monotonic()+10
    while any(bindings().get(identifier) for identifier in ids[1:]):
        assert time.monotonic()<until
        time.sleep(.05)
    cli('monitor-refresh')
    def restore(*argv):
        return json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),
            'restore','--session','fixture',*argv,'--json'],env=env,text=True))
    state=restore('--state','latest')['selected_state']
    assert restore('--state',state,'--title','native-0')['outcomes'][0]['conversation_id']==ids[0]
    command=shlex.join([native['executable'],'--remote',native['endpoint'],'resume',ids[2],'--no-alt-screen'])
    peer=tmux('new-window','-d','-P','-F','#{window_id}','-t','fixture:','-n','new-peer','-c',str(workspace),command)
    until=time.monotonic()+15
    while not bindings().get(ids[2]):
        assert time.monotonic()<until
        time.sleep(.05)
    preview=restore('--title','native-0','--preview')['outcomes'][0]
    assert preview['conversation_id']!=ids[2] and preview['status']=='held',preview
    assert preview['reason']=='recent_session_assignment_ambiguous',preview
    assert tmux('display-message','-p','-t',peer,'#{pane_current_command}')=='codex'
    report['checks'].append('new-peer-after-cached-snapshot-prevents-false-cwd-uniqueness')


def pending_case(tmux, bindings, ids, windows, workspace, report, cli, root, env, prefix, wake, seed, binary):
    """A store-only choice remains the same owned client after interruption."""
    import hashlib
    manifest=root/'pending-builds.json'
    manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=dict(
        executable=str(binary.resolve()),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),selection='pinned',
        upstream_version='unseen-capability-qualified',revision='fixture',source='https://github.com/openai/codex/releases/download/fixture/native')))))
    with (wake/'controller-accounts.toml').open('a') as out:out.write('\n[builds]\nmanifest='+json.dumps(str(manifest))+'\n')
    for window in windows[1:]:
        tmux('kill-window','-t',window)
    cli('monitor-refresh')
    def restore(*argv):
        return json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),
            'restore','--session','fixture',*argv,'--json'],env=env,text=True))
    state=restore('--state','latest')['selected_state']
    restore('--state',state,'--title','native-0')
    new,_=seed('unseen-newest')
    ids.append(new)
    tmux('respawn-pane','-k','-t',windows[0],'-c',str(workspace),"env PS1='fixture$ ' bash --noprofile --norc -i")
    until=time.monotonic()+10
    while bindings().get(ids[0]):
        assert time.monotonic()<until
        time.sleep(.05)
    shutil.rmtree(wake/'tab-bindings',ignore_errors=True)
    before=tmux('list-windows','-a','-F','#{window_id} #{window_name}')
    intercept=root/'pending-intercept'
    intercept.mkdir()
    pidfile=root/'pending-cli-pid'
    real_tmux=shutil.which('tmux')
    tool=intercept/'tmux'
    tool.write_text('#!/bin/sh\nfor arg in "$@"; do\ncase "$arg" in *swap-pane*) kill -KILL "$(cat '
        +shlex.quote(str(pidfile))+')"; exit 99 ;; esac\ndone\nexec '+shlex.quote(real_tmux)+' "$@"\n')
    tool.chmod(0o700)
    command=[str(prefix/'bin/codex-wake'),'--wake-root',str(wake),'restore','--session','fixture','--title','native-0','--json']
    with (root/'pending-crash.log').open('w') as log:
        child=subprocess.Popen(command,env=dict(env,PATH=str(intercept)+os.pathsep+env['PATH']),stdout=log,stderr=log)
        pidfile.write_text(str(child.pid))
        code=child.wait(timeout=30)
        report['pending_child_exit']=code
        if code!=-9:report['pending_child_output']=(root/'pending-crash.log').read_text()[-6000:]
        assert code==-9,report.get('pending_child_output')
    until=time.monotonic()+15
    while not bindings().get(new):
        assert time.monotonic()<until
        time.sleep(.05)
    pane=bindings()[new][0]
    original_pid=tmux('display-message','-p','-t',pane,'#{pane_pid}')
    resumed=restore('--title','native-0')['outcomes'][0]
    assert resumed['conversation_id']==new and resumed['status']=='resumed',resumed
    assert resumed['actual']['window_id']==windows[0],resumed
    assert tmux('display-message','-p','-t',pane,'#{pane_pid}')==original_pid
    assert tmux('list-windows','-a','-F','#{window_id} #{window_name}')==before
    assert len(bindings()[new])==1
    report['checks'].append('interrupted-store-only-choice-reuses-owned-client-in-original-tab')
