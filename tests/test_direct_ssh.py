import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from codex_wake import direct_ssh
from codex_wake import direct_ssh_receiver as destination
from codex_wake.direct_ssh_observation import MonitorObservations, scope_key
from codex_wake.restore_batch import reconcile_tab
from codex_wake.shortcut_store import write
from codex_wake.ssh_views import ViewError


class DirectSSHTests(unittest.TestCase):
    scope = dict(owner={'host':'target', 'environment':'linux'}, account='alice')
    exact = dict(namespace='codex:example', thread_id='id-1', cwd='/work')
    source = dict(connection=['127.0.0.1','50001','127.0.0.1','22'],
                  process=dict(pid=42, start_ticks=100, boot_id='boot-a'))

    def _row(self, **changes):
        return dict(dict(connection=self.source['connection'], tty='/dev/pts/3',
                         process=dict(pid=10, birth='one'), conversation=self.exact,
                         signature='1'*64), **changes)

    def _observation(self, rows, previous=None):
        config = dict(owner=self.scope['owner'], account='alice')
        with patch.object(direct_ssh, 'query', return_value=dict(scope=self.scope, clients=rows)), \
             patch.object(direct_ssh, 'boot_id_value', return_value='boot-a'), \
             patch('codex_wake.measurements.utc_bounds', return_value=(1000,1000.1)):
            return direct_ssh.Observations.probe(config, previous or {})

    def test_two_connections_same_scope_exact_tuple_and_tty(self):
        other = dict(self.exact, thread_id='id-2')
        peer = self._row(connection=['127.0.0.1','50002','127.0.0.1','22'], tty='/dev/pts/4',
                         process=dict(pid=11,birth='two'), conversation=other)
        scope = self._observation([self._row(), peer])
        self.assertEqual(direct_ssh.match(scope, self.source, None)['conversation'], self.exact)
        second = direct_ssh.match(scope, dict(self.source, connection=peer['connection']), None)
        self.assertEqual((second['conversation'], second['tty']), (other, '/dev/pts/4'))
        for bad in (dict(self.source, connection=['127.0.0.1','999','127.0.0.1','22']),
                    dict(self.source, process=dict(self.source['process'], boot_id='other')),
                    dict(self.source, process=dict(self.source['process'], start_ticks=scope['source_ticks']+1))):
            with self.assertRaises(ViewError):
                direct_ssh.match(scope, bad, None)
        with self.assertRaises(ViewError):
            direct_ssh.match(self._observation([self._row(), self._row()]), self.source, None)

    def test_cached_signature_cannot_move_to_different_terminal(self):
        first = self._observation([self._row()])
        unchanged = self._row()
        del unchanged['conversation']
        unchanged['previously_observed'] = unchanged.pop('signature')
        same = self._observation([dict(unchanged)], first)
        self.assertEqual(direct_ssh.match(first, self.source, None), direct_ssh.match(same, self.source, None))
        changed = self._observation([dict(unchanged, tty='/dev/pts/9')], first)
        with self.assertRaises(ViewError):
            direct_ssh.match(changed, self.source, None)

    def test_outage_shares_retry_and_keeps_last_verified_time(self):
        prior = self._observation([self._row()])
        with patch.object(direct_ssh, 'query', side_effect=ViewError('offline')) as calls:
            owner = direct_ssh.Observations()
            config = dict(owner=self.scope['owner'], account='alice')
            owner.entries[scope_key(config)] = dict(prior, next=0)
            for _ in range(50):
                result = owner.get(config)
                binding = direct_ssh.match(result, self.source, None)
                self.assertEqual(binding['status'], 'stale')
                self.assertEqual(binding['verified_at'], prior['verified_at'])
            self.assertEqual(calls.call_count, 1)
            owner.get(dict(config, account='bob'))
            self.assertEqual(calls.call_count, 2)

    def test_anonymous_native_requires_unique_destination_name_and_source_title(self):
        option = dict(name='thread one', conversation=self.exact)
        bare = dict(candidates=[option])
        self.assertEqual(direct_ssh.conversation(bare, 'thread one | work'), self.exact)
        self.assertIsNone(direct_ssh.conversation(bare, 'unrelated'))
        self.assertIsNone(direct_ssh.conversation(dict(candidates=[option, option]), 'thread one'))
        self.assertIsNone(direct_ssh.conversation(self._row(native_title='other'), 'thread one'))

    def test_receiver_uses_one_native_membership_read_for_unchanged_clients(self):
        clients = [dict(tty='/dev/pts/'+str(i), connection=['host', str(i), 'remote', '22'],
                        process=dict(pid=i,birth='A'), candidate=dict(id='id-'+str(i), cwd='/work'))
                   for i in range(50)]
        config = dict(harness=dict(endpoint='unix:///fixture', codex_home='/fixture'))
        class Reader:
            server_metadata = dict(codexHome='/fixture')
            reads = 0
            batches = 0
            def __enter__(self):
                return self
            def __exit__(self, *exc):
                pass
            def request(self, method, params):
                assert method == 'thread/loaded/list'
                self.batches += 1
                return dict(data=['id-'+str(i) for i in range(50)], nextCursor=None)
            def read_thread(self, thread_id):
                self.reads += 1
                return dict(id=thread_id, modelProvider='x', cwd='/work')
        reader = Reader()
        with patch.object(destination, 'scope', return_value=self.scope), \
             patch.object(destination, '_ssh_processes', return_value=range(50)), \
             patch.object(destination, 'client', side_effect=lambda i, profile: dict(clients[i])), \
             patch.object(destination, 'process_identity', return_value='A'), \
             patch.object(destination, 'SharedAppServerReader', return_value=reader):
            first = destination.inventory(config)
            seen = {r['signature'] for r in first['clients']}
            self.assertEqual((reader.batches, reader.reads), (1, 50))
            again = destination.inventory(config, seen)
            self.assertEqual((reader.batches, reader.reads), (2, 50))
            self.assertTrue(all(r.get('previously_observed') for r in again['clients']))

    def test_duplicate_name_after_rename_with_unchanged_membership_is_ambiguous(self):
        from unittest.mock import MagicMock
        config = dict(harness=dict(endpoint='fixture', codex_home='/home/alice'))
        names = {'one': 'first', 'two': 'second'}
        def thread(identifier):
            return dict(id=identifier, name=names[identifier], modelProvider='fixture', cwd='/work')
        reader = MagicMock()
        reader.__enter__.return_value = reader
        reader.server_metadata = dict(codexHome='/home/alice')
        reader.request.side_effect = lambda method, params: dict(
            data=list(names) if method == 'thread/loaded/list' else [thread(identifier) for identifier in names], nextCursor=None)
        reader.read_thread.side_effect = thread
        def client(*unused):
            return dict(process=dict(pid=42, birth='A'), candidate=dict(id=None, cwd='/work'),
                        connection=self.source['connection'], tty='/dev/pts/3')
        with patch.object(destination, 'scope', return_value=self.scope), \
             patch.object(destination, '_ssh_processes', return_value=[42]), \
             patch.object(destination, 'client', side_effect=client), \
             patch.object(destination, 'process_identity', return_value='A'), \
             patch.object(destination, 'SharedAppServerReader', return_value=reader):
            first = destination.inventory(config)['clients'][0]
            self.assertEqual('one', direct_ssh.conversation(first, 'first')['thread_id'])
            names['two'] = 'first'
            second = destination.inventory(config, [first['signature']])['clients'][0]
            self.assertNotIn('previously_observed', second)
            self.assertIsNone(direct_ssh.conversation(second, 'first'))

    def test_daemon_limits_simultaneous_scopes_and_holds_one_lease_per_scope(self):
        from threading import Event
        from codex_wake.direct_ssh_observation import _lease
        scheduler = MonitorObservations()
        release = Event()
        started = [Event(), Event(), Event()]
        def block(root, alias, account, key, lease):
            started[int(alias)].set()
            release.wait(3)
        with tempfile.TemporaryDirectory() as tmp, scheduler.background(), patch(
                'codex_wake.direct_ssh_observation.observe', side_effect=block):
            root = Path(tmp)
            configs = [dict(account='alice', host=str(i)) for i in range(3)]
            try:
                for i, config in enumerate(configs):
                    scheduler.get(root, str(i), config, schedule=True)
                for signal in started[:2]:
                    self.assertTrue(signal.wait(1))
                self.assertFalse(started[2].is_set())
                lease = root/'direct-ssh'/'observations'/scope_key(configs[0])/'observe.lock'
                self.assertIsNone(_lease(lease))
            finally:
                release.set()

    def test_only_background_query_capture_holds_shared_launch_gate(self):
        import threading
        from codex_wake.direct_ssh import query
        from codex_wake.direct_ssh_observation import observations
        gate = threading.Lock()
        def captured(*args, **kwargs):
            self.assertFalse(gate.acquire(blocking=False))
            return '{}'
        observations.local.launch_gate = gate
        try:
            with patch('codex_wake.direct_ssh.command', return_value=['ssh']), patch(
                    'codex_wake.direct_ssh._capture', side_effect=captured):
                self.assertEqual(query({}, 'inventory'), {})
            self.assertTrue(gate.acquire(blocking=False))
            gate.release()
        finally:
            del observations.local.launch_gate
        with patch('codex_wake.direct_ssh.command', return_value=['ssh']), patch(
                'codex_wake.direct_ssh._capture', return_value='{}'):
            self.assertEqual(query({}, 'inventory'), {})

    def test_background_capture_budget_includes_gate_wait_and_releases_after_error(self):
        import threading
        from codex_wake.direct_ssh import query
        from codex_wake.direct_ssh_observation import observations
        from codex_wake.ssh_views import ViewError
        from unittest.mock import Mock
        unavailable = Mock()
        unavailable.acquire.return_value = False
        observations.local.launch_gate = unavailable
        try:
            with patch('codex_wake.direct_ssh._capture') as capture:
                with self.assertRaises(ViewError):
                    query({}, 'inventory')
                capture.assert_not_called()
                unavailable.acquire.assert_called_once_with(timeout=6)
                unavailable.release.assert_not_called()
            gate = threading.Lock()
            observations.local.launch_gate = gate
            with patch('codex_wake.direct_ssh.command', return_value=['ssh']), patch(
                    'codex_wake.direct_ssh._capture', side_effect=OSError('unavailable')) as capture:
                with self.assertRaises(ViewError):
                    query({}, 'inventory')
                self.assertGreater(capture.call_args.kwargs['timeout'], 0)
                self.assertLessEqual(capture.call_args.kwargs['timeout'], 6)
            self.assertTrue(gate.acquire(blocking=False))
            gate.release()
        finally:
            del observations.local.launch_gate

    def test_readonly_tab_listing_creates_no_monitor_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch('subprocess.Popen') as spawn:
                MonitorObservations().get(root, 'target', {'account':'alice'}, schedule=False)
            spawn.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])

    def test_ordinary_unregistered_ssh_is_visible_and_held(self):
        row = dict(argv=['ssh', '-p', '2022', 'alice@example'])
        with tempfile.TemporaryDirectory() as tmp:
            evidence = direct_ssh.discover(Path(tmp), 'example', row, None)
        self.assertEqual(evidence, dict(alias='example', status='unknown',
                        login_account='alice', reason='direct_ssh_route_unregistered'))
        class Local:
            pass
        tab = dict(session='saved', title='remote', index=4, panes=[dict(direct_ssh=evidence)])
        self.assertEqual(reconcile_tab(Local(), tab, preview=False, reserved_indices=[])['reason'],
                         'direct_ssh_route_unregistered')

    def test_route_never_replays_registered_unrelated_command(self):
        from codex_wake.controller_hosts import HostRegistry
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registry = root / 'registry'
            dest = HostRegistry(registry).register('host', 'linux', kind='linux', authority='owned',
                destination='alice@target', command='another-command', operator=True)
            path = root/'direct-ssh/routes/alice@target.json'
            config = dict(owner=dest['target'], registry=str(registry), account='alice')
            write(path, config)
            with self.assertRaisesRegex(ViewError, 'direct_ssh_receiver_unregistered'):
                direct_ssh.route(root, 'target', 'alice')
            fixed = ['codex-wake', 'ssh-views', 'destination', '--config', '/private/test']
            write(path, dict(config, receiver_argv=fixed))
            import sqlite3
            connect = sqlite3.connect
            connections = []
            def track_connection(*args, **kwargs):
                connections.append(connect(*args, **kwargs))
                return connections[-1]
            with patch.object(sqlite3, 'connect', side_effect=track_connection):
                ready = direct_ssh.route(root, 'target', 'alice')
            with self.assertRaises(sqlite3.ProgrammingError):
                connections[0].execute('SELECT 1')
            self.assertEqual(direct_ssh.command(ready, 'inventory')[-1], ' '.join(fixed+['inventory']))
            write(path, dict(config, account='mallory', receiver_argv=fixed))
            with self.assertRaises(ViewError):
                direct_ssh.route(root, 'target', 'alice')
