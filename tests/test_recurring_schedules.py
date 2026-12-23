"""Durable schedule behavior through registration/inspection and polling."""
import contextlib
import io
import os
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from codex_wake.cli import run
from codex_wake.records import all_records

THREAD = '11111111-1111-4111-8111-111111111111'
def request(**changes):
    value = dict(idempotency_key='twice', thread_id=THREAD, prompt='Check status', session_mode='background',
        cadence=dict(kind='interval', seconds=43200, start_at='2033-05-18T03:33:20Z'),
        end=dict(kind='count', count=3), missed=dict(policy='latest', max_lateness_seconds=86400),
        overlap=dict(policy='queue', limit=2), delivery_window_seconds=3600)
    value.update(changes)
    return value

class RecurringSchedules(unittest.TestCase):
    def test_session_only_requires_one_current_identity_owner(self):
        from codex_wake.process import process_identity
        from codex_wake.records import WakeError
        from codex_wake.recurring_schedules import ScheduleStore

        pid = os.getpid()
        ticks = process_identity(pid)['start_time_ticks']
        client = dict(client_pid=pid, client_start_time_ticks=ticks, pane_id='%1', socket=None)
        row = dict(thread_id=THREAD, binding_status='identity_matched', attachments=[client])
        spec = request(session_mode='session_only')
        with tempfile.TemporaryDirectory() as directory, patch('codex_wake.sessions.observe') as observe:
            store = ScheduleStore(Path(directory))
            for complete, rows in [
                (False, [row]), (True, []), (True, [row, row]),
                (True, [row, dict(thread_id=None, binding_status='ambiguous', candidates=[THREAD, 'other'])]),
                (True, [dict(row, binding_status='candidate')]),
                (True, [dict(row, attachments=[client, client])]),
                (True, [dict(row, attachments=[dict(client, client_start_time_ticks=ticks + 1)])]),
            ]:
                observe.return_value = dict(complete=complete, sessions=rows)
                with self.assertRaisesRegex(WakeError, 'session_owner_unverified'):
                    store.register(spec, codex_path=sys.executable)
                self.assertEqual(list(store.records()), [])
            observe.return_value = dict(complete=True, sessions=[row])
            store.register(spec, codex_path=sys.executable)
            saved, = store.records()
            self.assertEqual(saved['target']['session_owner']['pid'], pid)

    def test_temporary_native_identity_loss_does_not_disarm_recurring_checks(self):
        from codex_wake.recurring_schedules import ScheduleStore, poll_schedules
        from codex_wake.records import replace_record
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            spec = root / 'request.json'
            spec.write_text(json.dumps(request(session_mode='reopen_live')))
            registered = self.cli(root, 'register', '--request', str(spec), '--codex-path', sys.executable)
            clock = {'utc': {'lower': 2000000000, 'upper': 2000000000,
                            'status': 'network', 'sources': ['a', 'b']}, 'counter': None}
            poll_schedules(root, clock)
            wake, = all_records(root)
            replace_record(root, wake, dict(wake.record,
                policy_outcome={'state': 'held', 'reason': 'wake_route_unavailable',
                                'routes': ['existing_tab:unsupported', 'new_tab:unsupported']},
                runtime_observation={'state': 'unavailable', 'reason': 'identity_unavailable',
                                     'capabilities': {}}))
            poll_schedules(root, clock)
            self.assertEqual(ScheduleStore(root).read(registered['id'])['state'], 'enabled',
                             'Temporary native loss permanently disarmed recurring checks')
            # A later slot is queued without duplicating the held wake.
            original_id = wake.record['id']
            clock['utc']['lower'] = clock['utc']['upper'] = 2000043200
            poll_schedules(root, clock)
            observed = ScheduleStore(root).read(registered['id'])
            self.assertEqual(observed['state'], 'enabled')
            self.assertEqual(len(observed['occurrences']), 2)
            self.assertEqual(observed['occurrences'][0]['wake_id'], original_id)
            self.assertEqual(observed['occurrences'][1]['state'], 'queued')
            self.assertEqual(len(all_records(root)), 1)
            # Mirror the monitor's expiry transition, then allow the later slot.
            wake, = all_records(root)
            replace_record(root, wake, dict(wake.record, status='expired'))
            poll_schedules(root, clock)
            observed = ScheduleStore(root).read(registered['id'])
            self.assertEqual(observed['occurrences'][0]['state'], 'expired')
            self.assertEqual(observed['occurrences'][1]['state'], 'pending')
            self.assertNotEqual(observed['occurrences'][1]['wake_id'], original_id)
            self.assertEqual(len(all_records(root)), 2)

    def cli(self, root, *args):
        out = io.StringIO()
        with patch("codex_wake.sessions.observe", return_value={"complete": False, "sessions": []}), contextlib.redirect_stdout(out):
            code = run(['--wake-root', str(root), 'schedules', *args])
        self.assertEqual(code, 0)
        return json.loads(out.getvalue())
    def test_cancelled_schedule_poll_does_not_scan_all_wakes_for_each_child(self):
        from codex_wake import daemon, records
        from codex_wake.recurring_schedules import ScheduleStore

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = ScheduleStore(root)
            occurrences = []
            for index, status in enumerate(('submitted', 'pending')):
                identifier = f'wake_intent_{index:032x}'
                records.write_record(root, dict(id=identifier, schema_version=8, status=status))
                occurrences.append(dict(wake_id=identifier, state=status))
            schedule_id = 'schedule_' + '0' * 32
            store.save(dict(id=schedule_id, version=1, root=str(root), request=request(),
                            state='cancelled', occurrences=occurrences))
            clock = {'utc': {'lower': 2000000000, 'upper': 2000000000,
                             'status': 'network', 'sources': ['a', 'b']}, 'counter': None}
            with (patch('codex_wake.native_clock.snapshot', return_value=clock),
                  patch.object(records, 'iter_records', wraps=records.iter_records) as scans,
                  patch.object(daemon, 'iter_records', scans)):
                daemon.poll_once(root, dispatch=False)
            self.assertEqual([item.record['status'] for item in all_records(root)],
                             ['submitted', 'cancelled'])
            self.assertEqual(store.read(schedule_id)['occurrences'][1]['state'], 'cancelled')
            self.assertLessEqual(scans.call_count, 2)
            persisted = store.path(schedule_id).stat()
            with patch('codex_wake.native_clock.snapshot', return_value=clock):
                daemon.poll_once(root, dispatch=False)
            self.assertEqual(store.path(schedule_id).stat().st_ino, persisted.st_ino)

    def test_cancelled_schedule_remains_pollable_after_child_is_archived(self):
        from codex_wake.daemon import poll_once
        from codex_wake.records import archive_record

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            spec = root / 'request.json'
            spec.write_text(json.dumps(request()))
            schedule = self.cli(root, 'register', '--request', str(spec), '--codex-path', sys.executable)
            clock = {'utc': {'lower': 2000000000, 'upper': 2000000000,
                             'status': 'network', 'sources': ['a', 'b']}, 'counter': None}
            with patch('codex_wake.native_clock.snapshot', return_value=clock):
                poll_once(root, dispatch=False)
                cancelled = self.cli(root, 'cancel', schedule['id'], '--expected-revision', '1')
                archived = archive_record(root, cancelled['occurrences'][0]['wake_id'])
                original = archived.read_bytes()
                poll_once(root, dispatch=False)

            self.assertEqual(archived.read_bytes(), original)
            shown = self.cli(root, 'show', schedule['id'])
            self.assertEqual(shown['state'], 'cancelled')
            self.assertEqual(shown['occurrences'][0]['state'], 'cancelled')

    def test_live_schedule_is_not_armed_without_missing_tab_restoration(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            spec = root / 'request.json'
            spec.write_text(json.dumps(request(session_mode='reopen_live')))
            reader = type('Reader', (), dict(schema_versions=[8]))()
            health = dict(mode='loop', reader_capabilities=['recurring_schedules_v1', 'wake_session_modes_v1'])
            with patch('codex_wake.signal_records.probe_managed_reader_capability', return_value=reader), patch('codex_wake.monitor.read_monitor_health', return_value=health):
                receipt = self.cli(root, 'register', '--request', str(spec), '--codex-path', sys.executable)
                self.assertTrue(receipt['monitor']['ready'])
                self.assertFalse(receipt['armed'])
                self.assertEqual(receipt['restoration']['reason'], 'live_restore_configuration_required')
                self.assertEqual(receipt['scheduling_status'], 'held_restoration')

    def test_interval_occurrences_survive_restart_without_rearming_or_duplicate(self):
        from codex_wake.daemon import poll_once
        from codex_wake.wake_live_restore import LiveWakeRestorer

        with tempfile.TemporaryDirectory() as d:
            root=Path(d); spec=root/'request.json'; spec.write_text(json.dumps(request()))
            registered=self.cli(root, 'register', '--request', str(spec), '--codex-path', sys.executable)
            self.assertEqual(registered['session_mode'], 'background')
            self.assertFalse(registered['armed'])
            from codex_wake.recurring_schedules import poll_schedules
            clock={'utc': {'lower':2000000000,'upper':2000000000,'status':'network','sources':['clock-a','clock-b']}, 'counter':None}
            with (patch('codex_wake.native_clock.snapshot', return_value=clock),
                  patch.object(LiveWakeRestorer, 'inspect', autospec=True,
                               side_effect=LiveWakeRestorer.inspect) as inspect_restoration):
                poll_once(root, dispatch=False)
                inspect_restoration.assert_not_called()
                first = self.cli(root, 'show', registered['id'])
                inspect_restoration.assert_called_once()
            self.assertEqual(first['restoration'], {'status': 'not_required'})
            self.assertIn('delivery', first)
            self.assertIn('monitor', first)
            self.assertEqual(len(first['occurrences']),1)
            self.assertEqual(first['occurrences'][0]['due_at'],'2033-05-18T03:33:20Z')
            poll_schedules(root, clock, include_receipts=False)
            self.assertEqual(len(all_records(root)),1)
            after_restart, = self.cli(root, 'show', registered['id'])['occurrences']
            self.assertEqual(after_restart['wake_id'], first['occurrences'][0]['wake_id'])
            self.assertEqual(after_restart['due_at'], first['occurrences'][0]['due_at'])
            self.assertEqual(after_restart['state'], 'firing')
            poll_schedules(root, {'utc':dict(clock['utc'],lower=2000043200,upper=2000043200),'counter':None}, include_receipts=False)
            self.assertEqual(len(self.cli(root,'show',registered['id'])['occurrences']),2)
    def test_interrupted_legacy_background_occurrence_keeps_its_original_child(self):
        from codex_wake.native_intents import retain
        from codex_wake.recurring_schedules import poll_schedules

        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            root=base/'wake'
            root.mkdir()
            monitor_cwd=base/'old-monitor'
            monitor_cwd.mkdir()
            spec=root/'request.json'
            spec.write_text(json.dumps(request()))
            registered=self.cli(root,'register','--request',str(spec),'--codex-path',sys.executable)
            clock={'utc': {'lower':2000000000,'upper':2000000000,'status':'network','sources':['a','b']},'counter':None}

            def interrupted_legacy_retain(args,root,**kwargs):
                args._registration_cwd=monitor_cwd
                retain(args,root)
                raise SystemExit

            with patch('codex_wake.native_intents.retain',side_effect=interrupted_legacy_retain):
                with self.assertRaises(SystemExit):
                    poll_schedules(root,clock,include_receipts=False)
            original,=all_records(root)
            pending,=self.cli(root,'show',registered['id'])['occurrences']
            self.assertNotIn('wake_id',pending)
            self.assertEqual(original.record['cwd'],str(monitor_cwd))
            original_bytes=original.path.read_bytes()

            poll_schedules(root,clock,include_receipts=False)
            recovered,=self.cli(root,'show',registered['id'])['occurrences']
            self.assertEqual(recovered['wake_id'],original.record['id'])
            self.assertEqual(recovered['expires_at'],pending['expires_at'])
            child,=all_records(root)
            self.assertEqual(child.path.read_bytes(),original_bytes)

    def test_unconfirmed_submission_does_not_block_an_independent_schedule_after_restart(self):
        from codex_wake.recurring_schedules import poll_schedules
        from codex_wake.records import replace_record

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            spec = root / 'request.json'
            clock = {'utc': {'lower': 2000000000, 'upper': 2000000000,
                             'status': 'network', 'sources': ['clock-a', 'clock-b']}, 'counter': None}
            spec.write_text(json.dumps(request()))
            first = self.cli(root, 'register', '--request', str(spec), '--codex-path', sys.executable)
            poll_schedules(root, clock, include_receipts=False)
            wake, = all_records(root)
            replace_record(root, wake, dict(wake.record, status='firing',
                native_delivery={'state': 'uncertain'},
                runtime_observation={'state': 'unavailable', 'reason': 'attachment_lost'}))

            spec.write_text(json.dumps(request(idempotency_key='independent')))
            second = self.cli(root, 'register', '--request', str(spec), '--codex-path', sys.executable)
            with patch('codex_wake.recurring_schedules.scheduler_generation', return_value={'pid': 1}):
                poll_schedules(root, clock, include_receipts=False)
                poll_schedules(root, clock, include_receipts=False)

            first_now = self.cli(root, 'show', first['id'])
            self.assertEqual(first_now['state'], 'enabled')
            self.assertEqual(first_now['occurrences'][0]['reconciliation_reason'], 'delivery_outcome_unknown')
            self.assertEqual(first_now['occurrences'][0]['wake_id'], wake.record['id'])
            self.assertEqual(first_now['delivery']['uncertain_occurrences'][0]['reconciliation'],
                {'reason': 'delivery_outcome_unknown', 'command': ['native', 'reconcile', wake.record['id']]})
            self.assertEqual(self.cli(root, 'show', second['id'])['occurrences'][0]['state'], 'pending')
            self.assertEqual(len(all_records(root)), 2)
            second_wake = next(item for item in all_records(root) if item.record['id'] != wake.record['id'])
            replace_record(root, second_wake, dict(second_wake.record,
                policy_outcome={'state': 'held', 'reason': 'bounded_native_backend_not_qualified'},
                runtime_observation={'state': 'ready', 'reason': 'recipient_idle'},
                next_attempt_at='2033-05-18T03:33:50Z'))
            shown = self.cli(root, 'show', second['id'])
            self.assertEqual(shown['delivery']['held_occurrences'][0]['reason'],
                             'bounded_native_backend_not_qualified')
            self.assertEqual(shown['delivery']['held_occurrences'][0]['recipient_state'], 'ready')
            self.assertEqual(shown['delivery']['held_occurrences'][0]['next_check_at'],
                             '2033-05-18T03:33:50Z')


    def test_missing_explicit_mode_rejected_without_creating_schedule(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); spec=root/'request.json'; value=request();value.pop('session_mode');spec.write_text(json.dumps(value))
            from codex_wake.records import WakeError
            with self.assertRaisesRegex(WakeError,'session_mode'):
                self.cli(root,'register','--request',str(spec),'--codex-path',sys.executable)
    def test_downtime_counts_misses_and_latest_keeps_original_deadline(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); spec=root/'request.json'
            spec.write_text(json.dumps(request(delivery_window_seconds=172800, missed=dict(policy='latest',max_lateness_seconds=172800))))
            registered=self.cli(root,'register','--request',str(spec),'--codex-path',sys.executable)
            from codex_wake.recurring_schedules import poll_schedules
            clock={'utc':{'lower':2000086400,'upper':2000086400,'status':'network','sources':['a','b']},'counter':None}
            poll_schedules(root,clock)
            value=self.cli(root,'show',registered['id'])
            self.assertEqual([x['state'] for x in value['occurrences']],['coalesced','coalesced','pending'])
            self.assertEqual(value['next_index'],3)
            self.assertEqual(len(all_records(root)),1)
            self.assertEqual(value['occurrences'][-1]['due_at'],'2033-05-19T03:33:20Z')
    def test_daemon_registers_due_occurrence_and_cancel_preserves_history(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); spec=root/'request.json'; spec.write_text(json.dumps(request()))
            registered=self.cli(root,'register','--request',str(spec),'--codex-path',sys.executable)
            from codex_wake.daemon import poll_once
            clock={'utc':{'lower':2000000000,'upper':2000000000,'status':'network','sources':['a','b']},'counter':None}
            with patch('codex_wake.native_clock.snapshot',return_value=clock):
                poll_once(root,dispatch=False)
            self.assertEqual(len(all_records(root)),1)
            value=request();value['cadence']['seconds']=86400;spec.write_text(json.dumps(value))
            changed=self.cli(root,'revise',registered['id'],'--request',str(spec),'--expected-revision','1','--codex-path',sys.executable)
            self.assertEqual(changed['revision'],2)
            self.assertEqual(changed['occurrences'][0]['due_at'],'2033-05-18T03:33:20Z')
            cancelled=self.cli(root,'cancel',registered['id'],'--expected-revision','2')
            self.assertEqual(cancelled['state'],'cancelled')
            self.assertEqual(all_records(root)[0].record['status'],'cancelled')
            with patch('codex_wake.native_clock.snapshot',return_value=clock):
                poll_once(root,dispatch=False)
            self.assertEqual(len(all_records(root)),1)
    def test_native_mcp_schedule_tools_bind_exact_caller_and_hide_peer(self):
        from codex_wake.mcp_server import CommandRunner
        with tempfile.TemporaryDirectory() as d:
            runner=CommandRunner(wake_root=Path(d))
            meta=dict(threadId=THREAD,sessionId=THREAD,callId='schedule',**{'x-codex-turn-metadata':dict(thread_id=THREAD,session_id=THREAD,turn_id='test-turn')})
            with patch('codex_wake.app_server.resolve_codex_cmd',return_value=sys.executable), patch('codex_wake.sessions.observe',return_value={'complete':False,'sessions':[]}):
                value,failed=runner.call('wake_wakes_schedules_register',dict(caller_thread_id=THREAD,request=request()),native_context=meta)
            self.assertFalse(failed,value)
            self.assertFalse(value['armed'])
            other='22222222-2222-4222-8222-222222222222'
            othermeta=dict(threadId=other,sessionId=other,callId='peer',**{'x-codex-turn-metadata':dict(thread_id=other,session_id=other,turn_id='test-turn')})
            denied,failed=runner.call('wake_wakes_schedules_show',dict(caller_thread_id=other,schedule_id=value['id']),native_context=othermeta)
            self.assertTrue(failed,denied)
    def test_large_prompt_backlog_remains_inspectable_without_copying_prompt_per_occurrence(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); spec=root/'request.json'
            value=request(prompt='x'*32000,cadence=dict(kind='interval',seconds=1,start_at='2033-05-18T03:33:20Z'),end=dict(kind='count',count=130),missed=dict(policy='latest',max_lateness_seconds=600),delivery_window_seconds=600)
            spec.write_text(json.dumps(value))
            registered=self.cli(root,'register','--request',str(spec),'--codex-path',sys.executable)
            from codex_wake.recurring_schedules import poll_schedules
            poll_schedules(root,{'utc':{'lower':2000000129,'upper':2000000129,'status':'network','sources':['a','b']},'counter':None})
            saved=self.cli(root,'show',registered['id'])
            self.assertEqual(len(saved['occurrences']),130)
            self.assertEqual(saved['request']['prompt'],'x'*32000)
    def test_ordinary_poll_jitter_does_not_turn_skip_policy_into_skip_every_check(self):
        from codex_wake.recurring_schedules import poll_schedules
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); spec=root/'request.json';value=request(cadence=dict(kind='interval',seconds=60,start_at='2033-05-18T03:34:20Z'),missed=dict(policy='skip',max_lateness_seconds=300));spec.write_text(json.dumps(value))
            saved=self.cli(root,'register','--request',str(spec),'--codex-path',sys.executable)
            def clock(now):return {'utc':{'lower':now,'upper':now,'status':'network','sources':['a','b']},'counter':None}
            poll_schedules(root,clock(2000000000))
            poll_schedules(root,clock(2000000060.1))
            self.assertEqual(self.cli(root,'show',saved['id'])['occurrences'][0]['state'],'pending')
    def test_missed_latest_does_not_coalesce_an_on_time_overlap_queue(self):
        from codex_wake.recurring_schedules import poll_schedules
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);spec=root/'request.json';spec.write_text(json.dumps(request(cadence=dict(kind='interval',seconds=60,start_at='2033-05-18T03:33:20Z'),end=dict(kind='count',count=4),missed=dict(policy='latest',max_lateness_seconds=600),delivery_window_seconds=600)))
            saved=self.cli(root,'register','--request',str(spec),'--codex-path',sys.executable)
            for now in (2000000000,2000000060,2000000120):
                poll_schedules(root,{'utc':{'lower':now,'upper':now,'status':'network','sources':['a','b']},'counter':None})
            self.assertEqual([x['state'] for x in self.cli(root,'show',saved['id'])['occurrences']],['pending','queued','queued'])
    def test_revising_to_old_one_second_cadence_is_bounded(self):
        import subprocess
        from codex_wake.recurring_schedules import poll_schedules
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);spec=root/'request.json';spec.write_text(json.dumps(request()))
            saved=self.cli(root,'register','--request',str(spec),'--codex-path',sys.executable)
            poll_schedules(root,{'utc':{'lower':2000000000,'upper':2000000000,'status':'network','sources':['a','b']},'counter':None})
            value=request(cadence=dict(kind='interval',seconds=1,start_at='2000-01-01T00:00:00Z'));spec.write_text(json.dumps(value))
            import os
            env=dict(os.environ)
            for key in ('HOME','CODEX_HOME','XDG_CONFIG_HOME','XDG_STATE_HOME','XDG_RUNTIME_DIR'):
                directory=root/key.lower();directory.mkdir();env[key]=str(directory)
            env.pop('TMUX',None);env.pop('CODEX_THREAD_ID',None)
            result=subprocess.run([sys.executable,'-m','codex_wake','--wake-root',str(root),'schedules','revise',saved['id'],'--request',str(spec),'--expected-revision','1','--codex-path',sys.executable],env=env,capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout)['next_due_at'],'2033-05-18T03:33:21Z')
    def test_confirmed_monitor_restart_applies_skip_to_a_missed_occurrence(self):
        from codex_wake.recurring_schedules import poll_schedules
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);spec=root/'request.json';spec.write_text(json.dumps(request(cadence=dict(kind='interval',seconds=60,start_at='2033-05-18T03:34:20Z'),missed=dict(policy='skip',max_lateness_seconds=300))))
            saved=self.cli(root,'register','--request',str(spec),'--codex-path',sys.executable)
            def clock(now):return {'utc':{'lower':now,'upper':now,'status':'network','sources':['a','b']},'counter':None}
            poll_schedules(root,clock(2000000000))
            with patch('codex_wake.process.process_identity',return_value={'boot_id':'new-monitor-boot','start_time_ticks':123}):
                poll_schedules(root,clock(2000000061))
            self.assertEqual(self.cli(root,'show',saved['id'])['occurrences'][0]['state'],'skipped')

