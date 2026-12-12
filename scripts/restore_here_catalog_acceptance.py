"""Real native --here restore of a conversation absent from the active layout pin."""
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time


def unbound_here_case(tmux,bindings,ids,windows,workspace,report,cli,root,env,prefix,wake,binary,seed_native,*,associated=False):
    from codex_wake.environment_roster import EnvironmentRoster
    from codex_wake.restore_history import RecoveryHistory
    manifest=root/'builds.json'
    manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=dict(
        executable=str(binary.resolve()),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
        selection='pinned',upstream_version='unseen-capability-qualified',revision='acceptance-selected',
        source='https://github.com/openai/codex/releases/download/fixture/native')))))
    with (wake/'controller-accounts.toml').open('a') as stream:
        stream.write('\n[builds]\nmanifest='+json.dumps(str(manifest))+'\n')
    initial=json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),'restore','--json'],env=env,text=True))
    pin=initial['selected_state']
    RecoveryHistory(EnvironmentRoster(wake).directory,initial['server']).start(pin)
    project=root/'unbound-project';project.mkdir()
    with (Path(env['CODEX_HOME'])/'config.toml').open('a') as stream:
        stream.write('\n[projects.'+json.dumps(str(project))+']\ntrust_level="trusted"\n')
    identifier,_=seed_native('unbound-sdk',cwd=project);ids.append(identifier)
    target=tmux('new-window','-dP','-F','#{window_id}','-t','fixture:','-n','unbound-sdk','-c',str(project),
        "env PS1='fixture$ ' bash --noprofile --norc -i")
    if associated:
        second,_=seed_native('second-same-directory',cwd=project);ids.append(second)
        peer=tmux('new-window','-dP','-F','#{window_id}','-t','fixture:','-n','peer','-c',str(project),
            "env PS1='fixture$ ' bash --noprofile --norc -i")
        pane=tmux('display-message','-p','-t',target,'#{pane_id}')
        def association(verb,*extra):
            return json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),
                'sessions','bindings',verb,'--home',env['CODEX_HOME'],'--workspace','fixture','--pane',pane,*extra,'--json'],env=env,text=True,timeout=10))
        candidates=association('preview')
        assert {r['id'] for r in candidates['candidates']}=={identifier,second},candidates
        assert not (wake/'tab-binding-corrections').exists()
        proposal=association('preview','--thread-id',identifier)
        correction=association('correct','--thread-id',identifier,'--expected-snapshot',proposal['snapshot'],'--idempotency-key','fixture-current-unbound')
        assert correction['status']=='corrected' and correction['terminal_effects'] is False,correction
        peer_before=tmux('display-message','-p','-t',peer,'#{window_id} #{pane_id} #{pane_pid}')
        report['checks'].append('same-cwd-recovery-candidates-scoped-and-explicit-correction-recorded-without-launch')
    before=tmux('list-windows','-a','-F','#{window_id} #{window_name}')
    def invoke(label, preview=False):
        output=root/(label+'.json')
        command=shlex.join([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),'restore','--here',*(['--preview'] if preview else []),'--json'])
        tmux('send-keys','-t',target,'-l',command+' > '+shlex.quote(str(output)))
        tmux('send-keys','-t',target,'Enter')
        until=time.monotonic()+30
        while not output.exists() or not output.stat().st_size:
            assert time.monotonic()<until,('fixture CLI output unavailable',label,tmux('capture-pane','-p','-t',target))
            time.sleep(.05)
        return json.loads(output.read_text())
    preview=invoke('unbound-preview',True)
    row=preview['outcomes'][0]
    assert preview['selected_state']==pin and row['conversation_id']==identifier and row['status']=='restoreable',preview
    assert row['binding_selection']['evidence']=='unbound_unique_catalog',row
    if associated:assert row['binding_selection']['recovery_association']==correction['receipt_id'],row
    report['checks'].append('real-here-preview-finds-exact-conversation-absent-from-active-pin')
    restored=invoke('unbound-apply')
    row=restored['outcomes'][0]
    assert row['status']=='resumed' and row['conversation_id']==identifier and row['actual']['window_id']==target,restored
    assert tmux('list-windows','-a','-F','#{window_id} #{window_name}')==before
    report['checks'].append('real-here-resumes-selected-native-in-former-tab-with-unchanged-names-and-count')
    until=time.monotonic()+10
    while not bindings().get(identifier):
        assert time.monotonic()<until
        time.sleep(.05)
    assert len(bindings()[identifier])==1
    report['checks'].append('single-exact-native-client-after-unbound-here-restore')
    if associated:
        assert tmux('display-message','-p','-t',peer,'#{window_id} #{pane_id} #{pane_pid}')==peer_before
        assert not bindings().get(second)
        report['checks'].append('explicit-selected-client-only-peer-process-preserved-no-duplicate-window')
        return
    # Recheck the live native attachment without typing into the active TUI.
    from codex_wake.restore_local import LocalRecovery,capture_record
    from codex_wake.restore_here_catalog import select_unbound
    from codex_wake.process import process_identity
    raw=tmux('list-panes','-t',target,'-F','#{pane_id}\t#{pane_pid}\t#{window_index}').split('\t')
    pane,pid,index=raw;birth=process_identity(int(pid))
    destination=dict(server=initial['server'],session='fixture',session_id=tmux('display-message','-p','-t',pane,'#{session_id}'),
        window_id=target,pane_id=pane,index=int(index),title='unbound-sdk',cwd=str(project))
    selected=select_unbound(wake,initial['sessions'],destination)
    record,reason=capture_record(selected);assert not reason
    runtime=LocalRecovery(wake).runtime(selected)
    again=runtime.binding(record,runtime.context(selected['workspace']))
    assert again['state']=='ready' and again['window_id']==target,again
    assert process_identity(int(pid))==birth and len(bindings()[identifier])==1
    report['checks'].append('repeat-readonly-selection-recognizes-existing-client-without-duplicate')
