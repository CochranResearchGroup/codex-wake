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


    def test_manual_reuses_original_window_without_leaving_shell_or_suffix(self):
        from types import SimpleNamespace
        import time
        from codex_wake.session_lifecycle import tmux_command
        from codex_wake.wake_restore_placement import _idle_shell, _panes, launch_placed
        with TemporaryDirectory() as tmp:
            runtime = SimpleNamespace(tmux_socket=str(Path(tmp) / 'socket'), timeout=3)
            tmux_command(runtime, 'new-session', '-d', '-s', 'fixture', '-n', 'anchor', '-c', tmp)
            try:
                window, pane = tmux_command(runtime, 'new-window', '-dP', '-F', '#{window_id}\t#{pane_id}',
                    '-t', 'fixture:5', '-n', 'saved', '-c', tmp, '/bin/bash --noprofile --norc').split('\t')
                deadline = time.monotonic() + 2
                while True:
                    row = next(r for r in _panes(tmux_command, runtime, '=fixture') if r['pane_id'] == pane)
                    if _idle_shell(row): break
                    self.assertLess(time.monotonic(), deadline)
                def launch(title, target):
                    return tmux_command(runtime, 'new-window', '-dP', '-F', '#{window_id}\t#{pane_id}',
                        '-t', target, '-n', title, '-c', tmp, 'sleep 60')
                result = launch_placed(tmux_command, runtime, dict(session='fixture', title='saved', index=6),
                    tmp, launch, require_title=True, manual=True)
                windows = tmux_command(runtime, 'list-windows', '-t', '=fixture', '-F', '#{window_id}:#{window_index}:#{window_name}').splitlines()
                self.assertEqual(2, len(windows))
                self.assertIn(window + ':5:saved', windows)
                self.assertEqual(window, result['window_id'])
                self.assertEqual('saved', result['title'])
                self.assertIsNone(result['placeholder'])
                self.assertNotIn(pane, {r['pane_id'] for r in _panes(tmux_command, runtime, '=fixture')})
            finally:
                tmux_command(runtime, 'kill-server')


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
            script.write_text("""import json,os,time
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
