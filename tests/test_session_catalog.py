"""Public native-catalog behavior, with a synthetic native-store fixture."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


class SessionCatalogTests(unittest.TestCase):
    def test_recent_catalog_is_internal_scoped_and_precise(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            with sqlite3.connect(home / 'state_7.sqlite') as db:
                db.execute('CREATE TABLE threads(id TEXT,title TEXT,name TEXT,cwd TEXT,source TEXT,archived INTEGER,updated_at INTEGER,updated_at_ms INTEGER)')
                db.executemany('INSERT INTO threads VALUES(?,?,?,?,?,?,?,?)', [
                    ('00000000-0000-4000-8000-000000000001','Older','Alpha','/project','cli',0,100,100001),
                    ('00000000-0000-4000-8000-000000000002','Newer','Beta','/project','vscode',0,100,100999),
                    ('00000000-0000-4000-8000-000000000003','Other',None,'/other','cli',0,200,None),
                    ('00000000-0000-4000-8000-000000000004','Archived',None,'/project','cli',1,300,None),
                    ('00000000-0000-4000-8000-000000000005','Worker',None,'/project','exec',0,400,None)])
            env = dict(os.environ, PATH='/not-installed')
            def cli(*arguments):
                p = subprocess.run([sys.executable,'-m','codex_wake.entrypoint','sessions','catalog',*arguments,
                                    '--home',str(home),'--json'],capture_output=True,text=True,env=env)
                self.assertEqual(p.returncode,0,p.stderr+p.stdout)
                return json.loads(p.stdout)
            first = cli('list','--cwd','/project','--limit','1')
            self.assertTrue(first['complete'])
            self.assertEqual([row['name'] for row in first['sessions']],['Beta'])
            self.assertEqual(first['sessions'][0]['updated_ms'],100999)
            second = cli('list','--cwd','/project','--limit','1','--cursor',first['next_cursor'])
            self.assertEqual([row['name'] for row in second['sessions']],['Alpha'])
            self.assertIsNone(second['next_cursor'])
            show = cli('show','--thread-id','00000000-0000-4000-8000-000000000002')
            self.assertEqual(show['sessions'][0]['name'],'Beta')
            from codex_wake.mcp_server import CommandRunner
            value, error = CommandRunner().call('wake_environment_discovery_catalog_list',dict(home=str(home),cwd='/project',limit=1))
            self.assertFalse(error,value)
            self.assertEqual(value,first)
            from types import SimpleNamespace
            from codex_wake.controller_auth import OAuthAuthority
            from codex_wake.controller_http import ProtectedOperations
            from test_unified_connectors import ConnectorTests
            authority = OAuthAuthority(home/'oauth.sqlite',issuer='https://wake.test',resource='https://wake.test/controller',now=lambda:100)
            token = ConnectorTests().token(authority,['observe'],[dict(home=str(home))])
            service = ProtectedOperations(authority,SimpleNamespace())
            response = service.execute(token,'environment.discovery.catalog.list',dict(home=str(home),cwd='/project',limit=1))
            self.assertEqual({k:v for k,v in response.items() if k != 'actor'},first)
            from codex_wake.managed_inventory import InventoryError
            with self.assertRaises(InventoryError):
                service.execute(token,'environment.discovery.catalog.list',dict(home=str(home.parent)))
            missing = cli('list','--cwd','/not-present')
            self.assertTrue(missing['complete'])
            self.assertEqual(missing['sessions'],[])
            shown = cli('list','--cwd','/project','--archived')
            self.assertEqual(shown['sessions'][0]['id'],'00000000-0000-4000-8000-000000000004')
