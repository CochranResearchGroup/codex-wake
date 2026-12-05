"""Only the native wrapper's system console host is idle infrastructure."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from codex_wake.windows_release_services import WindowsServices


class WindowsQuiescenceTests(unittest.TestCase):
    def test_console_host_does_not_mask_unknown_owned_work(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adapter = WindowsServices({'prefix': str(root), 'roles': ['spoke']})
            system = root / 'Windows'
            wrapper = {'pid': 10, 'parent': 1, 'worker': False, 'executable': str(system / 'powershell.exe')}
            worker = {'pid': 11, 'parent': 10, 'worker': True, 'executable': str(root / 'python.exe')}
            console = {'pid': 12, 'parent': 10, 'worker': False, 'executable': str(system / 'System32/conhost.exe')}
            snapshot = {'state': 4, 'invocation': {'wrapper_pid': 10}, 'processes': [wrapper, worker, console]}
            adapter._snapshot = lambda: snapshot
            with patch.dict('os.environ', {'SystemRoot': str(system)}):
                self.assertEqual(adapter.quiesce('lease-1'), {'status': 'quiescent', 'lease': 'lease-1'})
                for unsafe in (
                    dict(console, executable=str(root / 'foreign/conhost.exe')),
                    dict(console, parent=11),
                    {'pid': 13, 'parent': 11, 'worker': False, 'executable': str(root / 'codex.exe')},
                ):
                    with self.subTest(unsafe=unsafe):
                        snapshot['processes'] = [wrapper, worker, unsafe]
                        self.assertEqual(adapter.quiesce('lease-1')['status'], 'busy')
