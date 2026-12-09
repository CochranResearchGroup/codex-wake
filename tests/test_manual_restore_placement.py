from pathlib import Path
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
import unittest

from codex_wake.restore_batch import reconcile_selection


@unittest.skipUnless(shutil.which('tmux'), 'tmux required')
class SavedPlacementTests(unittest.TestCase):
    def test_lone_survivor_of_same_titled_windows_qualifies_only_its_saved_index(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            server = str(root / 'server')
            def tmux(*args):
                return subprocess.check_output(['tmux', '-f', '/dev/null', '-S', server, *args], text=True).strip()
            tmux('new-session', '-d', '-s', 'fixture', '-n', 'anchor', '-c', tmp)
            try:
                tmux('new-window', '-d', '-t', 'fixture:1', '-n', 'Common', '-c', tmp)
                tabs = [dict(index=index, host=socket.gethostname(), session='fixture', workspace='test',
                             server=server, presentation='tmux', title='Common', panes=[dict(cwd=tmp)])
                        for index in (0, 1)]
                outcomes = reconcile_selection(root, tabs, [dict(workspace='test', tabs=tabs)], preview=True)
                self.assertEqual(['held', 'layout_present'], [row['status'] for row in outcomes])
                self.assertEqual(1, outcomes[1]['actual']['index'])
            finally:
                tmux('kill-server')


    def test_idle_shell_draft_is_preserved_without_exact_invocation_proof(self):
        from types import SimpleNamespace
        from codex_wake.session_lifecycle import tmux_command
        from codex_wake.wake_restore_placement import _idle_shell, _panes, launch_placed
        from codex_wake.errors import InventoryError
        import time
        with TemporaryDirectory() as tmp:
            runtime=SimpleNamespace(tmux_socket=str(Path(tmp)/'socket'),timeout=3)
            tmux_command(runtime,'new-session','-d','-s','fixture','-n','saved','-c',tmp,'/bin/bash --noprofile --norc')
            try:
                deadline=time.monotonic()+2
                while not _idle_shell(_panes(tmux_command,runtime,'=fixture')[0]):
                    self.assertLess(time.monotonic(),deadline)
                tmux_command(runtime,'send-keys','-t','=fixture:','-l','SAVED_DRAFT_MUST_REMAIN')
                before=tmux_command(runtime,'list-panes','-s','-t','=fixture','-F','#{window_id}:#{pane_id}:#{pane_pid}')
                def launch(title,target):self.fail('An idle shell is not proof of an empty prompt.')
                with self.assertRaises(InventoryError) as held:
                    launch_placed(tmux_command,runtime,dict(session='fixture',title='saved',index=0),tmp,launch,manual=True)
                self.assertEqual('restore_invoker_unqualified',held.exception.code)
                self.assertEqual(before,tmux_command(runtime,'list-panes','-s','-t','=fixture','-F','#{window_id}:#{pane_id}:#{pane_pid}'))
                self.assertIn('SAVED_DRAFT_MUST_REMAIN',tmux_command(runtime,'capture-pane','-p','-t','=fixture:'))
            finally:tmux_command(runtime,'kill-server')


    def test_invoking_restore_can_finish_journal_after_replacing_its_shell(self):
        import json
        import os
        import shlex
        import sys
        import time
        from types import SimpleNamespace
        from codex_wake.session_lifecycle import tmux_command
        with TemporaryDirectory() as tmp:
            runtime = SimpleNamespace(tmux_socket=str(Path(tmp) / 'socket'), timeout=3)
            output = Path(tmp) / 'result.json'
            script = Path(tmp) / 'invoke.py'
            script.write_text("""import json,os,time,signal
from pathlib import Path
from types import SimpleNamespace
from codex_wake.session_lifecycle import tmux_command
from codex_wake.wake_restore_placement import _panes, launch_placed
from codex_wake.process import process_identity
runtime=SimpleNamespace(tmux_socket=os.environ['TMUX'].rsplit(',',2)[0],timeout=3)
rows=_panes(tmux_command,runtime,'=fixture')
row=next(r for r in rows if r['pane_id']==os.environ['TMUX_PANE'])
birth=process_identity(int(row['pane_pid']));own=process_identity(os.getpid())
target=dict(server=runtime.tmux_socket,session='fixture',session_id=row['session_id'],window_id=row['window_id'],
 pane_id=row['pane_id'],index=int(row['window_index']),title=row['window_name'],pane_pid=int(row['pane_pid']),
 pane_start_ticks=str(birth['start_time_ticks']),boot_id=birth['boot_id'],invoker_pid=os.getpid(),invoker_start_ticks=str(own['start_time_ticks']))
def launch(title,destination):
 return tmux_command(runtime,'new-window','-dP','-F','#{window_id}\\t#{pane_id}','-t',destination,'-n',title,'-c',str(Path(__file__).parent),'sleep 60')
def journal(value):
 Path(__file__).with_name('journal.json').write_text(json.dumps(value))
value=launch_placed(tmux_command,runtime,dict(session='fixture',index=5,title='saved',restore_target=target),str(Path(__file__).parent),launch,manual=True,on_placement=journal)
# The PTY hangup may reach the foreground process after cleanup returns.
os.kill(os.getpid(), signal.SIGHUP)
Path(__file__).with_name('result.json').write_text(json.dumps(value))
""")
            tmux_command(runtime, 'new-session', '-d', '-s', 'fixture', '-n', 'saved', '-c', tmp,
                         '/bin/bash --noprofile --norc')
            try:
                window = tmux_command(runtime, 'display-message', '-p', '-t', '=fixture:', '#{window_id}')
                import codex_wake
                command = shlex.join(['env', 'PYTHONPATH=' + str(Path(codex_wake.__file__).parent.parent), sys.executable, str(script)])
                tmux_command(runtime, 'send-keys', '-t', '=fixture:', '-l', command)
                tmux_command(runtime, 'send-keys', '-t', '=fixture:', 'Enter')
                deadline = time.monotonic() + 5
                while not output.exists():
                    self.assertLess(time.monotonic(), deadline, tmux_command(runtime, 'capture-pane', '-p', '-t', '=fixture:'))
                    time.sleep(.02)
                result = json.loads(output.read_text())
                self.assertEqual(window, result['window_id'])
                journal = json.loads((Path(tmp) / 'journal.json').read_text())
                self.assertIn('pending_cleanup', journal)
                journal.pop('pending_cleanup')
                journal.pop('phase')
                self.assertEqual(result, journal)
                self.assertEqual(window + ':saved', tmux_command(runtime, 'list-windows', '-t', '=fixture', '-F', '#{window_id}:#{window_name}'))
            finally:
                tmux_command(runtime, 'kill-server')


    def test_busy_manual_destination_holds_without_launch_or_replacement(self):
        from types import SimpleNamespace
        from codex_wake.session_lifecycle import tmux_command
        from codex_wake.wake_restore_placement import launch_placed
        from codex_wake.errors import InventoryError
        with TemporaryDirectory() as tmp:
            runtime = SimpleNamespace(tmux_socket=str(Path(tmp) / 'socket'), timeout=3)
            tmux_command(runtime, 'new-session', '-d', '-s', 'fixture', '-n', 'saved', 'sleep 60')
            try:
                before = tmux_command(runtime, 'list-panes', '-s', '-t', '=fixture', '-F', '#{window_id}:#{pane_id}:#{pane_pid}')
                def launch(title, target):
                    self.fail('Busy existing destination must not create a replacement.')
                with self.assertRaises(InventoryError) as held:
                    launch_placed(tmux_command, runtime, dict(session='fixture', title='saved', index=0),
                                  tmp, launch, manual=True)
                self.assertEqual('restore_target_busy', held.exception.code)
                self.assertEqual(before, tmux_command(runtime, 'list-panes', '-s', '-t', '=fixture', '-F', '#{window_id}:#{pane_id}:#{pane_pid}'))
            finally:
                tmux_command(runtime, 'kill-server')


    def test_current_tab_selection_pairs_duplicate_saved_conversations_in_current_order(self):
        import json
        import sys
        import threading
        from websockets.sync.server import unix_serve
        from codex_wake.process import process_identity
        from codex_wake.restore_batch import select_current
        with TemporaryDirectory() as tmp:
            root=Path(tmp); server=str(root/'tmux'); home=root/'account';home.mkdir()
            def tmux(*args):
                return subprocess.check_output(['tmux','-S',server,*args],text=True).strip()
            tmux('new-session','-d','-s','fixture','-n','anchor','-c',tmp)
            endpoint='unix://'+str(root/'native')
            threads=['11111111-1111-1111-1111-111111111111','22222222-2222-2222-2222-222222222222']
            def handler(connection):
                try:
                    for raw in connection:
                        value=json.loads(raw);method=value.get('method')
                        if method=='initialized':continue
                        if method=='initialize':result=dict(codexHome=str(home),userAgent='fixture')
                        elif method=='thread/loaded/list':result=dict(data=threads,nextCursor=None)
                        elif method=='thread/list':result=dict(data=[],nextCursor=None)
                        elif method=='thread/read':
                            result=dict(thread=dict(id=value['params']['threadId'],cwd=tmp,name='Common',modelProvider='fixture',status=dict(type='idle')))
                        else:raise AssertionError(method)
                        connection.send(json.dumps(dict(id=value['id'],result=result)))
                except Exception:pass
            with unix_serve(handler,path=endpoint[7:]) as native:
                thread=threading.Thread(target=native.serve_forever,daemon=True);thread.start()
                try:
                    current=[]
                    for index in (5,8):
                        window,pane,pid=tmux('new-window','-dP','-F','#{window_id}\t#{pane_id}\t#{pane_pid}',
                            '-t','fixture:'+str(index),'-n','Common','-c',tmp).split('\t')
                        birth=process_identity(int(pid))
                        current.append(dict(server=server,session='fixture',session_id=tmux('display-message','-p','-t',pane,'#{session_id}'),
                            window_id=window,pane_id=pane,index=index,title='Common',pane_pid=int(pid),
                            pane_start_ticks=str(birth['start_time_ticks']),boot_id=birth['boot_id']))
                    tabs=[]
                    for index,identifier in zip((6,9),threads):
                        binding=dict(account='account',home=str(home),home_generation='fixture',endpoint=endpoint,
                            executable=sys.executable,build_sha256='a'*64,model_provider='fixture',conversation_id=identifier,
                            root=tmp,runtime='codex',source='native_metadata')
                        tabs.append(dict(index=index,title='Common',host=socket.gethostname(),session='fixture',workspace='fixture',
                            server=server,presentation='tmux',panes=[dict(cwd=tmp,harness='codex',account='account',binding=binding)]))
                    sessions=[dict(workspace='fixture',tabs=tabs)]
                    self.assertEqual(threads[0],select_current(root,sessions,current[0])['panes'][0]['binding']['conversation_id'])
                    self.assertEqual(threads[1],select_current(root,sessions,current[1])['panes'][0]['binding']['conversation_id'])
                    self.assertEqual(3,len(tmux('list-windows','-t','=fixture','-F','#{window_id}').splitlines()))
                finally:
                    native.shutdown();thread.join(2);tmux('kill-server')


    def test_interrupted_cleanup_never_discards_idle_shell_with_new_draft(self):
        import time
        from types import SimpleNamespace
        from codex_wake.process import process_identity
        from codex_wake.session_lifecycle import tmux_command
        from codex_wake.wake_restore_placement import _idle_shell, _panes, cleanup_manual_placeholder
        from codex_wake.errors import InventoryError
        with TemporaryDirectory() as tmp:
            runtime=SimpleNamespace(tmux_socket=str(Path(tmp)/'socket'),timeout=3)
            tmux_command(runtime,'new-session','-d','-s','fixture','-n','restored','sleep 60')
            try:
                window,pane,pid=tmux_command(runtime,'new-window','-dP','-F','#{window_id}\t#{pane_id}\t#{pane_pid}',
                    '-t','fixture:1','-n','old-shell','/bin/bash --noprofile --norc').split('\t')
                deadline=time.monotonic()+2
                while not _idle_shell(next(r for r in _panes(tmux_command,runtime,'=fixture') if r['pane_id']==pane)):
                    self.assertLess(time.monotonic(),deadline)
                tmux_command(runtime,'send-keys','-t',pane,'-l','NEW_DRAFT_AFTER_INTERRUPTION')
                birth=process_identity(int(pid));session=tmux_command(runtime,'display-message','-p','-t',pane,'#{session_id}')
                placement=dict(session_id=session,pending_cleanup=dict(window_id=window,pane_id=pane,pane_pid=int(pid),
                    start_ticks=str(birth['start_time_ticks']),boot_id=birth['boot_id']))
                with self.assertRaises(InventoryError) as held:
                    cleanup_manual_placeholder(tmux_command,runtime,placement)
                self.assertEqual('restore_placeholder_changed',held.exception.code)
                self.assertIn('NEW_DRAFT_AFTER_INTERRUPTION',tmux_command(runtime,'capture-pane','-p','-t',pane))
                self.assertEqual(2,len(tmux_command(runtime,'list-windows','-t','=fixture','-F','#{window_id}').splitlines()))
            finally:tmux_command(runtime,'kill-server')
