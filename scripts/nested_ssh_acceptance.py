"""Installed CLI qualification on private source/remote tmux servers and real loopback SSH."""
import argparse
from contextlib import ExitStack
import getpass
import hashlib
import json
import os
from pathlib import Path
import shlex
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from restore_loopback_ssh import endpoint
from websockets.sync.server import unix_serve


def eventually(operation, *, seconds=12):
    deadline = time.monotonic() + seconds
    while True:
        result = operation()
        if result:
            return result
        if time.monotonic() >= deadline:
            raise AssertionError(f'No expected result from {operation.__name__}')
        time.sleep(.08)


def run(cli, root):
    import codex_wake
    from codex_wake.controller_hosts import HostRegistry
    from codex_wake.native_clock import configuration
    from codex_wake.process import process_identity
    from codex_wake.shortcut_store import write
    from codex_wake.sessions import explicit_terminal_absent
    from codex_wake.restore_history import digest

    package = Path(codex_wake.__file__).resolve().parent
    assert package.is_relative_to(Path(sys.prefix)) and not os.environ.get('PYTHONPATH')
    assert cli.samefile(Path(sys.prefix) / 'bin/codex-wake')
    repo = Path(__file__).resolve().parents[1]
    sha = subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
    modules = ('direct_ssh','direct_ssh_mux','direct_ssh_mux_restore','direct_ssh_window','direct_ssh_receiver',
               'direct_ssh_observation','restore_direct_ssh','environment_roster','restore_selection','restore_batch','restore_cli')
    fingerprints = {}
    for module in modules:
        name = module + '.py'
        data = (package/name).read_bytes()
        tracked = subprocess.check_output(['git','show',sha+':src/codex_wake/'+name],cwd=repo)
        assert data == tracked == (repo/'src/codex_wake'/name).read_bytes(), name
        fingerprints[name] = hashlib.sha256(data).hexdigest()

    wake, home, cwd = (root/item for item in ('wake', 'native-home', 'work'))
    for path in (wake, home, cwd):
        path.mkdir(mode=0o700)
    src, dst = root/'source.sock', root/'remote.sock'
    env = {k:os.environ[k] for k in ('PATH','LANG') if k in os.environ}
    env.update(HOME=str(root), TERM='xterm-256color', CODEX_HOME=str(home), BYOBU_RESTORE_SESSION='source',
               CODEX_WAKE_STABLE_TIME_CONFIG=configuration() or '')
    def command(*args, ok=True):
        result = subprocess.run(args, capture_output=True, cwd=cwd, env=env, text=True, timeout=45)
        if ok:
            assert not result.returncode, (args, result.stderr, result.stdout)
        return result.stdout.strip()
    def tm(sock, *args, ok=True):
        return command('tmux','-f','/dev/null','-S',sock,*args,ok=ok)
    def api(*args):
        return json.loads(command(cli, '--wake-root', wake, *args, '--json'))
    def restore(*args):
        return api('restore', '--session','source', *args)
    def start_source():
        tm(src,'new-session','-d','-s','source','-n','anchor','-c',cwd,'/bin/sh')
        tm(src,'set-option','-g','automatic-rename','off')
    def restart_source():
        census_tree(int(tm(src,'display-message','-p','#{pid}')))
        tm(src,'kill-server')
        eventually(lambda: explicit_terminal_absent(str(src)))
        start_source()
    def send(sock, target, word):
        tm(sock,'send-keys','-t',target,'-l',word)
        tm(sock,'send-keys','-t',target,'Enter')
    def screen(sock, target):
        return tm(sock,'capture-pane','-p','-t',target,ok=False)
    def tmux_clients():
        return tm(dst,'list-clients','-F','#{client_pid} #{client_tty} #{client_control_mode} #{session_name} #{window_id}').splitlines()
    def session_count():
        return len(tm(dst,'list-sessions','-F','#{session_id}',ok=False).splitlines())
    def windows(sock):
        return tm(sock,'list-windows','-a','-F','#{window_id} #{window_name}').splitlines()
    def select(state, *tokens):
        return restore('--state', state, *tokens)['outcomes']
    ids = [str(uuid.uuid4()), str(uuid.uuid4())]
    harness = root/'codex'
    code = root/'harness.c'
    code.write_text(r'''#include <stdio.h>
#include <string.h>
int main(int argc, char **argv) {
    const char *id = argv[argc-1];
    printf("READY %s\n", id);
    fflush(stdout);
    char buf[2048];
    while (fgets(buf, sizeof(buf), stdin)) {
        printf("REPLY %s %s", id, buf);
        fflush(stdout);
    }
    return 0;
}
''')
    subprocess.run(['cc','-o',harness,code],check=True)
    native = 'unix://' + str(root/'native.sock')
    methods = []
    def protocol(ws):
        for raw in ws:
            message = json.loads(raw)
            if 'id' not in message:
                continue
            method = message['method']
            methods.append(method)
            if method == 'initialize':
                value = dict(codexHome=str(home))
            elif method == 'thread/loaded/list':
                value = dict(data=ids, nextCursor=None)
            elif method == 'thread/list':
                value = dict(data=[dict(id=i,cwd=str(cwd),modelProvider='isolated') for i in ids],nextCursor=None)
            elif method == 'thread/read':
                identifier = message['params']['threadId']
                assert identifier in ids and message['params']['includeTurns'] is False
                value = dict(thread=dict(id=identifier,cwd=str(cwd),modelProvider='isolated',status=dict(type='idle')))
            else:
                raise AssertionError(method)
            ws.send(json.dumps(dict(id=message['id'], result=value)))

    cfg, receiver = root/'destination.json', root/'receiver'
    prefix = [str(cli),'ssh-views','destination','--config',str(cfg)]
    receiver.write_text('#!'+sys.executable+'\nimport os,shlex\n'
        +'args=shlex.split(os.environ.get("SSH_ORIGINAL_COMMAND",""))\n'
        +'prefix='+repr(prefix)+'\n'
        +'os.environ.update('+repr(dict(HOME=str(root),CODEX_HOME=str(home),TERM='xterm-256color'))+')\n'
        +'os.chdir('+repr(str(cwd))+')\n'
        +'if args in (["manual","managed"],["manual","initial-second"]):\n'
        +'    os.execv("/usr/bin/tmux",["tmux","-S",'+repr(str(dst))+',"attach-session","-t","="+args[1]])\n'
        +'if args[:len(prefix)] == prefix and args[len(prefix):len(prefix)+1] in (["inventory"],["retain-layouts"],["check"],["present"]):\n'
        +'    os.execv(prefix[0],args)\nraise SystemExit(2)\n')
    receiver.chmod(0o700)
    births = {}
    def native_processes():
        # Compare only foreground executables to this fixture's unique binary.
        found = {}
        for entry in Path('/proc').iterdir():
            if not entry.name.isdecimal():
                continue
            try:
                if (entry/'exe').samefile(harness):
                    argv = (entry/'cmdline').read_bytes().split(b'\0')
                    exact = [i for i in ids if i.encode() in argv]
                    assert len(exact)==1
                    found.setdefault(exact[0],[]).append(int(entry.name))
            except (PermissionError, ProcessLookupError, FileNotFoundError):
                continue
        return found
    def native_counts():
        found = native_processes()
        for processes in found.values():
            census(processes)
        return {key:len(found.get(key,[])) for key in ids}
    def census(pids):
        for pid in pids:
            if birth := process_identity(int(pid)):
                births[int(pid)] = birth
    def census_tree(root_pid):
        todo = [root_pid]
        seen = set()
        while todo:
            pid = todo.pop()
            if pid in seen:
                continue
            seen.add(pid)
            census([pid])
            try:
                children = (Path('/proc')/str(pid)/'task'/str(pid)/'children').read_text()
            except (FileNotFoundError, ProcessLookupError):
                continue
            todo.extend(int(item) for item in children.split())
    def live(pid, birth):
        try:
            return process_identity(pid)==birth and (Path('/proc')/str(pid)/'stat').read_text().rsplit(')',1)[1].split()[0]!='Z'
        except (FileNotFoundError, ProcessLookupError):
            return False
    with ExitStack() as stack:
        ws = stack.enter_context(unix_serve(protocol, path=str(root/'native.sock')))
        threading.Thread(target=ws.serve_forever, daemon=True).start()
        stack.callback(ws.shutdown)
        ssh_config = stack.enter_context(endpoint(receiver))
        ssh_config.chmod(0o600)
        census([int((ssh_config.parent/'pid').read_text())])
        account = getpass.getuser()
        registry = root/'registry.sqlite'
        owner = HostRegistry(registry).register('nested-fixture','linux',kind='linux',authority='isolated-owner',
                                                destination='fixture',command=shlex.join(prefix),operator=True)['target']
        write(wake/'direct-ssh/routes/fixture.json',dict(account=account,owner=owner,registry=str(registry),ssh_config=str(ssh_config)))
        write(cfg,dict(owner=owner,hostname=socket.gethostname(),account=account,allow_saved_resume=True,
                       harness=dict(codex=str(harness),codex_home=str(home),endpoint=native),
                       managed_tmux=dict(socket=str(dst),session='managed')))
        write(wake/'controller-tabs.json',dict(schema_version=1,workspaces=dict(source=dict(
            kind='tmux',socket_path=str(src),session_id='$0'))))
        start_source()
        stack.callback(tm,src,'kill-server',ok=False)
        tm(dst,'new-session','-d','-s','managed','-n','alpha','-c',cwd,str(harness),'--remote',native,'resume',ids[0])
        stack.callback(tm,dst,'kill-server',ok=False)
        tm(dst,'set-option','-g','automatic-rename','off')
        # Allocate a disposable ID so a rebuilt beta has a different native
        # window ID; reconciliation must use its verified rebuild receipt.
        tm(dst,'new-window','-d','-t','managed:','-n','discard','/bin/sh')
        tm(dst,'kill-window','-t','managed:discard')
        tm(dst,'new-window','-d','-t','managed:','-n','beta','-c',cwd,str(harness),'--remote',native,'resume',ids[1])
        toolbox = 'toolbox-#{pid}'
        literal_cwd = cwd/'#{session_name}'
        literal_cwd.mkdir()
        tm(dst,'new-window','-d','-t','managed:','-n',toolbox.replace('#','##'),'-c',str(literal_cwd).replace('#','##'),'/bin/sh')
        tm(dst,'split-window','-d','-h','-t','managed:'+toolbox,'-c',cwd,'/bin/sh')
        # This ordinary grouped Byobu-style client gives two initially observed
        # views independent focus. It is removed before recovery.
        tm(dst,'new-session','-d','-t','managed','-s','initial-second')
        tm(dst,'select-window','-t','initial-second:beta')
        def manual(name, index, remote):
            tm(src,'new-window','-d','-t','source:'+str(index),'-n',name,'-c',cwd,
               shlex.join(['ssh','-tt','-F',str(ssh_config),'fixture','manual',remote]))
        manual('first',1,'managed')
        manual('second',2,'initial-second')
        eventually(lambda: len(tmux_clients())==2)
        original_pids = set(tm(dst,'list-panes','-s','-t','managed','-F','#{pane_pid}').splitlines())
        census(original_pids)
        census([tm(dst,'display-message','-p','#{pid}'),tm(src,'display-message','-p','#{pid}')])
        def capture():
            api('tabs','monitor-refresh')
            state = api('restore','--state','latest')
            tabs = {t['title']: t for group in state['sessions'] for t in group['tabs']}
            bindings = [(tabs.get(name,{}).get('panes') or [{}])[0].get('direct_ssh',{}) for name in ('first','second')]
            return (state,bindings) if all(b.get('nested') for b in bindings) else None
        initial,bindings = eventually(capture,seconds=40)
        state = initial['selected_state']
        assert len(initial['nested_layouts'])==1, initial
        ref,layout = next(iter(initial['nested_layouts'].items()))
        assert all(b['nested']['layout']==ref for b in bindings) and digest(layout)==ref
        assert [b['conversation']['thread_id'] for b in bindings]==ids, bindings
        assert [w['name'] for w in layout['windows']]==['alpha','beta',toolbox]
        assert [len(w['panes']) for w in layout['windows']]==[1,1,2]
        assert len(list((wake/'direct-ssh/layouts').glob('*.json')))==1
        monitor_receipt, = (wake/'direct-ssh/observations').glob('*/state.json')
        metadata = json.loads(monitor_receipt.read_text())
        assert 'nested_layouts' not in metadata['payload'] and metadata['retained_layouts']==[ref]
        assert len(list((root/'direct-ssh-mux/scopes').glob('*/layouts/*.json')))==1
        def geometry():
            return tm(dst,'list-panes','-s','-t','managed','-F',
                      '#{window_index}:#{pane_index} #{pane_left},#{pane_top} #{pane_width}x#{pane_height} #{pane_active}').splitlines()
        initial_geometry = geometry()
        original_focus = tm(dst,'display-message','-p','-t','managed:','#{window_id}')
        original_session = tm(dst,'display-message','-p','-t','managed:','#{session_id}')
        restart_source()
        eventually(lambda: not tmux_clients())
        tm(dst,'kill-session','-t','=initial-second')
        manual('manual-reopen',8,'managed')
        eventually(lambda: len(tmux_clients())==1)
        focus = tm(src,'display-message','-p','-t','source:','#{window_id}')
        tm(src,'send-keys','-t','source:anchor','-l','unsent-anchor-draft')
        reused, = select(state,'1')
        assert reused['status']=='already_attached' and reused['actual']['index']==8,reused
        assert restore()['pinned_state']==state
        # Lose the source a second time while recovery is unfinished.
        restart_source()
        eventually(lambda: not tmux_clients())
        manual('manual-reopen',8,'managed')
        eventually(lambda: len(tmux_clients())==1)
        focus = tm(src,'display-message','-p','-t','source:','#{window_id}')
        tm(src,'send-keys','-t','source:anchor','-l','unsent-anchor-draft')
        assert restore()['pinned_state']==state
        tm(dst,'set-environment','-t','managed','SSH_AUTH_SOCK','fixture-existing-value')
        before = len(windows(src))
        restored, = restore('2')['outcomes']
        assert restored['status']=='resumed' and restored['action']=='reconnect_nested_window',restored
        assert len(windows(src))==before+1 and session_count()==1
        assert restored['actual']['remote_window']==bindings[1]['nested']['window']
        assert len(tmux_clients())==2
        assert tm(dst,'show-environment','-t','managed','SSH_AUTH_SOCK')=='SSH_AUTH_SOCK=fixture-existing-value'
        original_clients = tmux_clients()
        survivor_counts = native_counts()
        assert list(survivor_counts.values())==[1,1],survivor_counts
        assert original_session==tm(dst,'display-message','-p','-t','managed:','#{session_id}')
        assert original_pids==set(tm(dst,'list-panes','-s','-t','managed','-F','#{pane_pid}').splitlines())
        first,second = 'source:8','source:'+str(restored['actual']['index'])
        assert 'READY '+ids[0] in screen(src,first)
        assert 'READY '+ids[1] in screen(src,second),screen(src,second)
        send(src,second,'only-second')
        eventually(lambda: 'REPLY '+ids[1]+' only-second' in screen(src,second))
        assert 'only-second' in screen(dst,'managed:beta') and 'only-second' not in screen(dst,'managed:alpha')
        send(src,first,'only-first')
        eventually(lambda: 'REPLY '+ids[0]+' only-first' in screen(src,first))
        assert 'only-first' not in screen(dst,'managed:beta')
        tm(src,'resize-window','-t',second,'-x','67','-y','18')
        send(src,second,'after-resize')
        eventually(lambda: 'after-resize' in screen(src,second))
        assert tm(dst,'display-message','-p','-t','managed:','#{window_id}')==original_focus
        assert tm(src,'display-message','-p','-t','source:','#{window_id}')==focus
        assert 'unsent-anchor-draft' in screen(src,'source:anchor')
        repeated, = select(state,'2')
        assert repeated['status']=='already_attached' and repeated['actual']==restored['actual'],repeated
        view_records = root/'direct-ssh-mux/clients'
        assert len(list(view_records.glob('*.json')))==1
        control_pid = int(next(view_records.glob('*.json')).stem)
        census([control_pid])
        tm(src,'kill-window','-t',second)
        eventually(lambda: len(tmux_clients())==1 and not list(view_records.glob('*.json')))
        reopened, = select(state,'2')
        assert reopened['status']=='resumed' and session_count()==1,reopened
        assert 'only-second' in screen(src,'source:'+str(reopened['actual']['index']))
        census([int(row.split()[0]) for row in tmux_clients()])
        # Lose both presentations and the remote server. Bulk restore defaults
        # to exact direct SSH even when the same saved layout has three windows.
        restart_source()
        tm(dst,'kill-server')
        eventually(lambda: session_count()==0)
        preview = select(state,'--preview','--all')
        assert len([o for o in preview if o.get('action')=='reconnect'])==2,preview
        assert explicit_terminal_absent(str(dst))
        direct = select(state,'--all')
        assert len([o for o in direct if o['status']=='resumed' and o.get('action')=='reconnect'])==2,direct
        assert session_count()==0
        direct_counts = native_counts()
        assert list(direct_counts.values())==[1,1],direct_counts
        # Deliberately discard only these fixture clients before authorizing
        # recreation, then require the exact saved three-window/four-pane layout.
        restart_source()
        def direct_clients():
            req = shlex.join([*prefix,'inventory'])
            output = command('ssh','-F',ssh_config,'fixture',req)
            return json.loads(output)['clients']
        eventually(lambda: not direct_clients())
        rebuild_preview = select(state,'--preview','--rebuild-nested','--all')
        assert len([o for o in rebuild_preview if o.get('action')=='rebuild_nested'])==2,rebuild_preview
        assert session_count()==0
        rebuilt = select(state,'--rebuild-nested','--all')
        assert len([o for o in rebuilt if o['status']=='resumed'])==2,rebuilt
        assert session_count()==1 and len(tmux_clients())==2
        after = tm(dst,'list-panes','-s','-t','managed','-F','#{window_index} #{window_name} #{pane_index}').splitlines()
        assert after==['0 alpha 0','1 beta 0','2 '+toolbox+' 0','2 '+toolbox+' 1'],after
        assert tm(dst,'display-message','-p','-t','managed:2.0','#{pane_current_path}')==str(literal_cwd)
        assert geometry()==initial_geometry,(initial_geometry,geometry())
        rebuilt_beta = next(o for o in rebuilt if o['title']=='second')['actual']['remote_window']
        assert rebuilt_beta != bindings[1]['nested']['window']
        after_ids = [screen(dst,'managed:'+name) for name in ('alpha','beta')]
        assert all('READY '+identifier in output for identifier,output in zip(ids,after_ids))
        rebuilt_counts = native_counts()
        assert list(rebuilt_counts.values())==[1,1],rebuilt_counts
        assert all(o['status'] in ('already_attached','layout_present') for o in select(state,'--all'))
        census(tm(dst,'list-panes','-s','-t','managed','-F','#{pane_pid}').splitlines())
        census([int(row.split()[0]) for row in tmux_clients()])
        census([tm(dst,'display-message','-p','#{pid}'),tm(src,'display-message','-p','#{pid}')])
        for pid in (tm(dst,'display-message','-p','#{pid}'),tm(src,'display-message','-p','#{pid}'),
                    (ssh_config.parent/'pid').read_text()):
            census_tree(int(pid))
        report=dict(status='PASS',source_commit=sha,installed_cli=str(cli),installed_module_sha256=fingerprints,
                    native='controlled executable and read-only native metadata fixture',transport='real OpenSSH and tmux',
                    saved_state=state,saved_layout=ref,views=[b['nested'] for b in bindings],
                    native_threads=ids,native_client_counts=dict(surviving=survivor_counts,direct=direct_counts,rebuilt=rebuilt_counts),
                    original_physical_pane_processes=len(original_pids),
                    initial_grouped_sessions=2,surviving_physical_sessions=1,client_census=original_clients,
                    manual_index=reused['actual']['index'],additional_source_windows=1,pinned_through_restart=True,
                    independent_input_output=True,resized_rendered_window=True,focus_and_draft_preserved=True,remote_environment_preserved=True,
                    rendered_source_closed_and_reopened=True,direct_fallback=[o['status'] for o in direct],
                    explicit_rebuild_windows=after,restored_pane_geometry=geometry(),rebuilt_beta_id=rebuilt_beta,
                    after_rebuild_physical_sessions=session_count(),
                    native_methods=sorted(set(methods)),provider_requests=0)
    eventually(lambda: all(not live(pid,birth) for pid,birth in births.items()))
    report['owned_process_generations_checked_after_teardown']=len(births)
    report['surviving_owned_processes']=0
    report['zombie_generations_at_readback']=sum(process_identity(pid)==birth for pid,birth in births.items())
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--cli', required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='wake818-') as tmp:
        print(json.dumps(run(args.cli.absolute(),Path(tmp)),indent=2))
