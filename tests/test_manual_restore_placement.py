from pathlib import Path
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
import unittest

from codex_wake.restore_batch import reconcile_selection


@unittest.skipUnless(shutil.which('tmux'), 'tmux required')
class SavedPlacementTests(unittest.TestCase):
    def test_lone_survivor_of_same_titled_windows_qualifies_only_its_saved_index(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            server = str(root / 'server')
            def tmux(*args):
                return subprocess.check_output(['tmux', '-f', '/dev/null', '-S', server, *args], text=True).strip()
            tmux('new-session', '-d', '-s', 'fixture', '-n', 'anchor', '-c', tmp)
            try:
                tmux('new-window', '-d', '-t', 'fixture:1', '-n', 'Common', '-c', tmp)
                tabs = [dict(index=index, host=socket.gethostname(), session='fixture', workspace='test',
                             server=server, presentation='tmux', title='Common', panes=[dict(cwd=tmp)])
                        for index in (0, 1)]
                outcomes = reconcile_selection(root, tabs, [dict(workspace='test', tabs=tabs)], preview=True)
                self.assertEqual(['held', 'layout_present'], [row['status'] for row in outcomes])
                self.assertEqual(1, outcomes[1]['actual']['index'])
            finally:
                tmux('kill-server')
