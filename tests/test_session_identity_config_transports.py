"""Registered identity settings parity and protected mutation authority."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

from test_session_identity_config import fixture


class IdentityTransportTests(unittest.TestCase):
    def test_public_configuration_preview_apply_and_rollback_share_guarded_owner(self):
        from codex_wake.mcp_server import CommandRunner
        from codex_wake.controller_auth import OAuthAuthority,AuthError
        from codex_wake.controller_http import ProtectedOperations
        from codex_wake.session_identity_config import IdentityConfiguration
        from test_unified_connectors import ConnectorTests
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);home=fixture(root,'# retained settings\n')
            command=[sys.executable,'-m','codex_wake.entrypoint','--wake-root',str(root),'sessions','identity-config']
            cli=subprocess.run([*command,'preview','--account','work','--json'],text=True,capture_output=True)
            self.assertEqual(cli.returncode,0,cli.stdout+cli.stderr)
            preview=json.loads(cli.stdout)
            runner=CommandRunner(wake_root=root)
            mcp,error=runner.call('wake_environment_discovery_identity_configuration_preview',dict(account='work'))
            self.assertFalse(error,mcp);self.assertEqual(mcp,preview)
            authority=OAuthAuthority(root/'auth.sqlite',issuer='https://wake.test',resource='https://wake.test/controller',now=lambda:100)
            targets=IdentityConfiguration(root).authorization_targets('work')
            token=ConnectorTests().token(authority,['observe','admin'],targets)
            observe=ConnectorTests().token(authority,['observe'],targets)
            owner=ProtectedOperations(authority,SimpleNamespace(inventory=SimpleNamespace(root=root)))
            response=owner.execute(token,'environment.discovery.identity_configuration.preview',dict(account='work'))
            self.assertEqual({k:v for k,v in response.items() if k!='actor'},preview)
            with self.assertRaises(AuthError):owner.execute(observe,'environment.discovery.identity_configuration.apply',dict(account='work',expected_snapshot=preview['snapshot']))
            applied=owner.execute(token,'environment.discovery.identity_configuration.apply',dict(account='work',expected_snapshot=preview['snapshot']))
            self.assertFalse(applied['running_clients_restarted'])
            self.assertIn('session-id',(home/'config.toml').read_text())
            rollback,error=runner.call('wake_environment_discovery_identity_configuration_rollback',dict(account='work',receipt_id=applied['receipt_id']))
            self.assertFalse(error,rollback)
            self.assertEqual((home/'config.toml').read_text(),'# retained settings\n')
