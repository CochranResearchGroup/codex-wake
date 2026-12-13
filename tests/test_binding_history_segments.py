"""Append-only history survives a full legacy segment without losing its chain."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from codex_wake.session_bindings import BindingHistory
from test_session_bindings import view, pane, A, B


class BindingHistorySegmentsTests(unittest.TestCase):
    def test_rollover_preserves_legacy_history_and_recovers_unpublished_pointer(self):
        scope=dict(host='fixture',environment='linux',home='/private/codex',
            endpoint='unix:///private/native.sock',server='/private/tmux.sock',server_generation='birth')
        with TemporaryDirectory() as directory:
            store=BindingHistory(directory)
            first=store.observe(view(),scope=scope)['bindings'][0]
            state_path=Path(directory)/'tab-bindings/current.json'
            state=json.loads(state_path.read_text())
            event=dict(first,sequence=10000,previous_sequence=first['sequence'])
            state['next_sequence']=10001
            state['latest'][first['attachment_key']]=event
            state_path.write_text(json.dumps(state))
            legacy=state_path.parent/'events/00000000000000010000.json'
            legacy.write_text(json.dumps(event));legacy.chmod(0o600)
            retained=legacy.read_bytes()
            before_pointer=state_path.read_bytes()
            # A normal rename/switch is enough to require the next observation.
            changed=dict(pane(B[:29]+'...'),window_name='Switched')
            current=store.observe(view(B,panes=[changed]),scope=scope)['bindings'][0]
            self.assertEqual(current['sequence'],10001)
            self.assertEqual([r['sequence'] for r in store.history(first['attachment_key'])['events']],
                             [10001,10000,1])
            self.assertEqual(legacy.read_bytes(),retained)
            # Crash after the immutable event but before the pointer publication.
            state_path.write_bytes(before_pointer)
            recovered=BindingHistory(directory).show(first['attachment_key'])['binding']
            self.assertEqual(recovered['sequence'],10001)
            self.assertEqual(recovered['conversation_id'],B)
            again=store.observe(view(B,panes=[changed]),scope=scope)['bindings'][0]
            self.assertEqual(again['sequence'],10001)
