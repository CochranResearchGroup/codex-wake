import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from codex_wake import restore_cli
from codex_wake.environment_roster import EnvironmentRoster
from codex_wake.restore_history import RecoveryHistory
from codex_wake.restore_selection import register
from test_environment_roster import resource


class HistoryTests(unittest.TestCase):
    def setUp(self):
        import argparse
        self.fixture = TemporaryDirectory()
        self.addCleanup(self.fixture.cleanup)
        self.root = Path(self.fixture.name)
        self.roster = EnvironmentRoster(self.root)
        self.parser = argparse.ArgumentParser()
        register(self.parser)
        self.parser.set_defaults(wake_root=self.root, as_json=True)
        context = patch.object(restore_cli, 'terminal_context', return_value=(None, 'default', False))
        context.start()
        self.addCleanup(context.stop)

    def observe(self, generation, numbers, *, bound=True):
        rows = [resource('default', n, 'tab-' + str(n), 'thread-' + str(n)) for n in numbers]
        for row in rows:
            if generation:
                row['server_generation'] = generation
            if not bound:
                row['traits']['panes'] = []
        self.roster.observe(dict(observed_at=1), rows)
        return self.roster.inventory()['selected_state']

    def cli(self, *args, code=0):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(code, restore_cli.command(self.parser.parse_args(args)), output.getvalue())
        return json.loads(output.getvalue())

    def test_legacy_state_selected_after_shell_recapture_and_read_operations_leave_store_unchanged(self):
        old = self.observe(None, [1, 2])
        latest = self.observe('new', [1, 2, 3], bound=False)

        def files():
            return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.root.rglob('*') if p.is_file()}

        before = files()
        self.assertEqual(old, self.cli('--session', 'default')['selected_state'])
        self.assertEqual(latest, self.cli('--state', 'latest')['selected_state'])
        self.assertEqual({old, latest}, {s['id'] for s in self.cli('--history')['states']})
        with patch('codex_wake.restore_batch.reconcile_selection', return_value=[{'status': 'held'}]) as reconcile:
            value = self.cli('--preview', '2')
            args, kwargs = reconcile.call_args
            self.assertTrue(kwargs['preview'])
            self.assertEqual('thread-2', args[1][0]['panes'][0]['binding']['conversation_id'])
            self.assertEqual(old, value['selected_state'])
        self.cli('--state', '../latest', code=2)
        self.assertEqual(before, files())

    def test_already_upgraded_from_legacy_shell_only_head_recovers_unique_complete_bound_layout(self):
        from codex_wake.shortcut_store import read, write

        partial = self.observe(None, [1])
        original = self.observe(None, [1, 2])
        shells = self.observe(None, [1, 2], bound=False)
        # Reproduce the on-disk version deployed before recovery pins existed.
        path = self.roster.directory / 'latest.json'
        legacy = read(path)
        legacy.pop('candidates')
        legacy.pop('generations')
        write(path, legacy)
        self.assertEqual(original, self.cli()['selected_state'])
        self.assertEqual(legacy, read(path))
        self.assertEqual(shells, self.cli('--state', 'latest')['selected_state'])
        self.assertEqual(partial, self.cli('--state', partial)['selected_state'])
        self.observe('third', [1, 2, 3], bound=False)
        self.assertEqual(original, self.cli()['selected_state'])

    def test_legacy_conflicting_bindings_require_explicit_state(self):
        from codex_wake.shortcut_store import read, write

        self.observe(None, [1])
        self.roster.observe(dict(observed_at=2), [resource('default', 1, 'tab-1', 'different-thread')])
        shells = self.observe(None, [1], bound=False)
        path = self.roster.directory / 'latest.json'
        legacy = read(path)
        legacy.pop('candidates')
        legacy.pop('generations')
        write(path, legacy)
        self.assertEqual(shells, self.cli()['selected_state'])
        self.assertEqual(3, len(self.cli('--history')['states']))

    def test_partial_recovery_never_treats_prior_success_or_reused_native_window_number_as_presence(self):
        old = self.observe('first', [1, 2, 3])
        self.observe('second', [1, 2, 3], bound=False)
        live = {}
        generation = 'second'
        calls = []

        def reconcile(root, tabs, sessions, *, preview):
            outcomes = []
            for tab in tabs:
                index = tab['index']
                status = 'already_attached' if index in live else 'restoreable' if preview else 'resumed'
                calls.append((index, status, preview))
                if not preview:
                    live[index] = True
                outcomes.append(dict(status=status, actual=dict(window_id=tab['window_id'],
                                    server_generation=generation)) if index in live else dict(status=status))
            return outcomes

        with patch('codex_wake.restore_batch.reconcile_selection', side_effect=reconcile):
            self.assertFalse(self.cli('1-2')['recovery_complete'])
            self.assertEqual(old, self.cli()['pinned_state'])
            RecoveryHistory(self.roster.directory, '/fixture/server').close('second', '@2', 'receipt-2')
            live.clear()
            generation = 'third'
            self.observe('third', [1, 3, 4, 5], bound=False)
            # A successful individual row cannot finish the set if earlier
            # attachments were lost; validating old work is preview-only.
            self.assertFalse(self.cli('3')['recovery_complete'])
            self.assertEqual([(1, 'restoreable', True)], calls[-1:])
            bulk = self.cli('--all')
            self.assertEqual(['resumed', 'skipped_closed', 'already_attached'], [o['status'] for o in bulk['outcomes']])
            self.assertTrue(bulk['recovery_complete'])
            self.assertIsNone(self.cli()['pinned_state'])
            self.assertEqual('resumed', self.cli('--state', old, '2')['outcomes'][0]['status'])
            self.assertEqual(old, self.cli()['pinned_state'])
            self.cli('--abandon')
            self.assertIsNone(self.cli()['pinned_state'])

    def test_bulk_restores_thirty_nine_distinct_bindings_after_second_reboot(self):
        original = list(range(1, 41))
        state = self.observe('first', original)
        self.observe('second', original, bound=False)
        generation = 'second'
        live = set()
        launches = []

        def reconcile(root, tabs, sessions, *, preview):
            outcomes = []
            for tab in tabs:
                binding = tab['panes'][0]['binding']['conversation_id']
                if binding in live:
                    status = 'already_attached'
                elif preview:
                    status = 'restoreable'
                else:
                    status = 'resumed'
                    launches.append((generation, binding))
                    live.add(binding)
                outcomes.append(dict(status=status, actual=dict(server_generation=generation,
                                                                 window_id=tab['window_id'])))
            return outcomes

        with patch('codex_wake.restore_batch.reconcile_selection', side_effect=reconcile):
            first = self.cli('1-5')
            self.assertEqual(['resumed'] * 5, [o['status'] for o in first['outcomes']])
            self.observe('second', original + [41, 42], bound=False)
            RecoveryHistory(self.roster.directory, '/fixture/server').close('second', '@2', 'deliberate-close')
            live.clear()
            live.update(('new-work-A', 'new-work-B'))
            generation = 'third'
            self.observe('third', [i for i in original if i != 2] + [41, 42], bound=False)
            bulk = self.cli('--all')
            self.assertEqual(state, bulk['selected_state'])
            self.assertEqual(39, sum(o['status'] == 'resumed' for o in bulk['outcomes']))
            self.assertEqual(['thread-' + str(i) for i in original if i != 2],
                             [binding for epoch, binding in launches if epoch == 'third'])
            self.assertEqual(41, len(live))
            self.assertTrue({'new-work-A', 'new-work-B'} <= live)
            self.assertTrue(bulk['recovery_complete'])
            again = self.cli('--state', state, '--all')
            self.assertEqual(39, sum(o['status'] == 'already_attached' for o in again['outcomes']))
            self.assertEqual('skipped_closed', again['outcomes'][1]['status'])
            self.assertEqual(44, len(launches))
            self.cli('--state', state, '2')
            self.assertEqual(('third', 'thread-2'), launches[-1])

    def test_explicit_target_keeps_deliberate_close_history_for_the_saved_tab(self):
        history = RecoveryHistory(self.roster.directory, '/fixture/server')
        tab = dict(index=1, title='wake', server_generation='old', window_id='@1')
        targeted = dict(tab, requested_destination=dict(index=7, title='wake'))
        history.start('saved')
        history.update('saved', [targeted], [dict(status='resumed', actual=dict(
            server_generation='new', window_id='@7'))], [tab, dict(index=2)], candidate=None)
        history.close('new', '@7', 'deliberate-close')
        self.assertEqual('deliberate-close', history.closed(history.read(), tab))

    def test_failed_or_unknown_rows_retain_recovery_and_are_reconciled_on_retry(self):
        state = self.observe('first', [1, 2])
        for status in ('uncertain', 'held', 'unsupported_new_status'):
            with patch('codex_wake.restore_batch.reconcile_selection',
                       return_value=[{'status': 'already_attached'}, {'status': status}]) as run:
                response = self.cli('--all')
                self.assertFalse(response['recovery_complete'])
                self.assertEqual('partial', response['status'])
                self.assertEqual(state, response['pinned_state'])
                self.assertEqual(2, len(run.call_args.args[1]))
        self.cli('--abandon')
        self.assertIsNone(self.cli()['pinned_state'])
