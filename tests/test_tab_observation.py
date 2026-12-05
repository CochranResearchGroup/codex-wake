"""Public inventory regression: one process investigation across native enrichment."""
import os
import tempfile
import time
import unittest
from pathlib import Path

from codex_wake.controller_tabs import ControllerTabs
from codex_wake.process import process_identity


class ObservationTests(unittest.TestCase):
    def test_inventory_preserves_callers_remaining_deadline(self):
        seen = []
        class Transport:
            def snapshot(self, deadline):
                seen.append(deadline)
                return dict(server='fixture', session_id='$1', windows=[])
        with tempfile.TemporaryDirectory() as directory:
            owner = ControllerTabs(directory, workspaces={'fixture':dict(kind='tmux', transport=Transport())},
                                   host='fixture', environment='fixture')
            deadline = time.monotonic()+.1
            result = owner.execute('tabs.list', {}, deadline=deadline)
            self.assertEqual(result['resources'], [])
            self.assertEqual(seen, [deadline])

    def test_inventory_reuses_investigation_and_invalidates_on_source_generation(self):
        from codex_wake.tab_observation import ObservationCache
        calls = []
        birth = process_identity(os.getpid())
        def processes(pid, deadline):
            calls.append(pid)
            return [dict(process=dict(pid=pid, start_ticks=birth['start_time_ticks'], boot_id=birth['boot_id']),
                         executable='/bin/sleep', argv=['sleep'], cwd='/tmp')], True
        class Transport:
            generation = 1
            def snapshot(self, deadline):
                return dict(server='fixture', session_id='$1', socket_identity=[1,self.generation],
                            windows=[dict(window_id='@1',name='fixture',panes=[dict(pane_id='%1',pid=os.getpid())])])
        with tempfile.TemporaryDirectory() as directory:
            transport = Transport()
            cache = ObservationCache(directory, process_probe=processes)
            owner = ControllerTabs(directory, workspaces={'fixture':dict(kind='tmux', transport=transport)},
                                   host='fixture', environment='fixture', observation_cache=cache)
            first = owner.execute('tabs.list', {})
            second = owner.execute('tabs.list', {})
            self.assertEqual(first['resources'][0]['traits'], second['resources'][0]['traits'])
            self.assertEqual(calls, [os.getpid()])
            transport.generation = 2
            owner.execute('tabs.list', {})
            self.assertEqual(calls, [os.getpid(), os.getpid()])

    def test_cache_expiry_and_replaced_birth_never_reuse_old_process(self):
        from codex_wake.tab_observation import ObservationCache
        calls=[]; now=[0.0]; generation=[1]
        def identity(pid):
            return dict(pid=pid, start_time_ticks=generation[0], boot_id='fixture')
        def processes(pid, deadline):
            calls.append(generation[0])
            return [], True
        cache=ObservationCache(Path('/tmp'),process_probe=processes,identity_probe=identity,monotonic=lambda:now[0])
        cache.processes(42,time.monotonic()+1)
        cache.processes(42,time.monotonic()+1)
        generation[0]=2
        cache.processes(42,time.monotonic()+1)
        now[0]=3
        cache.processes(42,time.monotonic()+1)
        self.assertEqual(calls,[1,2,2])

    def test_same_epoch_rename_rechecks_live_tree_and_replaces_presentation(self):
        from unittest.mock import patch
        from codex_wake import tab_traits
        from codex_wake.tab_observation import ObservationCache
        import subprocess

        with tempfile.TemporaryDirectory() as root, subprocess.Popen(['/bin/sleep', '30']) as child:
            try:
                cache = ObservationCache(root)
                cache.set_process_ttl(30)
                pane = dict(pane_id='%1', pid=child.pid)
                window = dict(window_id='@1', name='initial', panes=[pane])
                snapshot = dict(server='123', session_id='$1', socket_identity=[3, 4], windows=[window])
                def observe():
                    return cache.observe('work', snapshot, socket_path='/tmp/fixture.sock', deadline=time.monotonic()+2)
                with patch.object(tab_traits, '_processes', wraps=tab_traits._processes) as full, \
                        patch.object(cache, '_tree_matches', wraps=cache._tree_matches) as live:
                    observe()
                    window['name'] = 'renamed'
                    cache.invalidate('work', preserve_dirty=True)
                    observe()
                    self.assertEqual(full.call_count, 1)
                    self.assertEqual(live.call_count, 1)
                    snapshot['socket_identity'] = [3, 5]
                    cache.invalidate('work', preserve_dirty=True)
                    observe()
                    self.assertEqual(full.call_count, 2)
                    cache.invalidate('work')
                    observe()
                    self.assertEqual(full.call_count, 3)
            finally:
                child.terminate()

    def test_native_metadata_enriches_the_same_investigated_pane_once(self):
        from codex_wake.tab_observation import ObservationCache
        birth=process_identity(os.getpid()); calls=[]; inventories=[]
        def processes(pid,deadline):
            calls.append(pid)
            return [dict(process=dict(pid=pid,start_ticks=birth['start_time_ticks'],boot_id=birth['boot_id']),
                         executable='/fixture/codex',argv=['codex'],cwd='/tmp')],True
        def reader(root,**options):
            inventories.append(options['panes'])
            return dict(holds=[],sessions=[dict(target=dict(provider='codex',account='fixture',conversation_id='thread'),
                runtime_state='active',active_flags=[],cwd='/tmp',attachments=[dict(pane_id='%1',
                client_pid=os.getpid(),client_start_time_ticks=birth['start_time_ticks'])])])
        with tempfile.TemporaryDirectory() as directory:
            cache=ObservationCache(directory,process_probe=processes,session_reader=reader)
            snapshot=dict(server='fixture',session_id='$1',socket_identity=[1,2],windows=[dict(window_id='@1',
                name='fixture',panes=[dict(pane_id='%1',pid=os.getpid(),pane_title='thread',pane_current_path='/tmp')])])
            result,_=cache.observe('fixture',snapshot,deadline=time.monotonic()+1)
            self.assertEqual(result['@1']['traits']['activity']['value'],'running')
            self.assertEqual(calls,[os.getpid()])
            self.assertEqual(len(inventories),1)
            self.assertEqual(inventories[0][0]['client_pid'],os.getpid())

    def test_live_descendant_change_invalidates_cached_process_tree_before_expiry(self):
        import selectors
        import subprocess
        import sys
        from codex_wake.tab_observation import ObservationCache
        code = """import subprocess,sys
child=None
print('ready',flush=True)
try:
 for line in sys.stdin:
  if line.strip()=='spawn':
   child=subprocess.Popen(['/bin/sleep','60'])
   print(child.pid,flush=True)
  else: break
finally:
 if child is not None:
  child.terminate();child.wait(timeout=3)
"""
        process=subprocess.Popen([sys.executable,'-c',code],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        def reply():
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout,selectors.EVENT_READ)
                self.assertTrue(selector.select(3),'fixture readiness deadline')
                return process.stdout.readline().strip()
        try:
            self.assertEqual(reply(),'ready')
            with tempfile.TemporaryDirectory() as root:
                cache=ObservationCache(root,ttl=5)
                before,complete=cache.processes(process.pid,time.monotonic()+1)
                self.assertTrue(complete)
                self.assertEqual({r['process']['pid'] for r in before},{process.pid})
                process.stdin.write('spawn\n');process.stdin.flush()
                child=int(reply())
                after,complete=cache.processes(process.pid,time.monotonic()+1)
                self.assertTrue(complete)
                self.assertIn(child,{r['process']['pid'] for r in after})
        finally:
            process.stdin.write('quit\n');process.stdin.flush()
            process.wait(timeout=3)
            process.stdin.close();process.stdout.close()
