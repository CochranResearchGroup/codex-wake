from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from codex_wake.records import WakeError
from codex_wake.supervisor import build_supervisor_config, enroll_root


class SchedulingTests(unittest.TestCase):
    def test_enrollment_preserves_distinct_finite_cadence(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            path = enroll_root(wake_root=base / 'wake', registry_dir=base / 'registry',
                               poll_interval=60)
            self.assertEqual(json.loads(path.read_text())['poll_interval'], 60)
            for value in (0, -1, float('inf'), float('nan'), True):
                with self.assertRaises(WakeError):
                    enroll_root(wake_root=base / 'other', registry_dir=base / 'registry',
                                poll_interval=value)

    def test_process_scheduler_polls_real_roots_and_preserves_cadence(self):
        from codex_wake.supervisor_scheduler import SupervisorScheduler
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = build_supervisor_config(registry_dir=base / 'registry',
                state_dir=base / 'state/supervisor', interval=0.1,
                max_workers=2, poll_timeout=10, validate_executable=False)
            root = base / 'wake'
            enroll_root(wake_root=root, registry_dir=config.registry_dir, root_id='slow',
                        poll_interval=60)
            with SupervisorScheduler(config, dispatch=False) as scheduler:
                completed = []
                end = time.monotonic() + 8
                while not completed and time.monotonic() < end:
                    completed.extend(scheduler.tick())
                    time.sleep(0.01)
                self.assertEqual(len(completed), 1)
                self.assertTrue(completed[0]['ok'], completed)
                self.assertEqual(scheduler.tick(), [])
                self.assertEqual(scheduler.running_count, 0)
                self.assertEqual(len(scheduler.worker_pids), 1)

    def test_abandoned_poll_is_held_and_requires_exact_reconciliation(self):
        from codex_wake.supervisor_scheduler import SupervisorScheduler, reconcile_root
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = build_supervisor_config(registry_dir=base / 'registry',
                state_dir=base / 'state/supervisor', validate_executable=False)
            root = base / 'wake'; root.mkdir()
            enroll_root(wake_root=root, registry_dir=config.registry_dir, root_id='one')
            inflight = config.state_dir / 'inflight'; inflight.mkdir(parents=True)
            (inflight / 'old.json').write_text(json.dumps({
                'root_id': 'one', 'wake_root': str(root), 'token': 'old-token'}))
            with SupervisorScheduler(config, dispatch=False) as scheduler:
                self.assertEqual(scheduler.tick(), [])
                hold = json.loads((root / 'monitor-reconciliation.json').read_text())
                self.assertEqual(hold['token'], 'old-token')
                with self.assertRaises(WakeError):
                    reconcile_root(config, 'one', expected_token='wrong')
            reconcile_root(config, 'one', expected_token='old-token')
            self.assertFalse((root / 'monitor-reconciliation.json').exists())

    def test_startup_recovers_a_versioned_interrupted_poll(self):
        from codex_wake.supervisor_scheduler import SupervisorScheduler, _key
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = build_supervisor_config(registry_dir=base / 'registry',
                state_dir=base / 'state/supervisor', validate_executable=False)
            root = base / 'wake'
            root.mkdir()
            enroll_root(wake_root=root, registry_dir=config.registry_dir, root_id='one')
            hold = root / 'monitor-reconciliation.json'
            inflight = config.state_dir / 'inflight' / (_key(str(root)) + '.json')
            inflight.parent.mkdir(parents=True)
            inflight.write_text(json.dumps({'root_id': 'one', 'wake_root': str(root),
                'token': 'interrupted-token', 'recovery_schema': 1}))
            receipt = config.state_dir / 'reconciled' / 'interrupted-token.json'
            for _ in range(2):
                with SupervisorScheduler(config, dispatch=False) as scheduler:
                    self.assertFalse(hold.exists())
                    self.assertFalse(inflight.exists())
                    self.assertEqual(json.loads(receipt.read_text())['recovery'], 'record_scoped')
                    scheduler.tick()
                    self.assertEqual(scheduler.running_count, 1)

    def test_startup_retries_recovery_when_the_previous_poll_releases_ownership(self):
        from codex_wake.monitor_ownership import MonitorOwnership
        from codex_wake.supervisor_scheduler import SupervisorScheduler, _key

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = build_supervisor_config(registry_dir=base / 'registry',
                state_dir=base / 'state/supervisor', interval=0.02, validate_executable=False)
            root = base / 'wake'
            enroll_root(wake_root=root, registry_dir=config.registry_dir, root_id='one')
            inflight = config.state_dir / 'inflight' / (_key(str(root)) + '.json')
            inflight.parent.mkdir(parents=True)
            inflight.write_text(json.dumps({'root_id': 'one', 'wake_root': str(root),
                'token': 'contention', 'recovery_schema': 1}))
            hold = root / 'monitor-reconciliation.json'
            scheduler = SupervisorScheduler(config, dispatch=False)
            with MonitorOwnership(root) as previous:
                self.assertTrue(previous.acquired)
                scheduler.__enter__()
                self.addCleanup(scheduler.close)
                scheduler.tick()
                self.assertTrue(hold.exists())
                self.assertEqual(scheduler.running_count, 0)
            limit = time.monotonic() + 2
            while not scheduler.running_count and time.monotonic() < limit:
                scheduler.tick()
                time.sleep(0.01)
            self.assertFalse(hold.exists())
            self.assertEqual(scheduler.running_count, 1)
            scheduler.close()

    def test_startup_waits_for_cancellation_custody_before_legacy_recovery(self):
        import fcntl
        from contextlib import ExitStack
        from datetime import UTC, datetime

        from codex_wake.records import build_record, write_record
        from codex_wake.supervisor_scheduler import SupervisorScheduler
        from codex_wake.wake_control import _lock

        with tempfile.TemporaryDirectory() as tmp, ExitStack() as cleanup:
            base = Path(tmp)
            config = build_supervisor_config(registry_dir=base / 'registry',
                state_dir=base / 'state/supervisor', interval=0.02, validate_executable=False)
            root = base / 'wake'
            enroll_root(wake_root=root, registry_dir=config.registry_dir, root_id='one')
            record = build_record(predicate=dict(type='file_exists', path=str(root / 'done')),
                target=dict(transport='tmux'), prompt='Check', cwd=root,
                now=datetime(2020, 1, 1, tzinfo=UTC))
            firing = write_record(root, dict(record, status='firing'))
            inflight = config.state_dir / 'inflight'
            inflight.mkdir(parents=True)
            (inflight / 'previous.json').write_text(json.dumps({
                'root_id': 'one', 'wake_root': str(root), 'token': 'cancel-custody',
                'recovery_schema': 1,
            }))
            hold = root / 'monitor-reconciliation.json'
            scheduler = SupervisorScheduler(config, dispatch=False)
            cleanup.callback(scheduler.close)
            with _lock(root, 'effects.lock', fcntl.LOCK_EX):
                scheduler.__enter__()
                scheduler.tick()
                self.assertTrue(hold.exists())
                self.assertNotIn('ack_wait_time_held', json.loads(firing.read_text()))
                self.assertEqual(scheduler.running_count, 0)
            end = time.monotonic() + 5
            while hold.exists() and time.monotonic() < end:
                scheduler.tick()
                time.sleep(0.01)
            self.assertFalse(hold.exists())
            self.assertTrue(json.loads(firing.read_text())['ack_wait_time_held'])

    def test_hung_root_does_not_block_another_root_and_is_held(self):
        from codex_wake.supervisor_scheduler import SupervisorScheduler
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = build_supervisor_config(registry_dir=base / 'registry',
                state_dir=base / 'state/supervisor', interval=0.05,
                max_workers=2, poll_timeout=1.5, validate_executable=False)
            blocked = base / 'blocked'; (blocked / 'pending').mkdir(parents=True)
            os.mkfifo(blocked / 'pending/wake_blocked.json')
            enroll_root(wake_root=blocked, registry_dir=config.registry_dir, root_id='blocked')
            enroll_root(wake_root=base / 'healthy', registry_dir=config.registry_dir, root_id='healthy')
            completed = []
            with SupervisorScheduler(config, dispatch=False) as scheduler:
                end = time.monotonic() + 6
                while time.monotonic() < end:
                    completed.extend(scheduler.tick())
                    if (blocked / 'monitor-reconciliation.json').exists():
                        break
                    time.sleep(0.01)
                self.assertTrue(any(r['root_id'] == 'healthy' and r['ok'] for r in completed))
                failures = [r for r in completed if r['root_id'] == 'blocked']
                self.assertEqual(failures[0]['error'], 'poll_timeout_outcome_unknown')
                self.assertTrue((blocked / 'monitor-reconciliation.json').is_file())
                self.assertLessEqual(len(scheduler.worker_pids), 2)

    def test_interrupted_worker_recovers_without_restarting_coordinator(self):
        from codex_wake.monitor import read_monitor_health
        from codex_wake.supervisor_scheduler import SupervisorScheduler

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = build_supervisor_config(registry_dir=base / 'registry',
                state_dir=base / 'state/supervisor', interval=0.05,
                poll_timeout=1.0, validate_executable=False)
            root = base / 'wake'
            enroll_root(wake_root=root, registry_dir=config.registry_dir, root_id='one',
                        poll_interval=0.25)
            stalled = root / 'pending/wake-blocked.json'
            stalled.parent.mkdir(parents=True)
            os.mkfifo(stalled)
            with SupervisorScheduler(config, dispatch=False) as scheduler:
                end = time.monotonic() + 8
                while time.monotonic() < end:
                    results = scheduler.tick()
                    if results:
                        break
                    time.sleep(0.01)
                else:
                    self.fail('worker did not hit the interrupted poll boundary')
                failure, = results
                self.assertEqual(failure['error'], 'poll_timeout_outcome_unknown')
                self.assertTrue((root / 'monitor-reconciliation.json').exists())
                stalled.unlink()

                while time.monotonic() < end:
                    results = scheduler.tick()
                    if results:
                        break
                    time.sleep(0.01)
                else:
                    self.fail('root did not resume polling')
                completed, = results
                self.assertTrue(completed['ok'], completed)
                self.assertTrue(read_monitor_health(root, config.state_dir.parent / 'monitors'))
                receipt = config.state_dir / 'reconciled' / (failure['reconciliation_token'] + '.json')
                self.assertEqual(json.loads(receipt.read_text())['recovery'], 'record_scoped')

    def test_status_replaces_old_timing_on_abandoned_poll_recovery(self):
        from codex_wake.supervisor import supervisor_status
        from codex_wake.supervisor_scheduler import SupervisorScheduler

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = build_supervisor_config(registry_dir=base / 'registry',
                state_dir=base / 'state/supervisor', interval=0.05, validate_executable=False)
            root = base / 'wake'
            enroll_root(wake_root=root, registry_dir=config.registry_dir, root_id='one')
            with SupervisorScheduler(config, dispatch=False) as scheduler:
                end = time.monotonic() + 6
                while not scheduler.tick():
                    if time.monotonic() >= end:
                        self.fail('initial poll did not complete')
                    time.sleep(0.01)
            self.assertEqual(supervisor_status(config)['roots'][0]['last_poll']['outcome'], 'completed')

            inflight = config.state_dir / 'inflight'
            (inflight / 'interrupted.json').write_text(json.dumps({
                'root_id': 'one', 'wake_root': str(root), 'token': 'interrupted'}))
            with SupervisorScheduler(config, dispatch=False):
                status, = supervisor_status(config)['roots']
                self.assertTrue(status['reconciliation_required'])
                self.assertEqual(status['last_poll'],
                                 {'outcome': 'uncertain', 'cpu_seconds': None, 'elapsed_seconds': None})

    def test_status_reports_bounded_per_root_timing_across_restart(self):
        from codex_wake.supervisor import supervisor_status
        from codex_wake.supervisor_scheduler import SupervisorScheduler

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = build_supervisor_config(registry_dir=base / 'registry',
                state_dir=base / 'state/supervisor', interval=0.05,
                max_workers=2, poll_timeout=1.5, validate_executable=False)
            slow = base / 'slow'
            (slow / 'pending').mkdir(parents=True)
            os.mkfifo(slow / 'pending/wake-blocked.json')
            enroll_root(wake_root=slow, registry_dir=config.registry_dir, root_id='slow')
            enroll_root(wake_root=base / 'healthy', registry_dir=config.registry_dir, root_id='healthy')

            def readback():
                return {root['root_id']: root['last_poll'] for root in supervisor_status(config)['roots']}

            with SupervisorScheduler(config, dispatch=False) as scheduler:
                end = time.monotonic() + 6
                while time.monotonic() < end:
                    results = scheduler.tick()
                    if any(result.get('error') == 'poll_timeout_outcome_unknown' for result in results):
                        break
                    time.sleep(0.01)
                else:
                    self.fail('blocked root never timed out')
                self.assertEqual(readback()['healthy']['outcome'], 'completed')

            retained = readback()
            self.assertEqual(retained['healthy']['outcome'], 'completed')
            self.assertGreaterEqual(retained['healthy']['cpu_seconds'], 0)
            self.assertGreater(retained['healthy']['elapsed_seconds'], 0)
            self.assertEqual(retained['slow']['outcome'], 'uncertain')
            self.assertIsNone(retained['slow']['cpu_seconds'])
            self.assertGreaterEqual(retained['slow']['elapsed_seconds'], config.poll_timeout)
            self.assertEqual(set(retained['slow']), {'outcome', 'cpu_seconds', 'elapsed_seconds'})
            with SupervisorScheduler(config, dispatch=False):
                self.assertEqual(readback(), retained)

    def test_cli_enrollment_rejects_nonfinite_values_and_publishes_cadence(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            command = [sys.executable, '-m', 'codex_wake.entrypoint', 'supervisor', 'enroll',
                '--registry-dir', str(base / 'registry'), '--state-dir', str(base / 'state'),
                '--wake-root', str(base / 'wake'), '--root-id', 'public']
            result = subprocess.run(command + ['--poll-interval', '60'],
                                    text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads((base / 'registry/public.json').read_text())['poll_interval'], 60)
            rejected = subprocess.run(command + ['--poll-interval', 'nan'],
                                      text=True, capture_output=True, timeout=10)
            self.assertEqual(rejected.returncode, 2)
            self.assertEqual(json.loads((base / 'registry/public.json').read_text())['poll_interval'], 60)

    def test_invalid_root_path_reports_failure_without_blocking_healthy_root(self):
        from codex_wake.supervisor_scheduler import SupervisorScheduler
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = build_supervisor_config(registry_dir=base / 'registry',
                state_dir=base / 'state/supervisor', validate_executable=False)
            bad = base / 'bad'; bad.mkdir()
            enroll_root(wake_root=bad, registry_dir=config.registry_dir, root_id='bad')
            enroll_root(wake_root=base / 'healthy', registry_dir=config.registry_dir, root_id='healthy')
            bad.rmdir(); bad.symlink_to(bad)
            results = []
            with SupervisorScheduler(config, dispatch=False) as scheduler:
                end = time.monotonic() + 8
                while time.monotonic() < end:
                    results.extend(scheduler.tick())
                    if any(r['root_id'] == 'healthy' and r['ok'] for r in results):
                        break
                    time.sleep(0.01)
            self.assertTrue(any(r['root_id'] == 'bad' and not r['ok'] for r in results))
            self.assertTrue(any(r['root_id'] == 'healthy' and r['ok'] for r in results))