class RecurringAttention(unittest.TestCase):
    def test_taskless_schedule_publishes_attention_notice(self):
        observed = self.poll_after_route_hold('restoration_configuration_missing')
        self.assertEqual(observed['state'], 'attention')
        occurrence, = observed['occurrences']
        self.assertIn('attention_id', occurrence, occurrence)

    def test_transient_route_hold_leaves_recurrence_enabled(self):
        for reason in ('recipient_ownership_unknown', 'mode_route_not_selected', 'identity_unavailable'):
            with self.subTest(reason=reason):
                observed = self.poll_after_route_hold(reason)
                self.assertEqual(observed['state'], 'enabled')
                occurrence, = observed['occurrences']
                self.assertEqual(occurrence['state'], 'pending')
                self.assertNotIn('attention_id', occurrence)

    def test_background_observation_outage_leaves_recurrence_enabled(self):
        routes = ['existing_tab:unsupported', 'background:runtime_observation_unavailable']
        observed = self.poll_after_route_hold(
            'runtime_observation_unavailable', routes=routes, background_supported=True)
        self.assertEqual(observed['state'], 'enabled')
        occurrence, = observed['occurrences']
        self.assertEqual(occurrence['state'], 'pending')
        self.assertNotIn('attention_id', occurrence)

        observed = self.poll_after_route_hold(
            'runtime_observation_unavailable',
            routes=['existing_tab:permission_deny', routes[1]], background_supported=True)
        self.assertEqual(observed['state'], 'attention')

    def test_permission_denial_preserves_attention_on_mixed_route_hold(self):
        for reason in ('mode_route_not_selected', 'identity_unavailable'):
            with self.subTest(reason=reason):
                observed = self.poll_after_route_hold(
                    reason, routes=['existing_tab:permission_deny', 'background:unsupported'])
                self.assertEqual(observed['state'], 'attention')
                self.assertIn('attention_id', observed['occurrences'][0])

    def test_identity_outage_without_route_evidence_preserves_attention(self):
        observed = self.poll_after_route_hold('identity_unavailable', routes=[])
        self.assertEqual(observed['state'], 'attention')

    def test_explicit_revision_does_not_relatch_previous_configuration_failure(self):
        observed = self.poll_after_route_hold('live_restore_account_home_changed', revise=True)
        self.assertEqual(observed['state'], 'enabled')
        self.assertEqual(observed['revision'], 2)
        self.assertEqual(len(observed['occurrences']), 1)
        self.assertEqual(observed['occurrences'][0]['revision'], 1)

    def poll_after_route_hold(self, reason, *, routes=None, background_supported=False, revise=False):
        from codex_wake.recurring_schedules import ScheduleStore, poll_schedules
        from codex_wake.records import replace_record
        from codex_wake.session_permissions import PermissionStore, Principal

        with tempfile.TemporaryDirectory() as directory, patch(
                'codex_wake.sessions.observe', return_value={'complete': False, 'sessions': []}):
            root = Path(directory)
            PermissionStore(root).configure({'version': 1, 'global': {'actions': {'attention.request': 'allow'}}},
                                            Principal('operator', 'operator'), expected_revision=0)
            clock = {'utc': {'lower': 2000000000, 'upper': 2000000000,
                             'status': 'network', 'sources': ['a', 'b']}, 'counter': None}
            store = ScheduleStore(root)
            registered = store.register(request(), codex_path=sys.executable, principal=Principal(THREAD))
            poll_schedules(root, clock)
            wake, = all_records(root)
            replace_record(root, wake, dict(wake.record,
                policy_outcome={'state': 'held', 'reason': 'wake_route_unavailable',
                                'routes': routes if routes is not None else ['existing_tab:unsupported', 'background:unsupported']},
                runtime_observation={'state': 'unavailable', 'reason': reason,
                                     'capabilities': {'wake.background': {
                                         'state': 'supported' if background_supported else 'unsupported'}}}))
            self.assertEqual(poll_schedules(root, clock, include_receipts=False), [])
            if revise:
                store.revise(registered['id'], request(), 1, codex_path=sys.executable,
                             principal=Principal(THREAD))
                poll_schedules(root, clock, include_receipts=False)
            return store.read(registered['id'])
