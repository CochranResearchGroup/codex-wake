"""Recovery observes completed polls and never treats a restart as success."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import patch

from codex_wake.supervisor_recovery import recovery_tick, recovery_status, set_recovery_intent


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.root = base / 'root'
        self.root.mkdir()
        self.config = SimpleNamespace(state_dir=base/'state'/'supervisor', registry_dir=base/'registry', name='fixture.service')
        from codex_wake.supervisor import enroll_root
        from codex_wake.recurring_schedules import ScheduleStore
        enroll_root(wake_root=self.root, registry_dir=self.config.registry_dir,
                    root_id='one', now=datetime(2020, 1, 1, tzinfo=UTC))
        request = dict(idempotency_key='fixture', thread_id='11111111-1111-4111-8111-111111111111',
            prompt='Check status', session_mode='background',
            cadence=dict(kind='interval', seconds=60, start_at='2033-05-18T03:33:20Z'),
            end=dict(kind='count', count=3), missed=dict(policy='latest', max_lateness_seconds=86400),
            overlap=dict(policy='queue', limit=2), delivery_window_seconds=3600)
        ScheduleStore(self.root).save(dict(id='schedule_'+'0'*32, version=1, root=str(self.root),
            request=request, state='enabled', occurrences=[]))
        self.now = 1000
        self.health = None
        self.calls = []
        self.runner = SimpleNamespace(run=self.run_command)
        for target, kwargs in [
            ('codex_wake.measurements.utc_bounds', dict(side_effect=lambda: (self.now, self.now))),
        ]:
            p = patch(target, **kwargs)
            p.start()
            self.addCleanup(p.stop)

    def run_command(self, args, **kwargs):
        self.calls.append(args)
        return subprocess.CompletedProcess(args, 0, '', '')

    def tick(self, seconds=60, **kwargs):
        self.now += seconds
        if self.health is not None:
            from codex_wake.monitor import monitor_health_path
            path = monitor_health_path(self.root, self.config.state_dir.parent / 'monitors')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(dict(self.health, wake_root=str(self.root.resolve()))))
        return recovery_tick(self.config, runner=self.runner, **kwargs)

    def test_alias_cannot_hide_replacement_hold_during_recovery(self):
        from codex_wake.supervisor import enroll_root
        enroll_root(wake_root=self.root, registry_dir=self.config.registry_dir,
                    root_id='two', now=datetime(2020, 1, 1, tzinfo=UTC))
        marker = self.root / 'monitor-reconciliation.json'
        task = dict(root_id='one', wake_root=str(self.root.resolve()), recovery_schema=1,
                    token='original', reason='supervisor_stopped_with_inflight_poll')
        marker.write_text(json.dumps(task))
        self.assertEqual(self.tick()['status'], 'suspect')

        replacement = marker.with_suffix('.new')
        replacement.write_text(json.dumps(dict(task, token='replacement', reason='manual')))
        read = Path.read_text

        def replace_after_read(path, *args, **kwargs):
            content = read(path, *args, **kwargs)
            if path == marker and replacement.exists():
                replacement.replace(marker)
            return content

        with patch.object(Path, 'read_text', replace_after_read):
            result = self.tick()
        self.assertEqual(json.loads(marker.read_text())['token'], 'replacement')
        self.assertEqual(result['held_roots'], [str(self.root.resolve())])
        self.assertEqual(result['status'], 'held')
        self.assertEqual(self.calls, [])

    def test_old_marker_remains_restartable_when_read_updates_access_time(self):
        import os
        marker = self.root / 'monitor-reconciliation.json'
        marker.write_text(json.dumps(dict(
            root_id='one', wake_root=str(self.root.resolve()), recovery_schema=1,
            token='original', reason='supervisor_stopped_with_inflight_poll')))
        os.utime(marker, (1, 2))
        self.assertEqual(self.tick()['status'], 'suspect')
        self.assertEqual(self.tick()['status'], 'recovering')

    def test_missing_progress_two_observations_then_restart_and_escalate(self):
        self.assertEqual(self.tick()['status'], 'suspect')
        self.assertEqual(self.tick()['status'], 'recovering')
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.tick()['status'], 'recovering')
        self.assertEqual(self.tick()['status'], 'recovering')
        alerts = []
        self.assertEqual(self.tick(notify=alerts.append)['status'], 'escalated')
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(len(alerts), 1)
        self.tick(notify=alerts.append)
        self.assertEqual(len(alerts), 1)

    def test_stop_is_durable_and_running_explicitly_rearms(self):
        set_recovery_intent(self.config, mode='stopped')
        self.assertEqual(self.tick()['status'], 'stopped')
        self.assertEqual(recovery_status(self.config)['intent']['mode'], 'stopped')
        self.assertFalse(self.calls)
        set_recovery_intent(self.config, mode='running')
        self.assertEqual(self.tick()['status'], 'suspect')

    def test_maintenance_expires_only_at_qualified_lower_bound(self):
        set_recovery_intent(self.config, mode='maintenance')
        self.assertEqual(self.tick(899)['status'], 'maintenance')
        self.assertEqual(self.tick(1)['status'], 'suspect')

    def test_only_changed_completed_healthy_poll_proves_recovery(self):
        self.tick()
        self.tick()
        self.health = dict(checked_at='1970-01-01T00:18:40Z', source='supervisor', poll_result={})
        self.assertEqual(self.tick()['status'], 'healthy')
        self.assertEqual(self.tick()['status'], 'waiting_for_poll')
        self.health['checked_at'] = '1970-01-01T00:20:40Z'
        self.health['last_error'] = 'identity rejected'
        self.assertEqual(self.tick()['status'], 'suspect')
        self.assertEqual(self.tick()['status'], 'recovering')

    def test_malformed_state_and_reconciliation_do_not_restart(self):
        self.config.state_dir.mkdir(parents=True)
        (self.config.state_dir/'recovery.json').write_text('{}')
        self.assertEqual(self.tick()['status'], 'held')
        self.assertFalse(self.calls)

    def test_minimum_cadence_and_time_outage_hold(self):
        self.tick()
        self.assertEqual(self.tick(1)['status'], 'waiting')
        with patch('codex_wake.measurements.utc_bounds', side_effect=ValueError('outage')):
            self.assertEqual(self.tick()['status'], 'held')
        self.assertFalse(self.calls)

    def test_reconciliation_marker_is_an_independent_hold(self):
        (self.root/'monitor-reconciliation.json').write_text('{}')
        self.assertEqual(self.tick()['status'], 'held')
        self.assertFalse(self.calls)

    def test_notification_failure_is_retained_without_retry(self):
        for _ in range(4):
            self.tick()
        calls = []
        def fail(event):
            calls.append(event)
            raise RuntimeError('connector unavailable')
        result = self.tick(notify=fail)
        self.assertEqual(result['notification']['status'], 'outcome_unknown')
        self.assertTrue(result['incident_id'])
        self.tick(notify=fail)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]['incident_id'], result['incident_id'])

    def test_disabled_schedules_do_not_authorize_restart(self):
        with patch('codex_wake.recurring_schedules.ScheduleStore.records', return_value=[dict(state='disabled')]):
            self.assertEqual(self.tick()['status'], 'idle')
            self.assertEqual(self.tick()['status'], 'idle')
        self.assertFalse(self.calls)

    def test_one_shot_only_root_authorizes_restart_until_cancelled(self):
        from codex_wake.records import build_record, write_record
        from codex_wake.supervisor import enroll_root, unenroll_root

        unenroll_root(registry_dir=self.config.registry_dir, root_id='one')
        root = self.root.parent / 'one-shot'
        enroll_root(wake_root=root, registry_dir=self.config.registry_dir,
                    root_id='file', now=datetime(2020, 1, 1, tzinfo=UTC))
        now = datetime.fromtimestamp(self.now, UTC)
        record = build_record(predicate=dict(type='file_exists', path=str(root / 'done')),
                              target=dict(transport='tmux'), prompt='Check', cwd=root, now=now)
        write_record(root, record)
        self.assertEqual(self.tick()['status'], 'suspect')
        result = self.tick()
        self.assertEqual(result['status'], 'recovering')
        self.assertEqual(len(self.calls), 1)

        from codex_wake.records import cancel_record
        cancel_record(root, record['id'], now=now)
        self.assertEqual(self.tick()['status'], 'idle')
        self.assertEqual(len(self.calls), 1)

    def test_restart_failure_consumes_bounded_attempt(self):
        self.runner.run = lambda *a, **k: (_ for _ in ()).throw(OSError('systemctl unavailable'))
        self.tick()
        result = self.tick()
        self.assertEqual(result['attempts'], 1)
        self.assertEqual('OSError', result['restart_error'])
        self.tick()
        self.tick()
        self.assertEqual(self.tick()['status'], 'escalated')

    def test_held_root_does_not_block_another_root(self):
        from codex_wake.supervisor import enroll_root
        from codex_wake.recurring_schedules import ScheduleStore
        other = self.root.parent / 'other'
        other.mkdir()
        enroll_root(wake_root=other, registry_dir=self.config.registry_dir,
                    root_id='two', now=datetime(2020, 1, 1, tzinfo=UTC))
        record = ScheduleStore(self.root).records()[0]
        record['root'] = str(other)
        ScheduleStore(other).save(record)
        (self.root/'monitor-reconciliation.json').write_text('{}')
        self.assertEqual(self.tick()['status'], 'suspect')
        result = self.tick()
        self.assertEqual(result['status'], 'recovering')
        self.assertEqual(result['held_roots'], [str(self.root)])
        self.assertEqual(len(self.calls), 1)

    def test_recovered_notification_is_one_shot_with_incident_id(self):
        notices = []
        for _ in range(5):
            result = self.tick(notify=notices.append)
        incident = result['incident_id']
        self.health = dict(checked_at=datetime.fromtimestamp(self.now+60, UTC).isoformat(),
                           source='supervisor', poll_result={})
        self.assertEqual(self.tick(notify=notices.append)['status'], 'healthy')
        self.assertEqual(notices[-1]['reason'], 'scheduler_progress_recovered')
        self.assertEqual(notices[-1]['incident_id'], incident)
        self.tick(notify=notices.append)
        self.assertEqual(len(notices), 2)

    def test_symlinked_state_and_lock_fail_closed(self):
        self.config.state_dir.mkdir(parents=True)
        outside = self.root / 'outside'
        outside.write_text('{}')
        state = self.config.state_dir / 'recovery.json'
        state.symlink_to(outside)
        self.assertEqual(self.tick()['status'], 'held')
        state.unlink()
        lock = self.config.state_dir / 'recovery.lock'
        lock.unlink(missing_ok=True)
        lock.symlink_to(outside)
        self.assertEqual(self.tick()['status'], 'held')
        self.assertFalse(self.calls)

    def test_notification_attempt_is_durable_before_delivery_and_receipt_retained(self):
        for _ in range(4):
            self.tick()
        def deliver(event):
            stored = json.loads((self.config.state_dir/'recovery.json').read_text())
            self.assertEqual(stored['notification']['status'], 'outcome_unknown')
            return dict(status='sent', id='notice-1', secret='must not retain')
        result = self.tick(notify=deliver)
        self.assertEqual(result['notification']['receipt'], dict(status='sent', id='notice-1'))

    def test_healthy_slow_root_waits_for_its_configured_poll(self):
        from codex_wake.supervisor import enroll_root
        enroll_root(wake_root=self.root,registry_dir=self.config.registry_dir,root_id='one',
                    poll_interval=300,now=datetime(2020,1,1,tzinfo=UTC))
        self.health=dict(checked_at=datetime.fromtimestamp(self.now+60,UTC).isoformat(),source='supervisor',poll_result={})
        self.assertEqual(self.tick()['status'],'healthy')
        for _ in range(4):
            self.assertEqual(self.tick()['status'],'waiting_for_poll')
        self.assertFalse(self.calls,'healthy 300s cadence must not be restarted at120s')
        self.health['checked_at']=datetime.fromtimestamp(self.now+60,UTC).isoformat()
        self.assertEqual(self.tick()['status'],'healthy')

    def test_upgrade_does_not_accept_a_preupgrade_poll(self):
        import sys
        from codex_wake.supervisor import build_supervisor_config,install_supervisor
        from codex_wake.supervisor_recovery import verify_recovery
        base=Path(self.temp.name)
        self.config=build_supervisor_config(name='fixture.service',codex_wake_path=sys.executable,
            registry_dir=self.config.registry_dir,state_dir=self.config.state_dir,
            unit_dir=base/'units',log_path=base/'supervisor.log')
        self.health=dict(checked_at=datetime.fromtimestamp(self.now+60,UTC).isoformat(),source='supervisor',poll_result={})
        self.assertEqual(self.tick()['status'],'healthy')
        original=self.runner.run
        self.runner.run=lambda argv,**kw: subprocess.CompletedProcess(argv,0,'active\n','') if 'is-active' in argv else original(argv,**kw)
        install_supervisor(self.config,self.runner)
        self.assertFalse(verify_recovery(self.config)['ready'],'pre-upgrade receipt must not qualify replacement')
        self.health['checked_at']=datetime.fromtimestamp(self.now+60,UTC).isoformat()
        self.health['supervisor_build_digest']='old-build'
        self.tick()
        self.assertFalse(verify_recovery(self.config)['ready'],'later old-build poll must not qualify replacement')
        from codex_wake.supervisor import supervisor_build_digest
        self.health['checked_at']=datetime.fromtimestamp(self.now+60,UTC).isoformat()
        self.health['supervisor_build_digest']=supervisor_build_digest()
        self.tick()
        self.assertTrue(verify_recovery(self.config)['ready'],'new-build post-upgrade poll must qualify')
