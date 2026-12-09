import argparse
import unittest

from codex_wake.restore_selection import register, select, selected_server


class SavedSelectionTests(unittest.TestCase):
    def setUp(self):
        self.parser = argparse.ArgumentParser()
        register(self.parser)
        self.groups = [
            dict(server='/first', name='shared', tabs=[
                dict(index=1, title='Roadmap'), dict(index=4, title='1'), dict(index=5, title='Roadmap')]),
            dict(server='/first', name='inside', tabs=[dict(index=1, title='Other')])]

    def resolve(self, *arguments, default='shared'):
        return select(self.groups, self.parser.parse_args(arguments), default)

    def test_exact_numbers_ranges_and_titles_use_saved_order(self):
        self.assertEqual([4, 5], [r['index'] for r in self.resolve('5', '4-5', '--title', '1')])
        self.assertEqual('Roadmap', self.resolve('1')[0]['title'])
        self.assertTrue(self.parser.parse_args(['--dry-run']).preview)
        self.assertEqual([1, 4, 5], [r['index'] for r in self.resolve('1,4-5')])
        for invalid in ('1,5-2', '1,,4'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.resolve(invalid)

    def test_conflicting_current_destinations_reject_the_request(self):
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            self.resolve('--session', 'inside', '5:Other', '6:Other')

    def test_explicit_session_wins_inside_or_outside(self):
        self.assertEqual('Other', self.resolve('1', default='inside')[0]['title'])
        self.assertEqual('Roadmap', self.resolve('--session', 'shared', '1', default='inside')[0]['title'])
        self.assertEqual(1, len(self.resolve('--session', 'inside')))
        self.assertEqual(4, len(self.resolve('--all')))
        self.assertEqual(3, len(self.resolve('--session', 'shared', '--all')))

    def test_ambiguous_titles_and_unresolved_tokens_reject_entire_request(self):
        for selectors in [('Roadmap',), ('1', 'missing'), ('1', '--all'), ('5-2',)]:
            with self.subTest(selectors=selectors), self.assertRaises(ValueError):
                self.resolve(*selectors)
        with self.assertRaises(ValueError):
            self.resolve('1', default=None)

    def test_ambiguous_server_requires_a_unique_session_or_attachment(self):
        second = self.groups + [dict(server='/second', name='shared', tabs=[])]
        with self.assertRaises(ValueError):
            selected_server(second, 'shared')
        self.assertEqual('/first', selected_server(second, 'inside'))


class RecoveryJournalTests(unittest.TestCase):
    def test_uncertain_attempts_are_shared_and_reconciled_only_on_an_explicit_selection(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from codex_wake.agent_resume import fingerprint
        from codex_wake.goal_supervision import _save
        from codex_wake.restore_local import LocalRecovery
        from codex_wake.tab_recovery import _load, pending_recovery

        with TemporaryDirectory() as tmp:
            recovery = LocalRecovery(Path(tmp))
            recovery.directory.mkdir(mode=0o700)
            identity = dict(namespace='test-account', conversation_id='first')
            saved = dict(identity=identity)
            tab = dict(workspace='sample')
            runtime = SimpleNamespace(context=lambda _: dict(session_id='$0'),
                                      identity=lambda *_: identity, binding=lambda *_: dict(state='absent'))
            intent = 'manual-' + fingerprint(identity)
            own = recovery.directory / ('restore-' + fingerprint(intent) + '.json')
            prior = recovery.directory / 'restore-legacy.json'
            row = dict(identity, status='uncertain', effects_attempted=1)
            receipt = dict(schema_version=1, status='partial', intent='workspace-restore', rows=[row])
            _save(prior, receipt)
            outcome = recovery._reconcile(tab, saved, runtime, True, ())
            self.assertEqual(('uncertain', 'workspace-restore'), (outcome['status'],outcome['intent']))
            _save(own, dict(receipt, intent=intent))
            self.assertEqual(intent, pending_recovery(recovery.directory, prior, {('test-account', 'first')}))
            self.assertEqual('previous_launch_not_observed', recovery._reconcile(tab, saved, runtime, False, ())['reason'])
            runtime.binding = lambda *_: dict(state='ready', pane_id='%1', window_id='@1')
            self.assertEqual('already_attached', recovery._reconcile(tab, saved, runtime, True, ())['status'])
            self.assertEqual('partial', _load(own)['status'])
            self.assertEqual('already_attached', recovery._reconcile(tab, saved, runtime, False, ())['status'])
            self.assertEqual('completed', _load(own)['status'])
