"""A discovered current replacement is not an additional requested mirror."""
from copy import deepcopy
import unittest
from codex_wake.restore_assignment import intended_views


class RestoreAliasMultiplicityTests(unittest.TestCase):
    def test_current_alias_does_not_turn_pending_saved_view_into_a_mirror(self):
        binding = dict(runtime='codex', source='native_metadata', account='codex',
            home='/accounts/codex', home_generation='fixture', endpoint='unix:///native',
            executable='/bin/codex', build_sha256='fixture', model_provider='fixture',
            conversation_id='11111111-1111-4111-8111-111111111111', root='/work')
        old = dict(server='/tmux', title='saved', index=0, panes=[dict(
            harness='codex', account='codex', binding=binding)], binding_selection=dict(
                evidence='interrupted_restore', previous_conversation_id='previous',
                selected_conversation_id=binding['conversation_id']))
        current = deepcopy(old)
        current.update(title='current', index=1, binding_selection=dict(
            evidence='current_native_binding', previous_conversation_id=None,
            selected_conversation_id=binding['conversation_id']))
        rows = intended_views([old, current])
        self.assertFalse(rows[0]['allow_mirror'])
        self.assertFalse(rows[1]['allow_mirror'])
        mirrors = intended_views([old, dict(old, index=2)])
        self.assertTrue(all(row['allow_mirror'] for row in mirrors))
