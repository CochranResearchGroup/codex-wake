"""Wake launch provenance on the existing installed native/tmux fixture."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
import uuid
from types import SimpleNamespace


def launch_case(tmux, workspace, report, root, env, prefix, wake, binary, endpoint):
    from codex_wake.session_binding_cli import request
    from codex_wake.session_launches import LaunchJournal,annotate_bindings,owned_client
    from codex_wake.session_lifecycle import open_session
    mux=str(root/('tmux-'+str(os.getuid()))/'default')
    home=env['CODEX_HOME']
    journal=LaunchJournal(wake)
    parameters=dict(resume=None,new=True,extra_attachment=False,cwd=str(workspace),
                    tmux_session='fixture',tmux_socket=mux,app_server=endpoint,
                    codex_path=str(binary),timeout=5,name='Launch-A',intent='launch-first')
    def live():
        result=request(wake,'list',home=home,app_server=endpoint,tmux_socket=mux)
        assert result['complete'] and result['live_verified'],result
        return result
    def selected(intent):
        return [r for r in live()['bindings'] if owned_client(r,intent)]
    def until(predicate):
        deadline=time.monotonic()+15
        while True:
            value=predicate()
            if value:return value
            assert time.monotonic()<deadline,'launch readiness timed out'
            time.sleep(.05)
    before=tmux('list-windows','-t','fixture','-F','#{window_id}:#{window_name}').splitlines()
    command=[str(prefix/'bin/codex-wake'),'--wake-root',str(wake),'sessions','open',
        '--new','--cwd',str(workspace),'--name','Launch-A','--intent','launch-first',
        '--tmux-session','fixture','--tmux-socket',mux,'--app-server',endpoint,
        '--codex-path',str(binary),'--timeout','5','--json']
    public=subprocess.run(command,env=env,cwd=root,text=True,capture_output=True,timeout=30)
    assert public.returncode==0,(public.stdout,public.stderr)
    first=json.loads(public.stdout)
    assert first['ready'] and first['launch_status']=='confirmed',first
    record=journal.show('launch-first')
    assert record['requested_conversation_id'] is None and record['created_conversation_id']==first['thread_id']
    assert [r['phase'] for r in journal.history('launch-first')][-1]=='prepared'
    original=selected('launch-first')[0]
    repeated=open_session(SimpleNamespace(**parameters),wake)
    assert repeated['ready'] and selected('launch-first')[0]['process']==original['process']
    assert len(tmux('list-windows','-t','fixture','-F','#{window_id}').splitlines())==len(before)+1
    tmux('send-keys','-t',first['window_id'],'-l','/new')
    until(lambda:'/new' in tmux('capture-pane','-p','-t',first['window_id'],'-S','-10'))
    tmux('send-keys','-t',first['window_id'],'Enter')
    switched=until(lambda:next((r for r in selected('launch-first') if r['state']=='confirmed' and r['conversation_id']!=first['thread_id']),None))
    enriched=annotate_bindings(wake,live(),home=home)
    current=next(r for r in enriched['bindings'] if r['attachment_key']==switched['attachment_key'])
    assert current['conversation_id']!=first['thread_id']
    assert current['launch_provenance'][0]['confirmed_conversation_id']==first['thread_id']
    assert journal.show('launch-first')['confirmed_conversation_id']==first['thread_id']
    report['checks'].extend(['new-launch-persists-null-requested-id-before-creation',
        'launch-confirms-exact-displayed-id-and-owned-process','same-intent-retry-keeps-one-client',
        'later-new-switch-preserves-launch-provenance-with-current-binding'])

    # Kill only the disposable launch owner after real new-window completes,
    # before it can record returned pane IDs. The native client survives.
    interrupted=dict(parameters,name='Launch-Crash',intent='launch-crash')
    shim=root/'launch-shim';shim.mkdir()
    real=shutil.which('tmux');marker=root/'interrupted-launch.json'
    wrapper=shim/'tmux'
    wrapper.write_text('#!/usr/bin/env python3\nimport os,sys,subprocess,json\n'
        +'real='+repr(real)+'\nmarker='+repr(str(marker))+'\n'
        +'if "new-window" in sys.argv[1:] and "Launch-Crash" in sys.argv[1:]:\n'
        +' r=subprocess.run([real,*sys.argv[1:]],capture_output=True,text=True)\n'
        +' if r.returncode==0:\n'
        +'  open(marker,"w").write(json.dumps({"created":r.stdout}))\n'
        +'  os.kill(os.getppid(),9)\n  os._exit(0)\n'
        +'os.execv(real,[real,*sys.argv[1:]])\n')
    wrapper.chmod(0o700)
    code=('import json,sys;from types import SimpleNamespace;from pathlib import Path;'
          'from codex_wake.session_lifecycle import open_session;'
          'open_session(SimpleNamespace(**json.loads(sys.argv[1])),Path(sys.argv[2]))')
    child=subprocess.Popen([str(prefix/'bin/python'),'-c',code,json.dumps(interrupted),str(wake)],
        env=dict(env,PATH=str(shim)+os.pathsep+env['PATH']),cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    _,error=child.communicate(timeout=30)
    assert child.returncode==-signal.SIGKILL and marker.exists(),(child.returncode,error)
    pending=journal.show('launch-crash')
    assert pending['status']=='pending' and pending['phase']=='starting_client' and not pending.get('pane_id'),pending
    survivor=until(lambda:next((r for r in selected('launch-crash') if r['state']=='confirmed'),None))
    windows_before=tmux('list-windows','-t','fixture','-F','#{window_id}:#{window_name}').splitlines()
    recovered=open_session(SimpleNamespace(**interrupted),wake)
    assert recovered['ready'] and recovered['launch_status']=='confirmed',recovered
    assert selected('launch-crash')[0]['process']==survivor['process']
    assert tmux('list-windows','-t','fixture','-F','#{window_id}:#{window_name}').splitlines()==windows_before
    assert all(row in windows_before for row in before)
    report['checks'].extend(['crash-after-window-before-placement-receipt-retains-pending-intent',
        'retry-reconciles-nonce-owned-same-client-with-no-extra-tab','unrelated-window-names-and-count-preserved'])

    # Existing selected-profile private/no-daemon foreground launch: use the
    # internal store catalog rather than fabricate a shared daemon attachment.
    import hashlib
    from codex_wake.tab_profile_create import TabProfileCreate
    from codex_wake.controller_tab_adapters import TmuxAttachmentTransport
    private_home=root/'accounts/codex-private'
    private_home.mkdir(mode=0o700)
    shutil.copy2(Path(home)/'models.json',private_home/'models.json')
    (private_home/'config.toml').write_text((Path(home)/'config.toml').read_text().replace(home,str(private_home)))
    schemas=[int(p.stem[6:]) for p in Path(home).glob('state_*.sqlite') if p.stem[6:].isdigit()]
    manifest=root/'native-launch-builds.json'
    manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(modded=dict(
        executable=str(binary),sha256=hashlib.sha256(Path(binary).read_bytes()).hexdigest(),
        upstream_version='0.174.0',revision='native-launch-qualified',source='private-native-fixture',
        read_schemas=schemas,backend='private')))))
    (wake/'controller-accounts.toml').write_text('[profiles]\nstate_root='+json.dumps(str(private_home.parent))+
        '\nselection_mode="launcher"\nknown_profiles=["test","private"]\nshared_links=[]\n'
        '[accounts]\nenabled=["codex-test","codex-private"]\n[builds]\nmanifest='+json.dumps(str(manifest))+'\n')
    (wake/'controller-accounts.toml').chmod(0o600)
    private_ids=[]
    for label in ('A','B'):
        identifier=str(uuid.uuid4());private_ids.append(identifier)
        stamp='2026-11-20T00:00:00Z'
        rollout=private_home/'sessions/2026/11/20'/('rollout-2026-11-20T00-00-00-'+identifier+'.jsonl')
        rollout.parent.mkdir(parents=True,exist_ok=True)
        meta=dict(id=identifier,session_id=identifier,timestamp=stamp,cwd=str(workspace),
            originator='codex_cli_rs',cli_version='0.174.0',source='cli',model_provider='placement_fixture',
            base_instructions=dict(text='Synthetic private launch history.'))
        rollout.write_text(json.dumps(dict(timestamp=stamp,type='session_meta',payload=meta))+'\n'+
            json.dumps(dict(timestamp=stamp,type='response_item',payload=dict(type='message',role='user',
                content=[dict(type='input_text',text='Synthetic private saved work '+label+'.')])) )+'\n')
    owner=TabProfileCreate(wake,host='fixture',environment='fixture')
    transport=TmuxAttachmentTransport(mux,'$0')
    private=owner.create('private',transport=transport,name='Private-Launch',cwd=str(workspace),
                         deadline=time.monotonic()+20,guard=lambda:None)
    assert private['status']=='applied',private
    private_intent=private['launch_intent']
    def private_view():
        observed=request(wake,'list',home=str(private_home),
            app_server='unix://'+str(private_home/'no-daemon.sock'),tmux_socket=mux)
        enriched=annotate_bindings(wake,observed,home=str(private_home))
        report['private_probe']=enriched
        bound=[row for row in enriched['bindings'] if row['state']=='confirmed' and owned_client(row,private_intent)]
        return bound[0] if bound else None
    until(lambda:tmux('display-message','-p','-t',private['window']['window_id'],'#{pane_title}').endswith('...'))
    tmux('send-keys','-t',private['window']['window_id'],'-l','/resume '+private_ids[0])
    until(lambda:'/resume '+private_ids[0] in tmux('capture-pane','-p','-t',private['window']['window_id'],'-S','-10'))
    tmux('send-keys','-t',private['window']['window_id'],'Enter')
    try:actual=until(private_view)
    except AssertionError:
        report['private_failure_pane']=tmux('capture-pane','-p','-t',private['window']['window_id'],'-S','-30')
        report['private_launch_result']=private
        raise
    confirmed=journal.show(private_intent)
    assert confirmed['status']=='confirmed' and confirmed['confirmation_source']=='native_store',confirmed
    assert actual['evidence']=='client_identity_and_native_store'
    argv=Path('/proc',str(actual['process']['pid']),'cmdline').read_bytes().split(b'\0')
    assert b'--no-daemon' in argv and b'--remote' not in argv
    first_private_id=actual['conversation_id']
    assert first_private_id==private_ids[0],actual
    initial_confirmation_id=confirmed['confirmed_conversation_id']
    tmux('send-keys','-t',private['window']['window_id'],'-l','/new')
    until(lambda:'/new' in tmux('capture-pane','-p','-t',private['window']['window_id'],'-S','-10'))
    tmux('send-keys','-t',private['window']['window_id'],'Enter')
    until(lambda:'Where should the new conversation run?' in tmux('capture-pane','-p','-t',private['window']['window_id'],'-S','-10'))
    tmux('send-keys','-t',private['window']['window_id'],'Enter')
    try:until(lambda:tmux('display-message','-p','-t',private['window']['window_id'],'#{pane_title}')!=first_private_id[:29]+'...')
    except AssertionError:
        report['private_switch_failure_pane']=tmux('capture-pane','-p','-t',private['window']['window_id'],'-S','-40')
        raise
    private_view()
    tmux('send-keys','-t',private['window']['window_id'],'-l','/resume '+private_ids[1])
    until(lambda:'/resume '+private_ids[1] in tmux('capture-pane','-p','-t',private['window']['window_id'],'-S','-10'))
    tmux('send-keys','-t',private['window']['window_id'],'Enter')
    changed=until(lambda:next((row for row in [private_view()] if row and row['conversation_id']==private_ids[1]),None))
    assert changed['process']==actual['process']
    assert journal.show(private_intent)['confirmed_conversation_id']==initial_confirmation_id
    history=request(wake,'history',home=str(private_home),selector=changed['attachment_key'])['events']
    assert history[0]['conversation_id']==changed['conversation_id'] and any(e['conversation_id']==first_private_id for e in history)
    assert tmux('display-message','-p','-t',private['window']['window_id'],'#{window_name}')=='Private-Launch'
    report['checks'].extend(['private-no-daemon-selected-profile-confirms-through-internal-native-store',
        'private-confirmation-source-is-not-daemon-attestation',
        'private-new-switch-persists-current-id-and-original-launch-provenance',
        'registered-home-identity-title-survives-foreground-build-launch'])
