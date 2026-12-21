"""Recovery setup through normal registration, persisted receipts and dispatch."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from codex_wake.cli import run
from codex_wake.process import process_identity
from codex_wake.records import all_records
from codex_wake.session_permissions import PermissionStore, Principal
from codex_wake.sessions import build_snapshot
from codex_wake.wake_policy import _write
from test_session_bindings import pane
from test_wake_session_modes import CLOCK, THREAD


class AutomaticRestoration(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ))
        os.environ.pop('CODEX_WAKE_MESSAGE_DB_DSN', None)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.socket = str(self.root / 'byobu')
        self.home = self.root / 'home'
        self.home.mkdir(mode=0o700)
        self.endpoint = 'unix:///fixture'
        self.thread = dict(id=THREAD, name='Auth', cwd=str(self.root), modelProvider='fixture',
                           status=dict(type='idle'))
        self.client = dict(pane('Auth | ' + THREAD, pid=os.getpid()),
                           client_start_time_ticks=process_identity(os.getpid())['start_time_ticks'],
                           socket=self.socket, pane_current_path=str(self.root), window_name='Auth')
        self.host = self.root / 'controller-tabs.json'
        _write(self.host, dict(schema_version=1, workspaces=dict(
            default=dict(kind='byobu', socket_path=self.socket))))
        self.principal = Principal(THREAD)
        self.clock = dict(reason='authenticated_utc', valid_for_ns=1000000000,
            utc=dict(status='network', lower=2000000000., upper=2000000000.),
            counter=dict(epoch='c357309d-c209-4467-b757-e1488e6b1aaa',
                         counter=1000, frequency=1000, rate_ppm=0))
        self.mock('measurements.snapshot', return_value=self.clock)
        self.mock('native_clock.snapshot', return_value=CLOCK)
        PermissionStore(self.root).configure(dict(version=1, **{'global':dict(actions={})}),
                                             Principal('owner','operator'), expected_revision=0)
        reader = self.mock('shared_app_server.SharedAppServerReader').return_value.__enter__.return_value
        reader.server_metadata = dict(codexHome=str(self.home))
        reader.read_thread.return_value = self.thread
        self.mock('native_protocol.native_request', return_value=dict(thread=self.thread))
        self.mock('sessions.observe', side_effect=self.snapshot)
        self.mock('sessions.revalidate_attachment', return_value=True)
        self.mock('process.codex_client_scope', return_value=True)
        self.mock('signal_records.probe_managed_reader_capability').return_value.schema_versions = [8]
        self.mock('monitor.read_monitor_health', return_value=dict(mode='loop',
            reader_capabilities=['wake_session_modes_v1','native_file_until_event_v1','recurring_schedules_v1']))

    def mock(self, name, **kwargs):
        return self.enterContext(patch('codex_wake.' + name, **kwargs))

    def snapshot(self, **kwargs):
        return build_snapshot([self.thread], [self.client], dict(
            app_server=dict(availability='available', home=str(self.home), endpoint=self.endpoint),
            tmux=dict(availability='available')))

    def register(self, key='check', *, codex_path=sys.executable):
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(run(['--wake-root', str(self.root), 'native','file','--json',
                '--session-mode','reopen_live','--observation-policy','until_event_or_cancel',
                '--wake-lifetime','persistent','--idempotency-key',key,'--codex-path',codex_path,
                '--endpoint',self.endpoint,THREAD,str(self.root/'done'),'--','check'],
                permission_principal=self.principal), 0)
        return json.loads(out.getvalue())

    def test_retry_after_missing_workspace_provisions_only_requested_intent(self):
        host = self.host.read_bytes()
        self.host.unlink()
        first, peer = self.register(), self.register('peer')
        self.assertFalse(first['armed'])
        self.assertEqual(first['restoration']['reason'], 'live_restore_terminal_server_unqualified')
        self.host.write_bytes(host)
        self.host.chmod(0o600)
        ready = self.register()
        self.assertTrue(ready['armed'], ready)
        self.assertEqual(ready['id'], first['id'])
        self.assertEqual(ready['restoration']['placement']['title'], 'Auth')
        self.assertEqual(self.register()['restoration'], ready['restoration'])
        from codex_wake.wake_mode_runtime import registration_harness_readiness
        records = {entry.record['id']:entry.record for entry in all_records(self.root)}
        self.assertEqual(set(records), {first['id'], peer['id']})
        self.assertNotEqual(registration_harness_readiness(self.root, records[peer['id']])['state'], 'ready')
        self.assertFalse((self.root/'wake-live-restore.json').exists())

    def test_interrupted_setup_cannot_arm_or_change_deadline_on_retry(self):
        def interrupted(path, value):
            if path.name == 'binding.json':
                raise OSError('interrupted publish')
            _write(path, value)
        with patch('codex_wake.wake_policy._write', side_effect=interrupted):
            held = self.register()
        self.assertFalse(held['armed'])
        before, = all_records(self.root)
        ready = self.register()
        after, = all_records(self.root)
        self.assertTrue(ready['armed'])
        self.assertEqual(before.record, after.record)
        self.assertEqual(ready['id'], held['id'])

    def test_revoked_workspace_blocks_reuse_of_setup(self):
        ready = self.register()
        self.assertTrue(ready['armed'])
        self.host.unlink()
        held = self.register()
        self.assertFalse(held['armed'])
        self.assertEqual(held['restoration']['reason'], 'live_restore_terminal_server_unqualified')

    def test_requested_launcher_must_match_the_verified_client(self):
        held = self.register(codex_path='/bin/true')
        self.assertFalse(held['armed'])
        self.assertEqual(held['restoration']['reason'], 'live_restore_launcher_unverified')

    def test_one_shot_show_retains_precise_setup_hold_until_resolution(self):
        host = self.host.read_bytes()
        self.host.unlink()
        held = self.register()
        self.assertEqual(held['restoration']['reason'], 'live_restore_terminal_server_unqualified')

        def show():
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(run(['--wake-root', str(self.root), 'show', held['id']]), 0)
            return json.loads(output.getvalue())['restoration']

        self.assertEqual(show(), held['restoration'])
        self.host.write_bytes(host)
        self.host.chmod(0o600)
        ready = self.register()
        self.assertEqual(show(), ready['restoration'])
        self.assertEqual(ready['restoration']['status'], 'configured')

    def test_schedule_show_retains_precise_setup_hold_with_live_attachment(self):
        from codex_wake.unified_wakes import WakeControls
        from test_recurring_schedules import request

        host = self.host.read_bytes()
        self.host.unlink()
        args = dict(request=request(session_mode='reopen_live'))
        controls = WakeControls(self.root, principal=self.principal, codex_path=sys.executable,
                                endpoint=self.endpoint)
        held = controls.execute('wakes.schedules.register', args)
        self.assertEqual(held['restoration']['reason'], 'live_restore_terminal_server_unqualified')
        show_args = dict(schedule_id=held['id'])
        shown = controls.execute('wakes.schedules.show', show_args)
        self.assertEqual(shown['restoration'], held['restoration'])
        self.assertEqual(shown['scheduling_status'], 'held_restoration')
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(run(['--wake-root', str(self.root), 'schedules', 'show', held['id']],
                                 permission_principal=self.principal), 0)
        self.assertEqual(json.loads(output.getvalue())['restoration'], held['restoration'])
        self.host.write_bytes(host)
        self.host.chmod(0o600)
        ready = controls.execute('wakes.schedules.register', args)
        self.assertEqual(controls.execute('wakes.schedules.show', show_args)['restoration'],
                         ready['restoration'])
        self.assertTrue(ready['armed'])

    def test_explicit_resume_denial_prevents_setup(self):
        PermissionStore(self.root).configure({'version':1, 'global':{'actions':{'resume.self':'deny'}}},
                                            Principal('owner','operator'), expected_revision=1)
        held = self.register()
        self.assertFalse(held['armed'])
        self.assertEqual(held['restoration']['reason'], 'permission_deny')
        recovery = self.root / 'wake-recovery'
        self.assertEqual(list(recovery.glob('*/profiles.json')), [])
        self.assertEqual(list(recovery.glob('*/binding.json')), [])
        self.assertEqual(len(list(recovery.glob('*/setup-hold.json'))), 1)

    def test_restart_recovers_interrupted_revision_and_child_inheritance(self):
        from codex_wake.automatic_restoration import RequestRestorer
        from codex_wake.recurring_schedules import poll_schedules, ScheduleStore
        from codex_wake.unified_wakes import WakeControls
        from codex_wake.wake_mode_runtime import registration_harness_readiness
        from test_recurring_schedules import request

        controls = WakeControls(self.root, principal=self.principal, codex_path=sys.executable,
                                endpoint=self.endpoint)
        original = request(session_mode='reopen_live')
        first = controls.execute('wakes.schedules.register', dict(request=original))
        with patch('codex_wake.automatic_restoration.prepare_schedule', side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                controls.execute('wakes.schedules.revise', dict(schedule_id=first['id'],
                    request=dict(original, end=dict(kind='count', count=4)), expected_revision=1))
        store = ScheduleStore(self.root)
        self.assertEqual(store.read(first['id'])['revision'], 2)
        poll_schedules(self.root, CLOCK)
        child, = all_records(self.root)
        self.assertEqual(registration_harness_readiness(self.root, child.record)['state'], 'ready')
        self.assertEqual(store.read(first['id'])['occurrences'][0]['revision'], 2)

        # Reproduce interruption after the child was retained and before its
        # identifier was published back into the scheduler's occurrence.
        schedule = store.read(first['id'])
        occurrence, = schedule['occurrences']
        occurrence.pop('wake_id')
        occurrence['state'] = 'queued'
        store.save(schedule)
        RequestRestorer(self.root, child.record['id']).binding_path.unlink()
        poll_schedules(self.root, CLOCK)
        restored, = all_records(self.root)
        self.assertEqual(restored.record['id'], child.record['id'])
        self.assertEqual(registration_harness_readiness(self.root, restored.record)['state'], 'ready')

        # Legacy children lack the marker. An exact published occurrence can
        # still prove ownership; a matching arbitrary idempotency key cannot.
        from codex_wake.records import write_record
        restored.record['scheduling_intent'].pop('recovery_source')
        write_record(self.root, restored.record)
        binding = RequestRestorer(self.root, restored.record['id']).binding_path
        binding.unlink()
        poll_schedules(self.root, CLOCK)
        self.assertEqual(registration_harness_readiness(self.root, restored.record)['state'], 'ready')

        schedule = store.read(first['id'])
        occurrence, = schedule['occurrences']
        occurrence.pop('wake_id')
        occurrence['state'] = 'queued'
        store.save(schedule)
        binding.unlink()
        poll_schedules(self.root, CLOCK)
        self.assertFalse(binding.exists())
        self.assertIn('occurrence recovery owner differs', store.read(first['id'])['attention'])

    def test_schedule_revision_and_restart_keep_recovery_on_correct_occurrence(self):
        from codex_wake.unified_wakes import WakeControls
        from codex_wake.recurring_schedules import poll_schedules, ScheduleStore
        from codex_wake.wake_mode_runtime import registration_harness_readiness
        from test_recurring_schedules import request
        controls = WakeControls(self.root, principal=self.principal, codex_path=sys.executable,
                                endpoint=self.endpoint)
        req = request(session_mode='reopen_live')
        first = controls.execute('wakes.schedules.register', dict(request=req))
        self.assertTrue(first['armed'], first['restoration'])
        again = controls.execute('wakes.schedules.register', dict(request=req))
        self.assertEqual(first['id'], again['id'])
        self.assertEqual(first['revision'], again['revision'])
        self.client['window_name'] = 'Renamed'
        revised = controls.execute('wakes.schedules.revise', dict(schedule_id=first['id'],
            request=dict(req, end=dict(kind='count', count=4)), expected_revision=1))
        self.assertEqual(revised['next_due_at'], first['next_due_at'])
        self.assertEqual(revised['restoration'], first['restoration'])
        poll_schedules(self.root, CLOCK)
        found, = all_records(self.root)
        self.assertEqual(registration_harness_readiness(self.root, found.record)['state'], 'ready')
        store = ScheduleStore(self.root)
        item = store.read(first['id'])
        self.assertEqual(len(item['occurrences']), 1)
        self.assertEqual(item['occurrences'][0]['wake_id'], found.record['id'])
        self.assertEqual(store.receipt(item)['restoration'], first['restoration'])
        self.host.unlink()
        self.assertFalse(controls.execute('wakes.schedules.show', dict(schedule_id=first['id']))['armed'])
