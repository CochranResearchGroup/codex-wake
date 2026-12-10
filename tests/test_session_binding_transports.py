"""Public saved-binding CLI, MCP and authenticated operation parity."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

from codex_wake.session_bindings import BindingHistory
from test_session_bindings import view


class BindingTransportTests(unittest.TestCase):
    def test_retained_history_has_equivalent_scoped_public_transports(self):
        from codex_wake.mcp_server import CommandRunner
        from codex_wake.controller_auth import OAuthAuthority
        from codex_wake.controller_http import ProtectedOperations
        from test_unified_connectors import ConnectorTests
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);home=root/'codex';home.mkdir()
            snapshot=view();snapshot['sources']['app_server']['home']=str(home)
            scope=dict(host=socket.gethostname(),environment=os.environ.get('WSL_DISTRO_NAME') or os.name,
                       home=str(home),endpoint='unix:///private/native.sock',server='/private/tmux.sock',server_generation='birth')
            binding=BindingHistory(root).observe(snapshot,scope=scope)['bindings'][0]
            from codex_wake.session_launches import LaunchJournal
            LaunchJournal(root).begin('pending-public',home=str(home),endpoint=scope['endpoint'],
                intended_attachment=dict(server=scope['server'],session='default',name='Shared',cwd='/work'))
            cli=subprocess.run([sys.executable,'-m','codex_wake.entrypoint','--wake-root',str(root),
                'sessions','bindings','list','--saved','--home',str(home),'--json'],text=True,capture_output=True)
            self.assertEqual(cli.returncode,0,cli.stdout+cli.stderr)
            expected=json.loads(cli.stdout)
            self.assertEqual(expected['launch_intents'][0]['intent'],'pending-public')
            self.assertEqual(expected['launch_intents'][0]['status'],'pending')
            runner=CommandRunner(wake_root=root)
            observed,error=runner.call('wake_environment_discovery_bindings_list',dict(home=str(home),saved=True))
            self.assertFalse(error,observed);self.assertEqual(observed,expected)
            authority=OAuthAuthority(root/'auth.sqlite',issuer='https://wake.test',resource='https://wake.test/controller',now=lambda:100)
            token=ConnectorTests().token(authority,['observe'],[dict(home=str(home))])
            owner=ProtectedOperations(authority,SimpleNamespace(inventory=SimpleNamespace(root=root),host=scope['host'],environment=scope['environment']))
            observed=owner.execute(token,'environment.discovery.bindings.list',dict(home=str(home),saved=True))
            self.assertEqual({k:v for k,v in observed.items() if k!='actor'},expected)
            history,error=runner.call('wake_environment_discovery_bindings_history',dict(home=str(home),selector=binding['attachment_key']))
            self.assertFalse(error,history);self.assertEqual(len(history['events']),1)
            denied,error=runner.call('wake_environment_discovery_bindings_list',dict(home=str(home),saved=True,app_server='unix:///caller'))
            self.assertTrue(error,denied)
            self.assertEqual(denied['error']['code'],'invalid_argument')
