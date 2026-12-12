"""Manual binding correction through the public command and real private tmux."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

A='00000000-0000-4000-8000-000000000001'
B='00000000-0000-4000-8000-000000000002'


@unittest.skipUnless(shutil.which('tmux'),'tmux required for public terminal correction')
class BindingCorrectionTests(unittest.TestCase):
    def test_preview_correction_supersession_and_retry_leave_shell_input_untouched(self):
        with tempfile.TemporaryDirectory(prefix='wake842-') as directory:
            root=Path(directory);home=root/'home';home.mkdir();server=str(root/'tmux.sock')
            def mux(*argv):return subprocess.check_output(['tmux','-S',server,*argv],text=True).strip()
            try:
                mux('new-session','-d','-s','fixture','-n','Old','-x','100','-y','24',"env PS1='fixture$ ' bash --noprofile --norc -i")
                session=mux('display-message','-p','-t','fixture:','#{session_id}')
                pane=mux('display-message','-p','-t','fixture:','#{pane_id}')
                (root/'controller-tabs.json').write_text(json.dumps(dict(schema_version=1,workspaces=dict(fixture=dict(kind='tmux',socket_path=server,session_id=session)))))
                (root/'controller-tabs.json').chmod(0o600)
                with sqlite3.connect(home/'state_7.sqlite') as db:
                    db.execute('CREATE TABLE threads(id TEXT,title TEXT,cwd TEXT,source TEXT,archived INTEGER,updated_at INTEGER)')
                    db.executemany('INSERT INTO threads VALUES(?,?,?,?,?,?)',[(A,'First',directory,'cli',0,1),(B,'Second',directory,'cli',0,2)])
                def cli(verb,identifier=A,extra=(),code=0):
                    p=subprocess.run([sys.executable,'-m','codex_wake.entrypoint','--wake-root',str(root),'sessions','bindings',verb,
                        '--home',str(home),'--workspace','fixture','--pane',pane,'--thread-id',identifier,*extra,'--json'],capture_output=True,text=True)
                    self.assertEqual(p.returncode,code,p.stdout+p.stderr)
                    return json.loads(p.stdout)
                preview=cli('preview')
                from types import SimpleNamespace
                from codex_wake.mcp_server import CommandRunner
                from codex_wake.controller_auth import OAuthAuthority
                from codex_wake.controller_http import ProtectedOperations
                from test_unified_connectors import ConnectorTests
                import socket
                runner=CommandRunner(wake_root=root)
                arguments=dict(home=str(home),workspace='fixture',pane=pane,thread_id=A)
                native,error=runner.call('wake_environment_discovery_bindings_preview',arguments)
                self.assertFalse(error,native);self.assertEqual(native,preview)
                authority=OAuthAuthority(root/'auth.sqlite',issuer='https://wake.test',resource='https://wake.test/controller',now=lambda:100)
                token=ConnectorTests().token(authority,['observe','control'],[dict(home=str(home),workspace='fixture')])
                operation_owner=ProtectedOperations(authority,SimpleNamespace(inventory=SimpleNamespace(root=root),host=socket.gethostname(),environment=os.environ.get('WSL_DISTRO_NAME') or os.name))
                protected=operation_owner.execute(token,'environment.discovery.bindings.preview',arguments)
                self.assertEqual({k:v for k,v in protected.items() if k!='actor'},preview)
                self.assertFalse((root/'tab-binding-corrections').exists())
                with sqlite3.connect(home/'state_7.sqlite') as db:
                    db.execute('UPDATE threads SET updated_at = 999 WHERE id = ?',(B,))
                mux('send-keys','-t',pane,'-l','echo do-not-run')
                before=mux('capture-pane','-p','-t',pane)
                protected_one=operation_owner.execute(token,'environment.discovery.bindings.correct',dict(arguments,expected_snapshot=preview['snapshot'],idempotency_key='first'))
                one={k:v for k,v in protected_one.items() if k!='actor'}
                self.assertEqual(one['status'],'corrected')
                self.assertFalse(one['live_verified'])
                self.assertEqual(mux('capture-pane','-p','-t',pane),before)
                again=cli('correct',extra=('--expected-snapshot',preview['snapshot'],'--idempotency-key','first'))
                self.assertEqual(again['receipt_id'],one['receipt_id'])
                next_preview=cli('preview',B)
                two,error=runner.call('wake_environment_discovery_bindings_correct',dict(arguments,thread_id=B,expected_snapshot=next_preview['snapshot'],idempotency_key='second'))
                self.assertFalse(error,two)
                self.assertEqual(two['correction']['supersedes'],one['receipt_id'])
                stale=cli('correct',extra=('--expected-snapshot',preview['snapshot'],'--idempotency-key','stale'),code=2)
                self.assertEqual(stale['error']['code'],'stale_target')
                saved,error=runner.call('wake_environment_discovery_bindings_list',dict(home=str(home),saved=True))
                self.assertFalse(error,saved)
                self.assertEqual(saved['corrections'][0]['receipt_id'],two['receipt_id'])
                self.assertFalse(saved['corrections'][0]['live_verified'])
                history,error=runner.call('wake_environment_discovery_bindings_history',dict(home=str(home),selector=two['correction']['role']))
                self.assertFalse(error,history)
                self.assertEqual([row['conversation_id'] for row in history['correction_events']],[A,B])
                self.assertEqual(history['history_kind'],'operator_correction')
                denied=ConnectorTests().token(authority,['observe'],[dict(home=str(home),workspace='fixture')])
                from codex_wake.controller_auth import AuthError
                with self.assertRaises(AuthError):
                    operation_owner.execute(denied,'environment.discovery.bindings.correct',dict(arguments,
                        expected_snapshot=next_preview['snapshot'],idempotency_key='unprivileged'))
                self.assertEqual(mux('list-windows','-t','fixture','-F','#{window_name}'),'Old')
            finally:subprocess.run(['tmux','-S',server,'kill-server'],capture_output=True)

    def test_preview_reports_alternate_screen_readiness_without_blocking_or_changing_terminal(self):
        import time
        with tempfile.TemporaryDirectory(prefix='wake-preview-') as directory:
            root=Path(directory);home=root/'home';home.mkdir();server=str(root/'tmux')
            def mux(*args):return subprocess.check_output(['tmux','-f','/dev/null','-S',server,*args],text=True).strip()
            try:
                mux('new-session','-d','-s','fixture','-n','mr1','-x','100','-y','24',
                    'printf "\\033[?1049h"; exec bash --noprofile --norc -i')
                pane=mux('display-message','-p','-t','fixture:','#{pane_id}')
                session=mux('display-message','-p','-t',pane,'#{session_id}')
                until=time.monotonic()+5
                while mux('display-message','-p','-t',pane,'#{alternate_on}')!='1':
                    self.assertLess(time.monotonic(),until)
                    time.sleep(.01)
                (root/'controller-tabs.json').write_text(json.dumps(dict(schema_version=1,workspaces=dict(fixture=dict(kind='tmux',socket_path=server,session_id=session)))))
                (root/'controller-tabs.json').chmod(0o600)
                with sqlite3.connect(home/'state_7.sqlite') as db:
                    db.execute('CREATE TABLE threads(id TEXT,title TEXT,cwd TEXT,source TEXT,archived INTEGER,updated_at INTEGER)')
                    db.execute('INSERT INTO threads VALUES(?,?,?,?,?,?)',(A,'Review native release',directory,'cli',0,1))
                # Draft belongs only to this disposable terminal; preview must
                # never submit it or switch out of its alternate screen.
                mux('send-keys','-t',pane,'-l','DRAFT_MUST_REMAIN')
                before=mux('capture-pane','-p','-t',pane)
                birth=mux('display-message','-p','-t',pane,'#{pane_pid} #{alternate_on}')
                result=subprocess.run([sys.executable,'-m','codex_wake.entrypoint','--wake-root',str(root),
                    'sessions','bindings','preview','--home',str(home),'--workspace','fixture','--pane',pane,
                    '--thread-id',A,'--json'],capture_output=True,text=True,timeout=10)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                preview=json.loads(result.stdout)
                self.assertEqual(preview['status'],'preview')
                self.assertEqual(preview['selected']['id'],A)
                self.assertEqual(preview['readiness']['reason'],'binding_target_busy')
                self.assertFalse(preview['readiness']['can_record'])
                self.assertTrue(preview['readiness']['terminal_state']['alternate_screen'])
                self.assertFalse(preview['terminal_effects'])
                self.assertEqual(mux('capture-pane','-p','-t',pane),before)
                self.assertEqual(mux('display-message','-p','-t',pane,'#{pane_pid} #{alternate_on}'),birth)
                self.assertFalse((root/'tab-binding-corrections').exists())
                write=subprocess.run([sys.executable,'-m','codex_wake.entrypoint','--wake-root',str(root),
                    'sessions','bindings','correct','--home',str(home),'--workspace','fixture','--pane',pane,
                    '--thread-id',A,'--expected-snapshot',preview['snapshot'],'--idempotency-key','must-hold','--json'],
                    capture_output=True,text=True,timeout=10)
                self.assertEqual(write.returncode,2,write.stdout+write.stderr)
                self.assertEqual(json.loads(write.stdout)['error']['code'],'binding_target_busy')
                from codex_wake.session_binding_corrections import Corrections
                self.assertEqual(Corrections(root).list(),[])
                self.assertEqual(mux('capture-pane','-p','-t',pane),before)
            finally:subprocess.run(['tmux','-S',server,'kill-server'],capture_output=True)

    def test_candidate_discovery_uses_selected_pane_directory_before_global_limit(self):
        with tempfile.TemporaryDirectory(prefix='wake-candidates-') as directory:
            root=Path(directory);home=root/'home';home.mkdir();cwd=root/'project';cwd.mkdir()
            server=str(root/'tmux')
            def mux(*args):return subprocess.check_output(['tmux','-f','/dev/null','-S',server,*args],text=True).strip()
            try:
                mux('new-session','-d','-s','fixture','-n','im1','-c',str(cwd),'bash --noprofile --norc -i')
                session=mux('display-message','-p','-t','fixture:','#{session_id}')
                pane=mux('display-message','-p','-t','fixture:','#{pane_id}')
                (root/'controller-tabs.json').write_text(json.dumps(dict(schema_version=1,workspaces=dict(fixture=dict(kind='tmux',socket_path=server,session_id=session)))))
                (root/'controller-tabs.json').chmod(0o600)
                with sqlite3.connect(home/'state_7.sqlite') as db:
                    db.execute('CREATE TABLE threads(id TEXT,title TEXT,cwd TEXT,source TEXT,archived INTEGER,updated_at INTEGER)')
                    db.execute('INSERT INTO threads VALUES(?,?,?,?,?,?)',(A,'My project',str(cwd),'cli',0,1))
                    for n in range(25):
                        db.execute('INSERT INTO threads VALUES(?,?,?,?,?,?)',(f'10000000-0000-4000-8000-{n:012d}','Other project',str(root/'other'),'cli',0,100+n))
                before=mux('list-panes','-a','-F','#{pane_id} #{pane_pid} #{window_name}')
                from codex_wake.session_binding_corrections import Corrections
                preview=Corrections(root).execute('environment.discovery.bindings.preview',dict(home=str(home),workspace='fixture',pane=pane))
                self.assertEqual([r['id'] for r in preview['candidates']],[A])
                self.assertFalse(preview['terminal_effects'])
                self.assertEqual(mux('list-panes','-a','-F','#{pane_id} #{pane_pid} #{window_name}'),before)
                self.assertFalse((root/'tab-binding-corrections').exists())
            finally:subprocess.run(['tmux','-S',server,'kill-server'],capture_output=True)
