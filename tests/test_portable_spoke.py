"""The public spoke entrypoint must report invalid config without POSIX modules."""
import os
from pathlib import Path
import subprocess
import sys
import unittest


class PortableSpokeTests(unittest.TestCase):
    def test_invalid_configuration_without_fcntl(self):
        script = '''
import builtins
original = builtins.__import__
def portable_import(name, *args, **kwargs):
    if name == 'fcntl':
        raise ModuleNotFoundError("No module named 'fcntl'")
    return original(name, *args, **kwargs)
builtins.__import__ = portable_import
from codex_wake.wake_network_spoke import main
raise SystemExit(main(['--config', '/not-an-installed-wake-config', 'tick']))
'''
        environment = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
        result = subprocess.run([sys.executable, '-c', script], env=environment,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('network_spoke_configuration_or_state_invalid', result.stdout)
        self.assertNotIn('Traceback', result.stderr)
