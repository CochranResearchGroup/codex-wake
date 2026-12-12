"""An explicitly selected current tab can recover a unique store-only conversation."""
import hashlib
import json
import shlex
import sys
import time
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import threading
import unittest

import codex_wake
from websockets.sync.server import unix_serve
from codex_wake.restore_batch import select_current
from test_session_identity_config import fixture

A='11111111-1111-4111-8111-111111111111'
B='22222222-2222-4222-8222-222222222222'
C='33333333-3333-4333-8333-333333333333'


@unittest.skipUnless(shutil.which('tmux'),'tmux required')
class HereCatalogTests(unittest.TestCase):
    def scenario(self, *, sessions=1, peers=1, cli_preview=False, capable=True, native_home=True, correction=False, selected_index=0, collision=False):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);home=fixture(root,version='99.0.0',native_version='99.0.0')
            selected=root/'codex'
            selected.write_text('#!/bin/sh\necho "Usage: codex resume [SESSION_ID] --remote --no-alt-screen --cd"\n');selected.chmod(0o700)
            if not capable:selected.write_text('#!/bin/sh\necho "Usage: codex resume [SESSION_ID] --cd"\n')
            manifest=root/'builds.json';data=json.loads(manifest.read_text());data['builds']['stock']['sha256']=hashlib.sha256(selected.read_bytes()).hexdigest();manifest.write_text(json.dumps(data))
            cwd=root/'new-project' ;cwd.mkdir();old=root/'old-project';old.mkdir()
            with sqlite3.connect(home/'state_5.sqlite') as db:
                db.execute('CREATE TABLE threads(id TEXT PRIMARY KEY,title TEXT,cwd TEXT,source TEXT,archived INTEGER,updated_at INTEGER)')
                for identifier in [A,B,C][:sessions]:db.execute('INSERT INTO threads VALUES(?,?,?,?,?,?)',(identifier,'Project notes',str(cwd),'cli',0,50))
            server=str(root/'tmux');endpoint='unix://'+str(home/'app-server-control/app-server-control.sock');Path(endpoint[7:]).parent.mkdir()
            def tmux(*args):return subprocess.check_output(['tmux','-f','/dev/null','-S',server,*args],text=True).strip()
            window,pane=tmux('new-session','-dP','-F','#{window_id}\t#{pane_id}','-s','fixture','-n','new-project','-c',str(cwd),'/bin/bash --noprofile --norc').split('\t')
            for index in range(peers-1):tmux('new-window','-d','-t','fixture','-n','peer'+str(index),'-c',str(cwd),'/bin/bash --noprofile --norc')
            first_pane=pane
            if selected_index:
                window,pane=tmux('display-message','-p','-t','fixture:'+str(selected_index),'#{window_id}\t#{pane_id}').split('\t')
            target=dict(server=server,session='fixture',session_id=tmux('display-message','-p','-t',pane,'#{session_id}'),window_id=window,pane_id=pane,index=selected_index,title='new-project' if not selected_index else 'peer'+str(selected_index-1),cwd=str(cwd))
            saved=dict(server=server,session='fixture',workspace='fixture',host=socket.gethostname(),environment='posix',presentation='tmux',title='old-project',index=0,panes=[dict(cwd=str(old))])
            groups=[dict(workspace='fixture',name='fixture',tabs=[saved])]
            def handler(connection):
                for raw in connection:
                    m=json.loads(raw);method=m.get('method')
                    if method=='initialized':continue
                    if method=='initialize':result=dict(codexHome=str(home) if native_home else None,userAgent='fixture')
                    elif method in ('thread/loaded/list','thread/list'):result=dict(data=[],nextCursor=None)
                    elif method=='thread/read':result=dict(thread=dict(id=m['params']['threadId'],cwd=str(cwd),modelProvider='fixture'))
                    else:raise AssertionError(method)
                    connection.send(json.dumps(dict(id=m['id'],result=result)))
            with unix_serve(handler,path=endpoint[7:]) as native:
                thread=threading.Thread(target=native.serve_forever,daemon=True);thread.start()
                try:
                    before=tmux('list-panes','-a','-F','#{window_id}:#{pane_id}:#{pane_pid}')
                    if cli_preview:
                        from codex_wake.environment_roster import EnvironmentRoster
                        resource=dict(target=dict(workspace='fixture',host=socket.gethostname(),environment='posix',presentation='tmux'),
                            terminal_session='fixture',terminal_server=server,server_generation='old-server',
                            window=dict(window_id='@old',name='old-project',index=0,panes=[dict(pane_id='%old',pane_current_path=str(old))]))
                        resources=[resource]
                        if collision:
                            from copy import deepcopy
                            resource['window']['index']=1
                            native_view=deepcopy(resource);native_view['window'].update(window_id='@native-old',name='old-native',index=9,
                                panes=[dict(pane_id='%native-old',pane_current_path=str(cwd))])
                            binding=dict(fresh=True,runtime='codex',namespace=home.name,conversation_id=A,account=home.name,
                                root=str(cwd),source='native_metadata',native_source=dict(home=str(home),home_generation='old',
                                    endpoint=endpoint,executable=str(selected),build_sha256=hashlib.sha256(selected.read_bytes()).hexdigest(),model_provider='fixture'))
                            native_view['traits']=dict(panes=[dict(pane_id='%native-old',traits=dict(harness=dict(status='observed',value='codex'),account=dict(status='observed',value=home.name),session_presence=dict(status='observed',value='present')),binding=binding)])
                            resources.append(native_view)
                        EnvironmentRoster(root).observe(dict(observed_at=1),resources)
                        if collision:
                            from codex_wake.restore_local import capture_record
                            saved_native=[t for g in EnvironmentRoster(root).inventory()['sessions'] for t in g['tabs'] if t['panes'][0].get('binding')]
                            self.assertEqual(len(saved_native),1,EnvironmentRoster(root).inventory())
                            self.assertIsNone(capture_record(saved_native[0])[1])
                        output=root/'preview.json'
                        command=shlex.join(['env','PYTHONPATH='+str(Path(codex_wake.__file__).resolve().parent.parent),sys.executable,
                            '-m','codex_wake.entrypoint','--wake-root',str(root),'restore',*(['--title','peer0'] if collision else ['--here']),'--preview','--json'])
                        tmux('respawn-pane','-k','-t',pane,'-c',str(cwd),command+' > '+shlex.quote(str(output))+' 2> '+shlex.quote(str(output)+'.stderr')+'; sleep 30')
                        until=time.monotonic()+10
                        while not output.exists() or not output.stat().st_size:
                            self.assertLess(time.monotonic(),until,(Path(str(output)+'.stderr').read_text() if Path(str(output)+'.stderr').exists() else 'no stderr',tmux('capture-pane','-p','-t',pane)))
                            time.sleep(.02)
                        return json.loads(output.read_text())
                    if correction:
                        from codex_wake.session_binding_corrections import Corrections
                        session=target['session_id']
                        (root/'controller-tabs.json').write_text(json.dumps(dict(schema_version=1,workspaces=dict(fixture=dict(kind='tmux',socket_path=server,session_id=session)))))
                        (root/'controller-tabs.json').chmod(0o600)
                        args=dict(home=str(home),workspace='fixture',pane=first_pane if correction=='other' else pane,thread_id=A)
                        corrections=Corrections(root)
                        proposal=corrections.execute('environment.discovery.bindings.preview',args)
                        corrections.execute('environment.discovery.bindings.correct',dict(args,expected_snapshot=proposal['snapshot'],idempotency_key='explicit-current-tab'))
                        if correction=='replaced':
                            tmux('respawn-pane','-k','-t',pane,'-c',str(cwd),'/bin/bash --noprofile --norc')
                            before=tmux('list-panes','-a','-F','#{window_id}:#{pane_id}:#{pane_pid}')
                    row=select_current(root,groups,target)
                    self.assertEqual(tmux('list-panes','-a','-F','#{window_id}:#{pane_id}:#{pane_pid}'),before)
                    return row
                finally:native.shutdown();thread.join(2);tmux('kill-server')

    def test_current_tab_absent_from_pin_selects_unique_exact_native_conversation(self):
        row=self.scenario()
        self.assertEqual(row['panes'][0]['binding']['conversation_id'],A)
        self.assertEqual(row['title'],'new-project')
        self.assertEqual(row['binding_selection']['evidence'],'unbound_unique_catalog')

    def test_unbound_tab_selects_most_recent_catalog_conversation(self):
        row=self.scenario(sessions=2)
        self.assertEqual(row['panes'][0]['binding']['conversation_id'],B)

    def test_fewer_sessions_than_tabs_never_reuses_a_conversation(self):
        row=self.scenario(peers=2)
        self.assertEqual(row['panes'][0]['binding']['conversation_id'],A)
        with self.assertRaisesRegex(ValueError,'No unused recent conversation'):
            self.scenario(peers=2,selected_index=1)

    def test_real_here_cli_preview_reaches_catalog_when_pin_has_no_matching_tab(self):
        value=self.scenario(cli_preview=True)
        self.assertEqual(value['status'],'completed',value)
        self.assertEqual(value['outcomes'][0]['status'],'restoreable',value)
        self.assertEqual(value['outcomes'][0]['conversation_id'],A)
        self.assertEqual(value['outcomes'][0]['expected']['title'],'new-project')

    def test_unbound_catalog_selection_requires_resume_capability_without_version_gate(self):
        with self.assertRaisesRegex(ValueError,'required exact-resume'):
            self.scenario(capable=False)

    def test_missing_native_store_metadata_is_a_selection_error(self):
        with self.assertRaisesRegex(ValueError,'Native server'):
            self.scenario(native_home=False)

    def test_explicit_current_tab_correction_recovers_among_shared_cwd_peers_absent_from_pin(self):
        row=self.scenario(sessions=2,peers=2,correction=True)
        self.assertEqual(row['panes'][0]['binding']['conversation_id'],A)
        self.assertEqual(row['title'],'new-project')
        self.assertTrue(row['binding_selection']['recovery_association'])

    def test_replaced_pane_uses_recency_without_inheriting_old_correction(self):
        row=self.scenario(sessions=2,peers=2,correction='replaced')
        self.assertEqual(row['panes'][0]['binding']['conversation_id'],B)
        self.assertNotIn('recovery_association',row['binding_selection'])

    def test_three_unbound_shell_tabs_get_distinct_recent_sessions_in_tab_order(self):
        row=self.scenario(sessions=3,peers=3)
        self.assertEqual(row['panes'][0]['binding']['conversation_id'],C)
        self.assertEqual(row['binding_selection']['assignment_evidence'],'current_cwd_recency')

    def test_shared_directory_allocation_is_one_to_one_across_current_tabs(self):
        selected=[self.scenario(sessions=3,peers=3,selected_index=i)['panes'][0]['binding']['conversation_id'] for i in range(3)]
        self.assertEqual(selected,[C,B,A])

    def test_other_tabs_recorded_session_is_reserved_before_recency(self):
        row=self.scenario(sessions=3,peers=3,selected_index=1,correction='other')
        self.assertEqual(row['panes'][0]['binding']['conversation_id'],C)

    def test_current_view_index_collision_does_not_restore_an_unselected_old_layout(self):
        value=self.scenario(sessions=2,peers=2,cli_preview=True,collision=True)
        self.assertEqual(value['status'],'completed',value)
        self.assertEqual(len(value['outcomes']),1,value)
        self.assertEqual(value['outcomes'][0]['conversation_id'],A)
        self.assertEqual(value['outcomes'][0]['expected'],dict(index=1,session='fixture',title='peer0'))
