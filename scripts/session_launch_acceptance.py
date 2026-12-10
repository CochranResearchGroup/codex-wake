"""Wake launch provenance on the existing installed native/tmux fixture."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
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
    first=open_session(SimpleNamespace(**parameters),wake)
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
