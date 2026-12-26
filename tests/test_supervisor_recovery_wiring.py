"""Public supervisor lifecycle preserves recovery independently of the process."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from codex_wake.supervisor import build_supervisor_config, install_supervisor, stop_supervisor


class NativeServices:
    """Native service-manager seam, without touching working-account units."""
    def __init__(self):
        self.calls = []
    def run(self, args, *, check=True):
        self.calls.append(args)
        return subprocess.CompletedProcess(args, 0, 'active\n' if 'is-active' in args else '', '')


class RecoveryWiring(unittest.TestCase):
    def test_install_arms_independent_watchdog_and_stop_persists_intent(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cli = base / 'codex-wake'
            cli.write_text('#!/bin/sh\nexit 0\n')
            cli.chmod(0o700)
            config = build_supervisor_config(codex_wake_path=str(cli),
                unit_dir=base/'units', log_path=base/'supervisor.log',
                registry_dir=base/'registry', state_dir=base/'state')
            manager = NativeServices()
            install_supervisor(config, manager)
            timer = config.unit_path.with_name(config.name.removesuffix('.service')+'-watchdog.timer')
            self.assertTrue(timer.exists(), 'Independent recurrence watchdog missing')
            text = timer.read_text()
            self.assertIn('OnUnitActiveSec=60', text)
            self.assertIn(['systemctl', '--user', 'enable', '--now', timer.name], manager.calls)
            stop_supervisor(config, manager)
            self.assertEqual(json.loads((config.state_dir/'recovery.json').read_text())['intent']['mode'], 'stopped')
            # Upgrading definitions without start must preserve explicit stop intent.
            install_supervisor(config, manager, start=False)
            self.assertEqual(json.loads((config.state_dir/'recovery.json').read_text())['intent']['mode'], 'stopped')


if __name__ == '__main__':
    unittest.main()

class RecurringRecoveryChain(unittest.TestCase):
    def test_clean_stop_then_upgrade_recovers_due_occurrence_without_duplicate(self):
        from datetime import UTC, datetime
        from types import SimpleNamespace
        from unittest.mock import patch
        from codex_wake.recurring_schedules import ScheduleStore
        from codex_wake.supervisor import enroll_root, poll_registered_root
        from codex_wake.supervisor_recovery import recovery_tick
        import sys
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory);root=base/'wake'
            config=build_supervisor_config(codex_wake_path=sys.executable,
                unit_dir=base/'units',log_path=base/'log',registry_dir=base/'registry',
                state_dir=base/'state/supervisor')
            now=[2000000000.0]
            clock=lambda: {'utc':{'lower':now[0],'upper':now[0],'status':'network','sources':['clock-a','clock-b']},'counter':None}
            request=dict(idempotency_key='public-chain',thread_id='11111111-1111-4111-8111-111111111111',
                prompt='Synthetic local monitor',session_mode='background',
                cadence=dict(kind='interval',seconds=43200,start_at='2033-05-18T03:33:20Z'),
                end=dict(kind='count',count=3),missed=dict(policy='latest',max_lateness_seconds=86400),
                overlap=dict(policy='queue',limit=2),delivery_window_seconds=3600)
            with (patch('codex_wake.measurements.utc_bounds',side_effect=lambda:(now[0],now[0])),
                  patch('codex_wake.native_clock.snapshot',side_effect=clock),
                  patch('codex_wake.sessions.observe',return_value={'complete':False,'sessions':[]})):
                store=ScheduleStore(root);registered=store.register(request,codex_path=sys.executable)
                registry=enroll_root(wake_root=root,registry_dir=config.registry_dir,root_id='fixture',
                    now=datetime.fromtimestamp(now[0],UTC))
                entry=json.loads(registry.read_text());manager=NativeServices()
                install_supervisor(config,manager)
                # The original failure: clean OS stop, not durable operator stop.
                # Upgrade writes definitions and preserves stopped process state.
                install_supervisor(config,manager,start=False)
                now[0]+=60
                self.assertEqual(store.read(registered['id'])['occurrences'],[])
                self.assertEqual(recovery_tick(config,runner=manager)['status'],'suspect')
                now[0]+=60
                self.assertEqual(recovery_tick(config,runner=manager)['status'],'recovering')
                self.assertIn(['systemctl','--user','restart',config.name],manager.calls)
                # Actual recovered poll code, no provider/model dispatch.
                result=poll_registered_root(config,entry,dispatch=False)
                self.assertTrue(result['ok'],result)
                first=store.read(registered['id'])['occurrences']
                self.assertEqual(len(first),1)
                now[0]+=60
                recovered=recovery_tick(config,runner=manager)
                self.assertEqual(recovered['status'],'healthy')
                self.assertEqual(recovered['attempts'],0)
                # Repeated poll retains the same stable occurrence; no catch-up chain.
                poll_registered_root(config,entry,dispatch=False)
                self.assertEqual(store.read(registered['id'])['occurrences'][0]['wake_id'],first[0]['wake_id'])

    def test_watchdog_restarts_only_root_with_recoverable_interrupted_poll(self):
        from datetime import UTC, datetime
        from unittest.mock import patch
        from codex_wake.recurring_schedules import ScheduleStore
        from codex_wake.supervisor import enroll_root, poll_registered_root
        from codex_wake.supervisor_recovery import recovery_tick
        from codex_wake.supervisor_scheduler import SupervisorScheduler, _key
        import sys

        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory);root=base/'wake'
            config=build_supervisor_config(codex_wake_path=sys.executable,
                unit_dir=base/'units',log_path=base/'log',registry_dir=base/'registry',
                state_dir=base/'state/supervisor')
            now=[2000000000.0]
            clock=lambda: {'utc':{'lower':now[0],'upper':now[0],'status':'network','sources':['clock-a','clock-b']},'counter':None}
            request=dict(idempotency_key='interrupted-chain',thread_id='11111111-1111-4111-8111-111111111111',
                prompt='Synthetic interrupted poll',session_mode='background',
                cadence=dict(kind='interval',seconds=43200,start_at='2033-05-18T03:33:20Z'),
                end=dict(kind='count',count=3),missed=dict(policy='latest',max_lateness_seconds=86400),
                overlap=dict(policy='queue',limit=2),delivery_window_seconds=3600)
            with (patch('codex_wake.measurements.utc_bounds',side_effect=lambda:(now[0],now[0])),
                  patch('codex_wake.native_clock.snapshot',side_effect=clock),
                  patch('codex_wake.sessions.observe',return_value={'complete':False,'sessions':[]})):
                store=ScheduleStore(root);registered=store.register(request,codex_path=sys.executable)
                registry=enroll_root(wake_root=root,registry_dir=config.registry_dir,root_id='fixture',
                    now=datetime.fromtimestamp(now[0],UTC))
                entry=json.loads(registry.read_text())
                self.assertTrue(poll_registered_root(config,entry,dispatch=False)['ok'])
                before=store.read(registered['id'])['occurrences']
                self.assertEqual(len(before),1)
                marker=root/'monitor-reconciliation.json'
                enroll_root(wake_root=root,registry_dir=config.registry_dir,root_id='alias',
                    now=datetime.fromtimestamp(now[0],UTC))
                task=dict(root_id='fixture',wake_root=str(root),token='interrupted-poll',recovery_schema=1,
                          reason='worker_exited_with_inflight_poll')
                manager=NativeServices()
                marker.write_text(json.dumps(dict(task,reason='manual')))
                now[0]+=60
                self.assertEqual(recovery_tick(config,runner=manager)['status'],'held')

                marker.write_text(json.dumps(task))
                pending=config.state_dir/'inflight'/(_key(str(root))+'.json')
                pending.parent.mkdir(parents=True,exist_ok=True)
                pending.write_text(json.dumps(dict(task,token='different-generation')))
                now[0]+=60
                blocked = recovery_tick(config, runner=manager)
                self.assertEqual(blocked['status'], 'held')
                self.assertEqual(blocked['held_roots'], [str(root)])
                self.assertEqual(manager.calls,[])
                pending.unlink()

                now[0]+=60
                self.assertEqual(recovery_tick(config,runner=manager)['status'],'suspect')
                now[0]+=60
                recovering = recovery_tick(config, runner=manager)
                self.assertEqual(recovering['status'], 'recovering')
                self.assertEqual(recovering['held_roots'], [])
                self.assertEqual(manager.calls,[['systemctl','--user','restart',config.name]])
                self.assertTrue(marker.exists())

                with SupervisorScheduler(config,dispatch=False):
                    self.assertFalse(marker.exists())
                    receipt=config.state_dir/'reconciled'/'interrupted-poll.json'
                    self.assertEqual(json.loads(receipt.read_text())['recovery'],'record_scoped')
                    self.assertTrue(poll_registered_root(config,entry,dispatch=False)['ok'])
                now[0]+=60
                self.assertEqual(recovery_tick(config,runner=manager)['status'],'healthy')
                original, = before
                recovered, = store.read(registered['id'])['occurrences']
                for field in ('id','wake_id','due_at','expires_at'):
                    self.assertEqual(recovered[field],original[field])
                from codex_wake.records import all_records
                self.assertEqual([item.record['id'] for item in all_records(root)], [original['wake_id']])

class UpgradeAcceptance(unittest.TestCase):
    def test_upgrade_verifier_rejects_active_process_without_progress(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from datetime import UTC, datetime
        from codex_wake.supervisor import enroll_root
        from codex_wake.recurring_schedules import ScheduleStore
        from codex_wake.supervisor_recovery import verify_recovery
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);root=base/'wake';config=SimpleNamespace(state_dir=base/'state/supervisor',registry_dir=base/'registry',name='fixture.service')
            enroll_root(wake_root=root,registry_dir=config.registry_dir,now=datetime(2020,1,1,tzinfo=UTC))
            spec=dict(idempotency_key='verify',thread_id='11111111-1111-4111-8111-111111111111',prompt='Check',session_mode='background',cadence=dict(kind='interval',seconds=60,start_at='2033-05-18T03:33:20Z'),end=dict(kind='count',count=2),missed=dict(policy='latest',max_lateness_seconds=86400),overlap=dict(policy='queue',limit=2),delivery_window_seconds=3600)
            ScheduleStore(root).save(dict(id='schedule_'+'1'*32,version=1,root=str(root),request=spec,state='enabled',occurrences=[]))
            with patch('codex_wake.measurements.utc_bounds',return_value=(2000000000,2000000000)):
                result=verify_recovery(config)
            self.assertFalse(result['ready'])
            self.assertEqual(result['reason'],'scheduler_progress_unverified')

class PublicUpgrade(unittest.TestCase):
    def test_upgrade_arms_watchdog_even_when_preexisting_process_is_inactive(self):
        from unittest.mock import patch
        from codex_wake.cli import run
        import contextlib,io,sys
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);manager=NativeServices()
            args=['--wake-root',str(base/'wake'),'supervisor','upgrade',
                  '--codex-wake-path',sys.executable,'--unit-dir',str(base/'units'),
                  '--state-dir',str(base/'state'),'--registry-dir',str(base/'registry'),
                  '--log-path',str(base/'log')]
            with patch('codex_wake.service.SubprocessRunner',return_value=manager),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(run(args),0)
                self.assertIn(['systemctl','--user','enable','--now','codex-wake-supervisor-watchdog.timer'],manager.calls)
                self.assertIn(['systemctl','--user','enable','codex-wake-supervisor.service'],manager.calls)
                self.assertIn(['systemctl','--user','restart','codex-wake-supervisor.service'],manager.calls)
                stop=args.copy();stop[stop.index('upgrade')]='stop';self.assertEqual(run(stop),0)
                manager.calls.clear();self.assertEqual(run(args),0)
            self.assertIn(['systemctl','--user','enable','--now','codex-wake-supervisor-watchdog.timer'],manager.calls)
            self.assertNotIn(['systemctl','--user','restart','codex-wake-supervisor.service'],manager.calls)

class IntentSafety(unittest.TestCase):
    def test_malformed_state_does_not_prevent_operator_process_stop(self):
        from codex_wake.records import WakeError
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory);config=build_supervisor_config(state_dir=base,validate_executable=False)
            (base/'recovery.json').write_text('{}');(base/'recovery.json').chmod(0o600)
            manager=NativeServices()
            with self.assertRaises(WakeError):stop_supervisor(config,manager)
            self.assertIn(['systemctl','--user','disable','--now',config.name],manager.calls)

    def test_stale_startup_activation_respects_persisted_stop(self):
        import contextlib
        import io
        import sys

        from codex_wake.cli import run
        from codex_wake.supervisor import enroll_root
        from codex_wake.supervisor_recovery import set_recovery_intent

        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root, registry, state = base / 'wake', base / 'registry', base / 'supervisor'
            enroll_root(wake_root=root, registry_dir=registry, root_id='fixture')
            config = build_supervisor_config(state_dir=state, validate_executable=False)
            set_recovery_intent(config, mode='stopped')
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(run(['--wake-root', str(root), 'supervisor', 'run', '--once',
                    '--registry-dir', str(registry), '--state-dir', str(state),
                    '--codex-wake-path', sys.executable]), 0)
            self.assertIn('explicit_stop', output.getvalue())
            self.assertFalse((base / 'monitors').exists())

    def test_maintenance_does_not_rearm_explicit_stop(self):
        from codex_wake.supervisor_recovery import set_recovery_intent,recovery_status
        from codex_wake.records import WakeError
        with tempfile.TemporaryDirectory() as directory:
            config=build_supervisor_config(state_dir=Path(directory),validate_executable=False)
            set_recovery_intent(config,mode='stopped')
            with self.assertRaises(WakeError):set_recovery_intent(config,mode='maintenance')
            self.assertEqual(recovery_status(config)['intent']['mode'],'stopped')
