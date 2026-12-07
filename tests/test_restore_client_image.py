"""Restore recognizes identical separately packaged client images without relaxing scope."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from codex_wake.restore_local import ManualRecoveryRuntime


class RestoreClientImageTests(unittest.TestCase):
    def test_separate_equivalent_client_reuses_live_binding_and_changed_evidence_holds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            client = root / 'standalone'
            server = root / 'app-server'
            shutil.copy2(sys.executable, client)
            shutil.copy2(sys.executable, server)
            home = root / '.codex'
            home.mkdir()
            endpoint = root / 'native.sock'
            endpoint.touch()
            address = 'unix://' + str(endpoint)
            child = subprocess.Popen([str(client), '-c', 'import time; time.sleep(30)',
                                      '--remote', address], env=dict(os.environ, CODEX_HOME=str(home), PYTHONHOME=sys.base_prefix))
            try:
                record = dict(profile=dict(app_server=address, codex_path=str(server), codex_home=str(home)),
                              native=dict(build_sha256=hashlib.sha256(server.read_bytes()).hexdigest()),
                              identity=dict(conversation_id='11111111-1111-4111-8111-111111111111', root=str(root)))
                pane = dict(socket='/terminal', pane_current_path=str(root), client_pid=child.pid,
                            session_name='default', window_index='25', window_name='wake',
                            window_id='@27', pane_id='%27')
                snapshot = dict(complete=True, sessions=[dict(binding_status='metadata_matched', thread_id=record['identity']['conversation_id'],
                                                             attachments=[pane])])
                runtime = ManualRecoveryRuntime(root, None, 'default', '$1')
                context = dict(socket_path='/terminal', server_generation='generation')
                self.assertFalse((Path('/proc') / str(child.pid) / 'exe').samefile(server))
                with patch('codex_wake.sessions.observe', return_value=snapshot), patch(
                        'codex_wake.sessions.revalidate_attachment', return_value=True) as revalidate:
                    self.assertEqual(runtime.binding(record, context)['state'], 'ready')
                    for field, value in (('socket', '/other'), ('pane_current_path', '/other')):
                        with self.subTest(field=field):
                            original = pane[field]
                            pane[field] = value
                            self.assertEqual(runtime.binding(record, context)['state'], 'unknown')
                            pane[field] = original
                    revalidate.return_value = False
                    self.assertEqual(runtime.binding(record, context)['state'], 'unknown')
                    revalidate.return_value = True
                    record['profile']['codex_home'] = str(root / 'other-account')
                    self.assertEqual(runtime.binding(record, context)['state'], 'unknown')
                    record['profile']['codex_home'] = str(home)
                    server.write_bytes(server.read_bytes() + b'changed-build')
                    record['native']['build_sha256'] = hashlib.sha256(server.read_bytes()).hexdigest()
                    self.assertEqual(runtime.binding(record, context)['state'], 'unknown')
            finally:
                child.terminate()
                child.wait(timeout=5)
