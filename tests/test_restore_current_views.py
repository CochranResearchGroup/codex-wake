"""Fresh terminal geometry proves single-view recency after a saved tab moves."""
from pathlib import Path
import socket
import json
import sqlite3
import subprocess
import tempfile
import shutil
import unittest

from codex_wake.environment_roster import EnvironmentRoster
from codex_wake.restore_recent import resolve

A='11111111-1111-4111-8111-111111111111'
B='22222222-2222-4222-8222-222222222222'
C='33333333-3333-4333-8333-333333333333'


@unittest.skipUnless(shutil.which('tmux'),'tmux required')
class CurrentViewTests(unittest.TestCase):
    def scenario(self,*,peers=1,saved_views=1,renamed=False,layout_peer=False,different_session=False,bound_peer=False,pending=False,bound_saved=False,pending_peer=False):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);home=root/'codex';home.mkdir();server=str(root/'tmux')
            with sqlite3.connect(home/'state_5.sqlite') as db:
                db.execute('CREATE TABLE threads(id TEXT,title TEXT,cwd TEXT,source TEXT,archived INTEGER,updated_at INTEGER)')
                db.executemany('INSERT INTO threads VALUES(?,?,?,?,?,?)',[(A,'Old conversation',directory,'cli',0,1),(B,'Recent conversation',directory,'cli',0,2)])
            def tm(*args):return subprocess.check_output(['tmux','-f','/dev/null','-S',server,*args],text=True).strip()
            tm('new-session','-d','-s','fixture','-n','renamed' if renamed else 'project','-c',directory,'bash --noprofile --norc -i')
            try:
                for index in range(peers-1):tm('new-window','-d','-t','fixture:','-n','peer'+str(index),'-c',directory,'bash --noprofile --norc -i')
                binding=dict(runtime='codex',source='native_metadata',account='codex',home=str(home),home_generation='old',endpoint='unix:///missing/native',executable='/bin/true',build_sha256='a'*64,model_provider='fixture',conversation_id=A,root=directory)
                tabs=[dict(host=socket.gethostname(),environment='posix',server=server,session='fixture',workspace='fixture',presentation='tmux',index=27+index,title='project' if not index else 'other-saved',window_id='@old'+str(index),server_generation='old-server',panes=[dict(pane_id='%old',cwd=directory,harness='codex',account='codex',binding=dict(binding,conversation_id=A if index==0 else B if index==1 else C))]) for index in range(saved_views)]
                if layout_peer:
                    tabs.append(dict(tabs[0],index=99,title='ordinary-layout',panes=[dict(pane_id='%layout',cwd=directory)]))
                if bound_peer or bound_saved:
                    from codex_wake.session_binding_corrections import Corrections
                    with sqlite3.connect(home/'state_5.sqlite') as db:
                        db.execute('INSERT INTO threads VALUES(?,?,?,?,?,?)',(C,'Bound peer',directory,'cli',0,3))
                    (root/'controller-tabs.json').write_text(json.dumps(dict(schema_version=1,workspaces=dict(fixture=dict(kind='tmux',socket_path=server,session_id=tm('display-message','-p','-t','fixture:','#{session_id}'))))))
                    (root/'controller-tabs.json').chmod(0o600)
                    pane=tm('display-message','-p','-t','fixture:'+('0' if bound_saved else '1'),'#{pane_id}')
                    if bound_saved:tabs[0]['index']=0
                    arguments=dict(home=str(home),workspace='fixture',pane=pane,thread_id=A if bound_saved or pending_peer else C)
                    corrections=Corrections(root);proposal=corrections.execute('environment.discovery.bindings.preview',arguments)
                    corrections.execute('environment.discovery.bindings.correct',dict(arguments,expected_snapshot=proposal['snapshot'],idempotency_key='bound-peer'))
                if pending:
                    observed=resolve(EnvironmentRoster(root),[dict(tabs=tabs)])[0]['tabs'][0]
                    directory=root/'tab-recovery';directory.mkdir(mode=0o700)
                    path=directory/'restore-fixture.json'
                    path.write_text(json.dumps(dict(schema_version=1,status='partial',selection=dict(
                        binding_selection=dict(logical_tab_key=observed['binding_selection']['logical_tab_key'],selected_conversation_id=A),
                        selected_panes=tabs[0]['panes']),rows=[dict(conversation_id=A,status='uncertain',effects_attempted=1)])))
                    path.chmod(0o600)
                    if pending_peer:tm('kill-window','-t','fixture:0')
                if different_session:tm('rename-session','-t','fixture','other-session')
                before=tm('list-panes','-a','-F','#{window_id}:#{pane_id}:#{pane_pid}:#{window_name}')
                rows=resolve(EnvironmentRoster(root),[dict(tabs=tabs)],current=tabs,current_complete=True)[0]['tabs']
                self.assertEqual(tm('list-panes','-a','-F','#{window_id}:#{pane_id}:#{pane_pid}:#{window_name}'),before)
                return rows
            finally:subprocess.run(['tmux','-S',server,'kill-server'],capture_output=True)

    def test_renumbered_single_view_selects_latest_without_counting_saved_slot_as_peer(self):
        row=self.scenario()[0]
        self.assertNotIn('binding_resolution_error',row,row)
        self.assertEqual(row['panes'][0]['binding']['conversation_id'],B)
        self.assertEqual(row['binding_selection']['evidence'],'current_single_tab_cwd')

    def test_renamed_single_view_keeps_its_existing_destination(self):
        row=self.scenario(renamed=True)[0]
        self.assertEqual(row['requested_destination'],dict(index=0,title='renamed'))

    def test_current_shell_missing_from_pin_gets_its_own_recent_session(self):
        rows=self.scenario(peers=2)
        self.assertEqual(len(rows),2)
        self.assertEqual([r['panes'][0]['binding']['conversation_id'] for r in rows],[B,A])
        self.assertTrue(all(r['binding_selection']['evidence']=='current_cwd_recency' for r in rows))

    def test_two_intended_saved_views_do_not_collapse_to_one_surviving_view(self):
        rows=self.scenario(saved_views=2)
        self.assertEqual([r['panes'][0]['binding']['conversation_id'] for r in rows],[B,A])
        self.assertTrue(all(not r.get('binding_resolution_error') for r in rows),rows)
        self.assertTrue(all((r.get('binding_selection') or {}).get('evidence')!='current_single_tab_cwd' for r in rows))

    def test_layout_only_saved_shell_is_not_an_intended_native_session_view(self):
        row=self.scenario(layout_peer=True)[0]
        self.assertNotIn('binding_resolution_error',row,row)
        self.assertEqual(row['panes'][0]['binding']['conversation_id'],B)

    def test_unique_directory_in_another_session_does_not_steal_saved_view(self):
        row=self.scenario(different_session=True)[0]
        self.assertEqual(row.get('binding_resolution_error'),'recent_session_assignment_ambiguous')

    def test_shared_saved_tabs_fall_back_to_distinct_recent_sessions(self):
        rows=self.scenario(peers=2,saved_views=2)
        self.assertTrue(all(not r.get('binding_resolution_error') for r in rows),rows)
        self.assertEqual([r['panes'][0]['binding']['conversation_id'] for r in rows],[B,A])

    def test_exhausted_batch_pool_holds_only_extra_view_without_blocking_assigned_peers(self):
        rows=self.scenario(peers=3,saved_views=3)
        self.assertTrue(all(not r.get('binding_resolution_error') for r in rows[:2]),rows)
        self.assertEqual([r['panes'][0]['binding']['conversation_id'] for r in rows[:2]],[B,A])
        self.assertEqual(rows[2]['binding_resolution_error'],'recent_sessions_exhausted')

    def test_existing_bound_peer_keeps_its_session_when_old_slot_names_differ(self):
        rows=self.scenario(peers=2,saved_views=2,bound_peer=True)
        self.assertEqual(len(rows),2,rows)
        self.assertEqual([r['panes'][0]['binding']['conversation_id'] for r in rows],[B,C])
        self.assertEqual(rows[1]['requested_destination'],dict(index=1,title='peer0'))

    def test_pending_exact_session_is_not_vetoed_by_newer_unassigned_work(self):
        row=self.scenario(pending=True)[0]
        self.assertNotIn('binding_resolution_error',row,row)
        self.assertEqual(row['panes'][0]['binding']['conversation_id'],A)
        self.assertEqual(row['binding_selection']['evidence'],'interrupted_restore')

    def test_confirmed_saved_view_does_not_hide_its_unbound_current_peers(self):
        rows=self.scenario(peers=2,bound_saved=True)
        self.assertEqual(len(rows),2,rows)
        self.assertEqual(rows[0]['panes'][0]['binding']['conversation_id'],A)
        self.assertEqual(rows[0]['binding_selection']['evidence'],'operator_correction')
        self.assertEqual(rows[1]['panes'][0]['binding']['conversation_id'],C)
        self.assertEqual(rows[1]['requested_destination'],dict(index=1,title='peer0'))

    def test_old_pending_view_does_not_hide_a_current_binding_with_the_same_session(self):
        rows=self.scenario(peers=2,bound_peer=True,pending=True,pending_peer=True)
        self.assertEqual(len(rows),2,rows)
        self.assertEqual(rows[0]['binding_selection']['evidence'],'interrupted_restore')
        self.assertEqual(rows[1]['title'],'peer0')
        self.assertEqual(rows[1]['panes'][0]['binding']['conversation_id'],A)
        self.assertEqual(rows[1]['binding_selection']['evidence'],'operator_correction')

    def test_current_tab_title_selects_its_projected_saved_slot(self):
        from types import SimpleNamespace
        from codex_wake.restore_selection import select
        rows=self.scenario(peers=2,saved_views=2,bound_peer=True)
        selected=select([dict(name='fixture',server=rows[0]['server'],tabs=rows)],
            SimpleNamespace(selectors=[],title=['peer0'],all=False,session=None),'fixture')
        self.assertEqual(len(selected),1)
        self.assertEqual(selected[0]['panes'][0]['binding']['conversation_id'],C)
