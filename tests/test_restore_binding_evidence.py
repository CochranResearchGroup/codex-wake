"""Durable per-tab identity wins over stale geometry and global recency."""
from pathlib import Path
import socket
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from codex_wake.environment_roster import EnvironmentRoster
from codex_wake.restore_recent import resolve
from codex_wake.session_bindings import BindingHistory
from test_session_bindings import view,A,B


class RestoreBindingEvidenceTests(unittest.TestCase):
    def test_last_confirmed_switch_survives_source_loss_and_same_cwd_peers(self):
        for moved in (False,True):
            with TemporaryDirectory() as directory:
                root=Path(directory);home=root/'codex';home.mkdir()
                with sqlite3.connect(home/'state_5.sqlite') as db:
                    db.execute('CREATE TABLE threads(id TEXT PRIMARY KEY,title TEXT,cwd TEXT,source TEXT,archived INTEGER,updated_at INTEGER,created_at INTEGER)')
                    db.executemany('INSERT INTO threads VALUES(?,?,?,?,?,?,?)',[(A,'Shared','/work','cli',0,30,1),(B,'Shared','/work','cli',0,20,1)])
                scope=dict(host=socket.gethostname(),environment='posix',home=str(home),endpoint='unix:///missing/native.sock',server='/missing/tmux.sock',server_generation='birth')
                frame=view();frame['sources']['app_server']['home']=str(home)
                history=BindingHistory(root);history.observe(frame,scope=scope)
                for row in frame['sessions']:
                    row['thread_id']=B
                if moved:
                    for row in frame['sessions']:
                        for pane in row['attachments']:pane['session_name']='moved'
                history.observe(frame,scope=scope)
                history.observe(dict(complete=False,sessions=[],sources=dict(app_server=dict(home=str(home)))),scope=scope)
                pane=frame['sessions'][0]['attachments'][0]
                binding=dict(runtime='codex',source='native_metadata',account='codex',home=str(home),home_generation='old',endpoint=scope['endpoint'],executable='/bin/true',build_sha256='fixture',model_provider='fixture',conversation_id=A,root='/work')
                tab=dict(host=scope['host'],environment='posix',server=scope['server'],session='default',workspace='fixture',presentation='tmux',index=int(pane['window_index']),title='Shared',server_generation='birth',window_id=pane['window_id'],panes=[dict(pane_id=pane['pane_id'],cwd='/work',harness='codex',account='codex',binding=binding)])
                selected=resolve(EnvironmentRoster(root),[dict(tabs=[tab])])[0]['tabs'][0]
                self.assertEqual(selected['panes'][0]['binding']['conversation_id'],B)
                self.assertEqual(selected['binding_selection']['evidence'],'confirmed_tab_history')
