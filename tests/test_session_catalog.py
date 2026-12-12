"""Public native-catalog behavior, with a synthetic native-store fixture."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class SessionCatalogTests(unittest.TestCase):
    def test_global_pages_use_native_indexes_and_preserve_nullable_precision(self):
        from codex_wake.session_catalog import recent
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            with sqlite3.connect(home/'state_5.sqlite') as db:
                db.execute('CREATE TABLE threads(id TEXT PRIMARY KEY,title TEXT,cwd TEXT,source TEXT,archived INTEGER,updated_at INTEGER,updated_at_ms INTEGER)')
                db.execute('CREATE INDEX idx_threads_archived ON threads(archived)')
                db.execute('CREATE INDEX idx_threads_updated_at_ms ON threads(updated_at_ms DESC,id DESC)')
                db.executemany('INSERT INTO threads VALUES(?,?,?,?,?,?,?)', [
                    (f'00000000-0000-4000-8000-{i:012x}','Synthetic','/work','cli',0,0,i)
                    for i in range(4096)])
                db.executemany('INSERT INTO threads VALUES(?,?,?,?,?,?,?)', [
                    ('ffffffff-ffff-4fff-8fff-ffffffffffff','Legacy','/work','cli',0,5,None),
                    ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa','Tie','/work','cli',0,0,4095)])
            work = [0]
            class MeasuredConnection(sqlite3.Connection):
                def set_progress_handler(self, callback, steps):
                    def measured():
                        work[0] += steps
                        return callback()
                    super().set_progress_handler(measured, steps)
            connect = sqlite3.connect
            with patch('codex_wake.session_catalog.sqlite3.connect',
                       side_effect=lambda *args, **kwargs: connect(*args, factory=MeasuredConnection, **kwargs)):
                first = recent(home, limit=2)
                self.assertTrue(first['complete'], first)
                self.assertEqual([r['id'] for r in first['sessions']], [
                    'ffffffff-ffff-4fff-8fff-ffffffffffff', 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'])
                second = recent(home, limit=2, cursor=first['next_cursor'])
                self.assertTrue(second['complete'], second)
                self.assertEqual([r['updated_ms'] for r in second['sessions']], [4095, 4094])
            self.assertLessEqual(work[0], 6000, 'two tiny global pages must not scan the whole native table')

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
            with self.assertRaises(InventoryError) as invalid:
                service.execute(token,'environment.discovery.catalog.list',dict(home=23))
            self.assertEqual(invalid.exception.code,'invalid_argument')
            missing = cli('list','--cwd','/not-present')
            self.assertTrue(missing['complete'])
            self.assertEqual(missing['sessions'],[])
            shown = cli('list','--cwd','/project','--archived')
            self.assertEqual(shown['sessions'][0]['id'],'00000000-0000-4000-8000-000000000004')

    def test_catalog_store_versions_scope_and_changed_page_are_explicit(self):
        from codex_wake.mcp_server import CommandRunner
        with tempfile.TemporaryDirectory() as directory:
            homes = [Path(directory)/name for name in ('one','two')]
            for n,home in enumerate(homes):
                home.mkdir()
                with sqlite3.connect(home/'state_10.sqlite') as db:
                    db.execute('CREATE TABLE threads(id TEXT,title TEXT,cwd TEXT,source TEXT,archived INTEGER,updated_at INTEGER)')
                    db.executemany('INSERT INTO threads VALUES(?,?,?,?,?,?)',[
                        ('00000000-0000-4000-8000-000000000001','Project '+str(n),'/work','cli',0,100),
                        ('00000000-0000-4000-8000-000000000002','Other '+str(n),'/work','cli',0,90)])
                (home/'state_9.sqlite').write_text('Old unsupported index must not be selected')
            runner = CommandRunner()
            def page(home,**kwargs):return runner.call('wake_environment_discovery_catalog_list',dict(home=str(home),**kwargs))
            first,error = page(homes[0],limit=1)
            self.assertFalse(error,first)
            second,error = page(homes[1],limit=1)
            self.assertFalse(error,second)
            self.assertEqual(first['sessions'][0]['name'],'Project 0')
            self.assertEqual(second['sessions'][0]['name'],'Project 1')
            denied,error = page(homes[1],cursor=first['next_cursor'])
            self.assertTrue(error,denied)
            self.assertEqual(denied['error']['code'],'stale_cursor')
            with sqlite3.connect(homes[0]/'state_10.sqlite') as db:
                db.execute('UPDATE threads SET updated_at = 500 WHERE title = ?',('Other 0',))
            changed,error = page(homes[0],cursor=first['next_cursor'])
            self.assertTrue(error,changed)
            self.assertEqual(changed['error']['code'],'stale_cursor')
            missing,error = page(Path(directory)/'absent')
            self.assertTrue(error,missing)
            self.assertFalse(missing['complete'])
            self.assertEqual(missing['sessions'],[])
            self.assertEqual(missing['reason'],'native_catalog_unavailable')

    def test_first_page_uses_sqlite_snapshot_while_unrelated_session_writes(self):
        from codex_wake.session_catalog import recent
        from codex_wake.managed_inventory import InventoryError
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory);database=home/'state_7.sqlite'
            connect=sqlite3.connect
            with connect(database) as db:
                db.execute('PRAGMA journal_mode=WAL')
                db.execute('CREATE TABLE threads(id TEXT PRIMARY KEY,title TEXT,cwd TEXT,source TEXT,archived INTEGER,updated_at INTEGER)')
                db.executemany('INSERT INTO threads VALUES(?,?,?,?,?,?)',[
                    (f'00000000-0000-4000-8000-{i:012x}','Target','/work','cli',0,i) for i in range(4096)])
                db.execute('INSERT INTO threads VALUES(?,?,?,?,?,?)',('ffffffff-ffff-4fff-8fff-ffffffffffff','Other','/other','cli',0,1))
            writes=[]
            class ConcurrentConnection(sqlite3.Connection):
                def set_progress_handler(self,callback,steps):
                    def interleave():
                        if not writes:
                            with connect(database) as writer:
                                writer.execute("UPDATE threads SET updated_at=2 WHERE cwd='/other'")
                            writes.append(True)
                        return callback()
                    super().set_progress_handler(interleave,steps)
            # Instrument the SQLite driver to schedule a real concurrent WAL
            # write inside the read transaction, rather than mock catalog data.
            with patch('codex_wake.session_catalog.sqlite3.connect',side_effect=lambda *a,**kw:connect(*a,factory=ConcurrentConnection,**kw)):
                page=recent(home,cwd='/work',limit=1)
            self.assertEqual(writes,[True])
            self.assertTrue(page['complete'],page)
            self.assertEqual(page['sessions'][0]['id'],'00000000-0000-4000-8000-000000000fff')
            with self.assertRaises(InventoryError) as caught:
                recent(home,cwd='/work',limit=1,cursor=page['next_cursor'])
            self.assertEqual(caught.exception.code,'stale_cursor')
