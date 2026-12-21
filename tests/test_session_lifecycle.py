from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
from codex_wake.cli import run
# Load the launch owner before patching process evidence in resume fixtures.
from codex_wake import session_launches  # noqa: F401


class SessionLifecycleTests(unittest.TestCase):
    def test_open_requires_explicit_new_or_resume_before_creating_a_tab(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch('subprocess.run') as subprocess:
                with self.assertRaises(SystemExit) as error:
                    run(['sessions', 'open', '--name', 'worker', '--cwd', tmp])
                self.assertEqual(error.exception.code, 2)
                subprocess.assert_not_called()

    def test_resume_reuses_verified_process_and_refreshes_managed_identity(self):
        from codex_wake.a2a_identity import RuntimeIdentity
        from codex_wake.managed_inventory import ManagedInventory, Observation
        from codex_wake.sessions import build_snapshot
        from test_session_bindings import A, B, pane

        endpoint = 'unix:///private/native.sock'
        metadata = {'codexHome': '/private/codex'}
        thread = dict(id=A, name='Shared', cwd='/work', modelProvider='openai', status={'type': 'idle'})
        other = dict(thread, id=B)
        identity = RuntimeIdentity.from_metadata(thread, metadata)
        sources = dict(app_server=dict(availability='available', home=metadata['codexHome'],
                                       endpoint=endpoint), tmux=dict(availability='available'))
        moved = dict(pane('Shared | ' + A, '%7', 456), window_id='@4', client_start_time_ticks=900)
        neighbor = dict(pane('Shared | ' + B, '%1', 789), client_start_time_ticks=901)
        snapshot = build_snapshot([thread, other], [moved, neighbor], sources)
        args = SimpleNamespace(resume=A, new=False, extra_attachment=False,
                               tmux_socket='/private/tmux.sock', app_server=endpoint, timeout=10,
                               codex_path='codex', tmux_session='work', name='Shared', cwd=None)

        class Reader:
            server_metadata = metadata

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def read_thread(self, identifier):
                self.assert_id(identifier)
                return thread

            @staticmethod
            def assert_id(identifier):
                if identifier != A:
                    raise AssertionError('resume selected a neighboring conversation')

        with tempfile.TemporaryDirectory() as tmp:
            clock = dict(reason='authenticated_utc',
                         valid_for_ns=1_000_000_000, utc=dict(status='network', lower=100.0, upper=100.0),
                         counter=dict(epoch='c357309d-c209-4467-b757-e1488e6b1aaa',
                                      counter=1000, frequency=1000, rate_ppm=0))
            self.enterContext(patch('codex_wake.measurements.snapshot', return_value=clock))
            prior = Observation('codex', identity.namespace, A, '/work', 'ready',
                                clock['utc']['upper'], 'native_metadata',
                                dict(pid=123, start_ticks=500, boot_id='fixture'),
                                [dict(pane_id='%1', window_id='@1')], {'inspect': 'supported'},
                                profile='operator-selected', clock_observation=clock)
            agent_id = ManagedInventory(tmp).enroll(prior)['agent']['managed_agent_id']
            with patch('codex_wake.shared_app_server.SharedAppServerReader', return_value=Reader()), patch(
                    'codex_wake.session_lifecycle.observe', return_value=snapshot), patch(
                    'codex_wake.sessions.observe', return_value=snapshot) as observed, patch(
                    'codex_wake.sessions.revalidate_attachment', return_value=True), patch(
                    'codex_wake.process.codex_client_scope', return_value=True), patch(
                    'codex_wake.process.process_identity',
                    side_effect=lambda pid: {'boot_id': 'fixture', 'start_time_ticks': 900}
                    if pid == 456 else None) as process, patch(
                    'codex_wake.process.process_exists', return_value=False), patch(
                    'codex_wake.session_lifecycle.tmux_command') as command:
                from codex_wake.session_lifecycle import open_session
                self.assertEqual(open_session(args, tmp)['action'], 'reused')
                first = ManagedInventory(tmp).inspect(agent_id)['agent']
                self.assertEqual(first['attachments'][0]['pane_id'], '%7')
                self.assertEqual(first['process']['pid'], 456)
                self.assertFalse(first['grants_operations'])
                self.assertEqual(first['profile'], 'operator-selected')
                self.assertEqual(open_session(args, tmp)['action'], 'reused')
                current = ManagedInventory(tmp).inspect(agent_id)['agent']
                self.assertEqual(current['history'], first['history'])

                from codex_wake.managed_inventory import InventoryError
                raced = build_snapshot([thread, other], [neighbor], sources)
                observed.return_value = raced
                process.side_effect = None
                process.return_value = None
                with self.assertRaises(InventoryError) as error:
                    open_session(args, tmp)
                self.assertEqual(error.exception.code, 'attachment_identity_unqualified')
                observed.return_value = snapshot
                process.side_effect = lambda pid: {'boot_id': 'fixture', 'start_time_ticks': 900} if pid == 456 else None
                inventory = ManagedInventory(tmp)
                inventory.set_enrollment(agent_id, enabled=False)
                suppressed = inventory.inspect(agent_id)['agent']
                for _ in range(2):
                    result = open_session(args, tmp)
                    self.assertEqual(result['managed_attachment']['status'], 'suppressed')
                self.assertEqual(ManagedInventory(tmp).inspect(agent_id)['agent'], suppressed)
                command.assert_not_called()

    def test_close_refuses_split_tab_without_killing_any_pane(self):
        from codex_wake.records import WakeError
        with tempfile.TemporaryDirectory() as tmp:
            row = {'thread_id': '01a123a8-5782-7d43-a214-55b293bbd65f',
                   'cwd': tmp, 'runtime_state': 'idle',
                   'attachments': [{'pane_id': '%4', 'window_id': '@3'}]}
            with patch('codex_wake.session_lifecycle.observe', return_value={'complete': True}), patch(
                    'codex_wake.session_lifecycle.resolve', return_value=row), patch(
                    'codex_wake.session_lifecycle.revalidate_attachment', return_value=True), patch(
                    'codex_wake.supervisor.default_registry_dir', return_value=Path(tmp)/'registry'), patch(
                    'codex_wake.session_lifecycle.tmux_command', return_value='%4\n%5') as command:
                with self.assertRaisesRegex(WakeError, 'multiple panes'):
                    run(['--wake-root', tmp, 'sessions', 'close', 'window:@3', '--force'])
            self.assertFalse(any('kill-pane' in call.args or 'kill-window' in call.args
                                 for call in command.call_args_list))

    def test_ambiguous_close_returns_existing_selection_error_contract(self):
        from codex_wake.sessions import SelectionError
        from contextlib import redirect_stdout
        from io import StringIO
        output = StringIO()
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(output), patch(
                'codex_wake.session_lifecycle.observe', return_value={'complete': True}), patch(
                'codex_wake.session_lifecycle.resolve',
                side_effect=SelectionError(4, 'selector matches multiple panes or windows', 'window:@3')):
            self.assertEqual(run(['--wake-root', tmp, 'sessions', 'close', 'window:@3', '--json']), 4)
        self.assertIn('selector matches multiple panes', output.getvalue())

    def test_unreadable_pending_work_prevents_ordinary_close(self):
        from codex_wake.records import WakeError
        with tempfile.TemporaryDirectory() as tmp:
            pending = Path(tmp)/'pending'
            pending.mkdir()
            (pending/'damaged.json').write_text('{"target":"invalid","status":"pending","id":"damaged"}')
            row = {'thread_id': '01a123a8-5782-7d43-a214-55b293bbd65f', 'cwd': tmp,
                   'runtime_state': 'idle', 'attachments': [{'pane_id': '%4', 'window_id': '@3'}]}
            with patch('codex_wake.session_lifecycle.observe', return_value={'complete': True}), patch(
                    'codex_wake.session_lifecycle.resolve', return_value=row), patch(
                    'codex_wake.session_lifecycle.revalidate_attachment', return_value=True), patch(
                    'codex_wake.supervisor.default_registry_dir', return_value=Path(tmp)/'registry'), patch(
                    'codex_wake.session_lifecycle.tmux_command', return_value='%4'):
                with self.assertRaisesRegex(WakeError, 'pending wakes'):
                    run(['--wake-root', tmp, 'sessions', 'close', 'window:@3'])

    def test_unpublished_signal_registration_prevents_ordinary_close(self):
        from dataclasses import replace
        from codex_wake.records import WakeError
        from codex_wake.signal_store import SQLiteSignalModule
        from codex_wake.signal_records import signal_journal_path
        from codex_wake.event_wake import EventWake
        from codex_wake.signals import Resume
        from tests.test_signals import make_adapter, make_intent, NOW
        thread = '01a123a8-5782-7d43-a214-55b293bbd65f'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            module = SQLiteSignalModule(signal_journal_path(root))
            intent = replace(make_intent(), resume=Resume('follow up', root,
                             {'transport': 'native', 'thread_id': thread}))
            EventWake(module, adapters=(make_adapter(),), clock=lambda: NOW,
                      id_factory=lambda: 'wake_unpublished').register(intent, idempotency_key='pending-close')
            self.assertFalse((root/'pending'/'wake_unpublished.json').exists())
            row = {'thread_id': thread, 'cwd': tmp, 'runtime_state': 'idle',
                   'attachments': [{'pane_id': '%4', 'window_id': '@3'}]}
            with patch('codex_wake.session_lifecycle.observe', return_value={'complete': True}), patch(
                    'codex_wake.session_lifecycle.resolve', return_value=row), patch(
                    'codex_wake.session_lifecycle.revalidate_attachment', return_value=True), patch(
                    'codex_wake.supervisor.default_registry_dir', return_value=root/'registry'), patch(
                    'codex_wake.session_lifecycle.tmux_command', return_value='%4'):
                with self.assertRaisesRegex(WakeError, 'pending wakes'):
                    run(['--wake-root', tmp, 'sessions', 'close', 'window:@3'])

    def test_other_pane_unpublished_tmux_wake_does_not_block_this_close(self):
        from dataclasses import replace
        from codex_wake.signal_store import SQLiteSignalModule
        from codex_wake.signal_records import signal_journal_path
        from codex_wake.event_wake import EventWake
        from codex_wake.signals import Resume
        from tests.test_signals import make_adapter, make_intent, NOW
        for target_pane,target_socket,allowed in (('%28','/tmp/fixture.sock',True),('%18','/tmp/fixture.sock',False),('%28','relative.sock',False),('%28','/tmp/unknown.sock',False)):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                target={'transport':'tmux','pane':target_pane,'tmux_socket':target_socket}
                intent=replace(make_intent(),resume=Resume('follow up',root,target))
                EventWake(SQLiteSignalModule(signal_journal_path(root)),adapters=(make_adapter(),),clock=lambda:NOW,
                          id_factory=lambda:'wake_other_pane').register(intent,idempotency_key='other-pane')
                row=dict(thread_id='01a123a8-5782-7d43-a214-55b293bbd65f',cwd=tmp,runtime_state='idle',
                         attachments=[dict(pane_id='%18',window_id='@18',socket='/tmp/fixture.sock')])
                with patch('codex_wake.session_lifecycle.observe',return_value={'complete':True}),patch(
                        'codex_wake.session_lifecycle.resolve',return_value=row),patch(
                        'codex_wake.session_lifecycle.revalidate_attachment',return_value=True),patch(
                        'codex_wake.supervisor.default_registry_dir',return_value=root/'registry'),patch(
                        'codex_wake.session_lifecycle.tmux_command',return_value='%18') as command:
                    if allowed:
                        self.assertEqual(run(['--wake-root',tmp,'sessions','close','window:@18']),0)
                    else:
                        from codex_wake.records import WakeError
                        with self.assertRaisesRegex(WakeError,'pending wakes'):
                            run(['--wake-root',tmp,'sessions','close','window:@18'])
                self.assertEqual(any('kill-pane' in call.args for call in command.call_args_list),allowed)

    def test_pending_mailbox_work_prevents_ordinary_close(self):
        from codex_wake.records import WakeError
        from tests.test_a2a_mailbox import MailboxTests
        fixture = MailboxTests()
        fixture.setUp()
        try:
            fixture.send()
            row = {'thread_id': 'recipient', 'cwd': str(fixture.repo), 'runtime_state': 'idle',
                   'attachments': [{'pane_id': '%4', 'window_id': '@3'}]}
            with patch('codex_wake.session_lifecycle.observe', return_value={'complete': True}), patch(
                    'codex_wake.session_lifecycle.resolve', return_value=row), patch(
                    'codex_wake.session_lifecycle.revalidate_attachment', return_value=True), patch(
                    'codex_wake.supervisor.default_registry_dir', return_value=fixture.repo/'registry'), patch(
                    'codex_wake.a2a_bus.default_bus_root', return_value=fixture.bus.root), patch(
                    'codex_wake.session_lifecycle.tmux_command', return_value='%4'):
                with self.assertRaisesRegex(WakeError, 'pending'):
                    run(['--wake-root', str(fixture.repo), 'sessions', 'close', 'window:@3'])
        finally:
            fixture.doCleanups()

    def test_terminal_mailbox_receipts_allow_ordinary_idle_tab_close(self):
        import json
        from contextlib import redirect_stdout
        from io import StringIO
        from tests.test_a2a_mailbox import MailboxTests
        fixture = MailboxTests()
        fixture.setUp()
        try:
            identifier = fixture.send(delivery='inbox')['message']['message_id']
            fixture.mailbox.read(fixture.recipient, identifier)
            fixture.mailbox.ack(fixture.recipient, identifier, outcome='accepted')
            fixture.mailbox.ack(fixture.recipient, identifier, outcome='completed')
            from codex_wake.a2a_scheduler import MailScheduler
            deferred = fixture.send('held-control')['message']['message_id']
            fixture.bus.set_paused(False, fixture.operator)
            scheduler = MailScheduler(fixture.mailbox, fixture.operator)
            lease = scheduler.acquire()
            scheduler.defer(lease, scheduler.jobs(lease)[0]['job_id'], 'offline')
            fixture.mailbox.cancel(fixture.sender, deferred)
            self.assertEqual(fixture.mailbox.pending_thread_work('recipient'), [])
            row = {'thread_id': 'recipient', 'cwd': str(fixture.repo), 'runtime_state': 'idle',
                   'attachments': [{'pane_id': '%4', 'window_id': '@3'}]}
            output = StringIO()
            with redirect_stdout(output), patch(
                    'codex_wake.session_lifecycle.observe', return_value={'complete': True}), patch(
                    'codex_wake.session_lifecycle.resolve', return_value=row), patch(
                    'codex_wake.session_lifecycle.revalidate_attachment', return_value=True), patch(
                    'codex_wake.supervisor.default_registry_dir', return_value=fixture.repo/'registry'), patch(
                    'codex_wake.a2a_bus.default_bus_root', return_value=fixture.bus.root), patch(
                    'codex_wake.session_lifecycle.tmux_command', return_value='%4') as command:
                self.assertEqual(run(['--wake-root', str(fixture.repo), 'sessions', 'close',
                                      'window:@3', '--bus-root', str(fixture.bus.root), '--json']), 0)
            closed = json.loads(output.getvalue())
            self.assertFalse(closed['forced'])
            self.assertEqual(closed['affected_messages'], [])
            self.assertTrue(any('kill-pane' in call.args for call in command.call_args_list))
        finally:
            fixture.doCleanups()
