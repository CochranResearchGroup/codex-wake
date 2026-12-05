"""The public spoke entrypoint must report invalid config without POSIX modules."""
import os
from pathlib import Path
import subprocess
import sys
import unittest
import tempfile
import json


class PortableSpokeTests(unittest.TestCase):
    def test_candidate_configuration_validation_creates_no_journal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            journal = root / 'journal'
            journal.mkdir(mode=0o700)
            for name, text in [('credential', 'a' * 32), ('dsn', 'dbname=not_running'),
                               ('directory', '{"revision":1,"recipients":[]}')]:
                (root / name).write_text(text)
                (root / name).chmod(0o600)
            config = root / 'spoke.json'
            config.write_text(json.dumps({'root':str(journal), 'peer_id':'candidate',
                'origin':'https://localhost', 'credential_file':str(root / 'credential'),
                'owner_dsn_file':str(root / 'dsn'), 'bindings':{}, 'directory':str(root / 'directory')}))
            config.chmod(0o600)
            result = subprocess.run([sys.executable, '-m', 'codex_wake.entrypoint',
                'wake-network-spoke', '--config', str(config), 'validate'],
                capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)['status'], 'configured')
            self.assertEqual(list(journal.iterdir()), [])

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
