"""Retained public observer behavior over disposable native metadata sources."""
import json
import math
import threading
from websockets.sync.server import unix_serve
from pathlib import Path
import shutil
import shlex
import sys
import subprocess
import tempfile
import time
import unittest

from codex_wake.tab_monitor import TabMonitor
from codex_wake.tab_observer import TabObserver


@unittest.skipUnless(shutil.which('tmux'), 'tmux unavailable')
class ObserverTests(unittest.TestCase):
    def test_persistent_inventory_source_loss_and_owned_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            command = ['tmux', '-S', str(root/'tmux.sock')]
            subprocess.run([*command, 'new-session', '-d', '-s', 'fixture', 'sleep 60'], check=True)
            config = dict(schema_version=1, workspaces=dict(fixture=dict(kind='tmux',
                socket_path=str(root/'tmux.sock'), session_id='$0')))
            path = root/'controller-tabs.json'
            path.write_text(json.dumps(config)); path.chmod(0o600)
            monotonic_offset = [0.]
            observer = TabObserver(root, settings=dict(health=False, errors=False),
                monotonic=lambda: time.monotonic()+monotonic_offset[0])
            try:
                until = time.monotonic()+3
                while True:
                    result = observer.tick()
                    if result['resources']:
                        break
                    self.assertLess(time.monotonic(), until)
                row = result['resources'][0]
                self.assertEqual(row['target']['workspace'], 'fixture')
                metadata=observer.tick(materialize=False)
                self.assertNotIn('resources',metadata)
                self.assertEqual(metadata['resource_count'],1)
                decoded=observer.materialize_resources(metadata['observed_at'])
                decoded[0]['window']['panes'][0]['pane_id']='caller-mutated'
                self.assertEqual(observer.materialize_resources(metadata['observed_at'])[0]['window'],row['window'])
                self.assertIs(type(observer.materialize_resources(0)[0]['monitor_observed_at']),int)
                self.assertIs(type(observer.materialize_resources(0.0)[0]['monitor_observed_at']),float)
                negative=observer.materialize_resources(-0.0)[0]['monitor_observed_at']
                self.assertEqual(math.copysign(1,negative),-1)
                owner_pid = observer.status()['sources'][0]['owned_pid']
                self.assertIsNotNone(owner_pid)
                second = observer.tick()
                self.assertEqual(second['resources'][0]['window'], row['window'])
                self.assertEqual(observer.status()['sources'][0]['owned_pid'], owner_pid)
                self.assertEqual(observer.status()['costs']['fallback_probes'], 0)
                monotonic_offset[0] = 31.
                skipped = observer.tick(deadline=time.monotonic()+30.)
                self.assertEqual(skipped['unavailable'][0]['reason'], 'observer_cycle_deadline')
                self.assertTrue(skipped['resources'][0]['monitor_unavailable'])
                self.assertFalse(skipped['resources'][0]['traits']['panes'][0]['traits']['activity']['source_available'])
                recovered = observer.tick(deadline=time.monotonic()+40.)
                # A skipped cycle stays due until a later reconciliation can run.
                self.assertFalse(recovered['resources'][0]['monitor_unavailable'])
                subprocess.run([*command, 'kill-server'], check=True)
                until = time.monotonic()+2
                while not observer.tick()['unavailable']:
                    self.assertLess(time.monotonic(), until)
                self.assertNotEqual(observer.status()['sources'][0]['state'], 'connected')
            finally:
                observer.close()
                subprocess.run([*command, 'kill-server'], capture_output=True)
            self.assertTrue(observer.status()['closed'])
            self.assertFalse(Path('/proc', str(owner_pid)).exists())

    def test_native_delta_projects_without_inventory_and_source_loss_removes_authority(self):
        from codex_wake.controller_tabs import controller_tabs_from_root
        from codex_wake.tab_observation import ObservationCache
        from codex_wake.process import process_identity
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); home=root/'home'; home.mkdir()
            tmux=['tmux','-S',str(root/'tmux.sock')]
            body=("from pathlib import Path; import time\n"
                  f"trigger=Path({str(root/'show-error')!r})\n"
                  "while not trigger.exists(): time.sleep(.01)\n"
                  "print('\\033[31mError: private_dirty_fixture\\033[0m',flush=True)\n"
                  f"Path({str(root/'error-written')!r}).touch()\n"
                  "time.sleep(60)\n")
            program=shlex.join([sys.executable,'-u','-c',body])
            subprocess.run([*tmux,'new-session','-d','-s','fixture','-c',str(root),program],check=True)
            subprocess.run([*tmux,'select-pane','-t','%0','-T','native-fixture'],check=True)
            subprocess.run([*tmux,'new-window','-d','-t','fixture','-c',str(root),'exec sleep 60'],check=True)
            subprocess.run([*tmux,'select-pane','-t','%1','-T','other-fixture'],check=True)
            subprocess.run([*tmux,'set-option','-g','-w','automatic-rename','off'],check=True)
            path=root/'controller-tabs.json'
            path.write_text(json.dumps(dict(schema_version=1,workspaces=dict(fixture=dict(
                kind='tmux',socket_path=str(root/'tmux.sock'),session_id='$0')))));path.chmod(0o600)
            connections=[]
            delay_baseline = threading.Event()
            def handler(connection):
                connections.append(connection)
                try:
                    for raw in connection:
                        value=json.loads(raw);method=value.get('method')
                        if method=='initialized':continue
                        if method=='initialize':result=dict(codexHome=str(home),userAgent='fixture')
                        elif method=='thread/loaded/list':result=dict(data=['t1','t2'],nextCursor=None)
                        elif method=='thread/read':
                            if not delay_baseline.is_set():
                                delay_baseline.set()
                                # One real external metadata reply exceeds the
                                # former hidden .5s cap, within the caller budget.
                                time.sleep(.6)
                            tid=value['params']['threadId']
                            result=dict(thread=dict(id=tid,name='native-fixture' if tid=='t1' else 'other-fixture',cwd=str(root),status=dict(type='idle')))
                        else:raise AssertionError(method)
                        connection.send(json.dumps(dict(id=value['id'],result=result)))
                except Exception:pass
            def process_probe(pid,deadline):
                birth=process_identity(pid)
                return ([dict(process=dict(pid=pid,start_ticks=birth['start_time_ticks'],boot_id=birth['boot_id']),
                    executable='/synthetic/codex',argv=[],cwd=str(root))],True)
            native_path=str(root/'native.sock')
            with unix_serve(handler,path=native_path) as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                owner=controller_tabs_from_root(root)
                mono=[0.];wall_offset=[0.]
                owner.observation_cache=ObservationCache(root,process_probe=process_probe,monotonic=lambda:mono[0])
                observer=TabObserver(root,owner=owner,settings=dict(health=False,errors=True),
                    monotonic=lambda:mono[0],clock=lambda:time.time()+wall_offset[0],native_endpoints=['unix://'+native_path])
                try:
                    result=observer.tick()
                    pane=result['resources'][0]['traits']['panes'][0]
                    self.assertEqual(pane['binding']['conversation_id'],'t1')
                    self.assertTrue(pane['traits']['activity']['source_available'])
                    original_projection=result['projection_revision']
                    original_resource=result['resources'][0]['projection_revision']
                    quiet=observer.tick()
                    self.assertEqual(quiet['projection_revision'],original_projection)
                    self.assertEqual(quiet['resources'][0]['projection_revision'],original_resource)
                    mono[0]=6.
                    passes=observer.status()['costs']['inventory_passes']
                    self.assertEqual(observer.status()['scheduler']['fallback_interval_seconds'],30.)
                    self.assertEqual(observer.tick()['observer']['costs']['inventory_passes'],passes)
                    mono[0]=31.
                    refreshed=observer.tick()
                    self.assertEqual(refreshed['projection_revision'],original_projection)
                    self.assertNotEqual(refreshed['evidence_revision'],result['evidence_revision'])
                    passes=observer.status()['costs']['inventory_passes']
                    serializations=observer.status()['costs']['resource_serializations']
                    reused=observer.status()['costs']['resource_serialization_reuses']
                    other=refreshed['resources'][1]['evidence_revision']
                    connections[-1].send(json.dumps(dict(method='thread/status/changed',params=dict(threadId='t1',status=dict(type='active',activeFlags=[])))))
                    until=time.monotonic()+2
                    while True:
                        result=observer.tick();activity=result['resources'][0]['traits']['traits']['activity']
                        if activity['value']=='running':break
                        self.assertLess(time.monotonic(),until)
                    self.assertEqual(observer.status()['costs']['inventory_passes'],passes)
                    self.assertEqual(observer.status()['costs']['resource_serializations']-serializations,1)
                    self.assertGreater(observer.status()['costs']['resource_serialization_reuses'],reused)
                    self.assertEqual(result['resources'][1]['evidence_revision'],other)
                    self.assertTrue(activity['source_available'])
                    self.assertEqual(observer.status()['scheduler']['fallback_interval_seconds'],5.)
                    self.assertNotEqual(result['projection_revision'],original_projection)
                    running_projection=result['projection_revision']
                    self.assertEqual(observer.tick()['projection_revision'],running_projection)
                    wall_offset[0]=30.
                    self.assertEqual(observer.tick()['projection_revision'],running_projection)
                    wall_offset[0]=0.
                    connections[-1].send(json.dumps(dict(method='thread/status/changed',params=dict(threadId='t1',status=dict(type='idle')))))
                    until=time.monotonic()+2
                    while observer.tick()['resources'][0]['traits']['traits']['activity']['value']!='idle':
                        self.assertLess(time.monotonic(),until)
                    (root/'show-error').touch()
                    until=time.monotonic()+2
                    while not (root/'error-written').exists():
                        self.assertLess(time.monotonic(),until);time.sleep(.01)
                    mono[0]=37.
                    dirty=observer.tick()
                    error=dirty['resources'][0]['traits']['panes'][0]['traits']['error']
                    self.assertEqual(dirty['resources'][0]['traits']['traits']['activity']['value'],'idle')
                    self.assertEqual(error['value'],'present')
                    self.assertEqual(error['message'],'Terminal error (content redacted)')
                    self.assertNotIn('private_dirty_fixture',json.dumps(dirty))
                    self.assertEqual(observer.status()['checks']['checks']['health'],0)
                    self.assertEqual(observer.status()['scheduler']['fallback_interval_seconds'],5.)
                    running_projection=dirty['projection_revision']
                    connections[-1].close()
                    # Close-handshake completion doesn't synchronize the reader's
                    # nonblocking receive queue. Observe loss through public ticks,
                    # using the same two-second event bound as status updates.
                    until=time.monotonic()+2
                    while True:
                        result=observer.tick()
                        if not result['resources'][0]['traits']['traits']['activity']['source_available']:
                            break
                        self.assertLess(time.monotonic(),until)
                    self.assertNotEqual(result['projection_revision'],running_projection)
                    self.assertEqual(observer.status()['scheduler']['fallback_interval_seconds'],5.)
                finally:
                    observer.close();server.shutdown();thread.join(2)
                    subprocess.run([*tmux,'kill-server'],capture_output=True)

    def test_default_owned_error_classification_is_redacted_through_cached_transport(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            tmux=['tmux','-S',str(root/'tmux.sock')]
            subprocess.run([*tmux,'new-session','-d','-s','fixture',
                "printf '\\033[31m• Reconnect failed — check the endpoint, then relaunch (7h 56m 39s) synthetic_private_text\\033[0m\\n'; exec sleep 60"],check=True)
            path=root/'controller-tabs.json'
            path.write_text(json.dumps(dict(schema_version=1,workspaces=dict(fixture=dict(
                kind='tmux',socket_path=str(root/'tmux.sock'),session_id='$0')))));path.chmod(0o600)
            wall_offset=[-30.]
            observer=TabObserver(root,clock=lambda:time.time()+wall_offset[0])
            try:
                # No native client/history exists: discovering unrelated homes
                # must not consume the owned terminal-error capture deadline.
                from unittest.mock import patch
                with patch('codex_wake.tab_traits.session_rows', side_effect=AssertionError('shell-only native discovery')):
                    result=observer.tick()
                error=result['resources'][0]['traits']['panes'][0]['traits']['error']
                self.assertEqual(error['value'],'present')
                self.assertEqual(error['message'],'Terminal error (content redacted)')
                self.assertNotIn('synthetic_private_text',json.dumps(result))
                self.assertIsNotNone(result['resources'][0]['projection_valid_until'])
                original_projection=result['projection_revision']
                original_evidence=result['evidence_revision']
                wall_offset[0]=0.
                qualified=observer.tick()
                self.assertNotEqual(qualified['projection_revision'],original_projection)
                self.assertEqual(qualified['evidence_revision'],original_evidence)
                original_projection=qualified['projection_revision']
                wall_offset[0]=30.
                expired=observer.tick()
                self.assertNotEqual(expired['projection_revision'],original_projection)
                self.assertEqual(expired['evidence_revision'],original_evidence)
            finally:
                observer.close()
                subprocess.run([*tmux,'kill-server'],capture_output=True)

    def test_hundred_tab_idle_snapshots_are_independent_and_source_stays_available(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);tmux=['tmux','-S',str(root/'tmux.sock')]
            subprocess.run([*tmux,'new-session','-d','-s','fixture','sleep 60'],check=True)
            for _ in range(99):
                subprocess.run([*tmux,'new-window','-d','-t','fixture','sleep 60'],check=True)
            path=root/'controller-tabs.json'
            path.write_text(json.dumps(dict(schema_version=1,workspaces=dict(fixture=dict(
                kind='tmux',socket_path=str(root/'tmux.sock'),session_id='$0')))));path.chmod(0o600)
            observer=TabObserver(root)
            try:
                initial=observer.tick(deadline=time.monotonic()+10)
                self.assertEqual(len(initial['resources']),100)
                expected=json.loads(json.dumps(initial['resources']))
                initial['resources'][0]['window']['panes'][0]['pane_id']='caller-mutated'
                initial['resources'][0]['traits']['traits']['error']['value']='caller-mutated'
                # Subscription command responses arrive between service ticks.
                # They must not expire before the normal one-second next poll.
                time.sleep(1.05)
                snapshots=[observer.tick() for _ in range(4)]
                self.assertTrue(all(len(value['resources'])==100 for value in snapshots))
                self.assertTrue(all(not value['unavailable'] for value in snapshots))
                self.assertEqual(snapshots[-1]['resources'][0]['window'],expected[0]['window'])
                snapshots[0]['resources'][0]['window']['panes'][0]['pane_id']='second-caller-mutated'
                self.assertEqual(snapshots[-1]['resources'][0]['window'],expected[0]['window'])
                self.assertEqual(snapshots[-1]['observer']['sources'][0]['state'],'available')
                self.assertEqual(snapshots[-1]['observer']['costs']['fallback_probes'],0)
            finally:
                observer.close()
                subprocess.run([*tmux,'kill-server'],capture_output=True)

    def test_monitor_tier_controls_are_independent_and_validated(self):
        from codex_wake.managed_inventory import InventoryError
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root/'controller-tabs.json'
            path.write_text(json.dumps(dict(schema_version=1, workspaces={}))); path.chmod(0o600)
            monitor = TabMonitor(directory)
            with self.assertRaises(InventoryError):
                monitor.execute('tabs.monitor.start', dict(health_interval=10))
            try:
                result = monitor.execute('tabs.monitor.start', dict(activity=False, health=True,
                    errors=False, health_interval=90, error_interval=10, interval=.2))
                settings = result['monitor']['settings']
                self.assertFalse(settings['activity'])
                self.assertTrue(settings['health'])
                self.assertFalse(settings['errors'])
            finally:
                monitor.execute('tabs.monitor.stop', {})
