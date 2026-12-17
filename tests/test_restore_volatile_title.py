from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from codex_wake.restore_local import LocalRecovery


class LaunchBoundary(BaseException):
    pass


class RestoreVolatileTitleTests(unittest.TestCase):
    def test_spinner_changes_do_not_refuse_restore_but_window_changes_do(self):
        identity = dict(namespace='account', conversation_id='thread', root='/work')
        saved = dict(identity=identity, logical_id='logical', name='saved', index=1,
                     profile=dict(timeout=1))
        context = dict(workspace='work', identity='scope', session_id='$1', socket_path='/socket',
                       windows=[dict(window_id='@1', name='saved', panes=[dict(pane_id='%1', pane_title='spinner-a')])])
        for field, expected_launch in [('pane_title', True), ('window_id', False)]:
            with self.subTest(field=field), TemporaryDirectory() as directory:
                fresh = deepcopy(context)
                if field == 'pane_title':
                    fresh['windows'][0]['panes'][0]['pane_title'] = 'spinner-b'
                else:
                    fresh['windows'][0]['window_id'] = '@replacement'
                from unittest.mock import Mock
                runtime = Mock()
                runtime.context.side_effect = [context, fresh]
                runtime.identity.return_value = identity
                runtime.binding.return_value = dict(state='absent')
                recovery = LocalRecovery(Path(directory))
                tab = dict(session='default', index=1, title='saved', workspace='work')
                saved['native'] = dict(account='account')
                with patch.object(recovery, 'runtime', return_value=runtime), patch(
                        'codex_wake.restore_local.capture_record', return_value=(saved, None)), patch(
                        'codex_wake.restore_local._panes', return_value=[]), patch(
                        'codex_wake.restore_in_place.launch', side_effect=LaunchBoundary) as launch:
                    if expected_launch:
                        with self.assertRaises(LaunchBoundary):
                            recovery.reconcile(tab, preview=False)
                    else:
                        self.assertEqual(recovery.reconcile(tab, preview=False)['reason'], 'stale_target')
                        launch.assert_not_called()

    def test_harness_without_conversation_restore_keeps_ordinary_layout_restore(self):
        from unittest.mock import Mock
        context = dict(server_generation='g', windows=[dict(window_id='@1', name='notes', index=1,
                       panes=[dict(pane_id='%1', pane_current_path='/work')])])
        for harness, expected in [(None, 'layout_present'), ('claude', 'layout_present'),
                                  ('grok', 'held'), ('codex', 'held'), ('mixed', 'held')]:
            with self.subTest(harness=harness), TemporaryDirectory() as directory:
                runtime = Mock(session_id='$1')
                runtime.context.return_value = context
                recovery = LocalRecovery(Path(directory))
                pane = dict(pane_id='%1', cwd='/work', **({'harness': harness} if harness else {}))
                tab = dict(session='default', index=1, title='notes', workspace='work', panes=[pane])
                with patch.object(recovery, 'runtime', return_value=runtime):
                    self.assertEqual(recovery.reconcile(tab, preview=True)['status'], expected)
