import copy
import getpass
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from codex_wake import direct_ssh
from codex_wake import direct_ssh_mux_restore as recovery
from codex_wake import direct_ssh_receiver
from codex_wake.direct_ssh_observation import persist_observation
from codex_wake.restore_history import digest
from codex_wake.shortcut_store import read, write
from codex_wake.ssh_views import ViewError


class NestedSSHTests(unittest.TestCase):
    def setUp(self):
        self.scope = dict(owner={'host':'dest'}, account='alpha')
        self.layout = dict(identity=dict(name='work', server_pid=1), windows=[
            dict(id='@3', index=4, name='first'), dict(id='@5', index=7, name='second')])
        self.ref = digest(self.layout)
        self.session = digest(self.layout['identity'])
        self.rows = [dict(connection=['127.0.0.1', str(i+2000), '127.0.0.1', '22'],
                          process={'pid':i}, tty='/dev/pts/'+str(i),
                          nested=dict(session=self.session, layout=self.ref, window=w['id']))
                     for i,w in enumerate(self.layout['windows'])]
        self.payload = dict(scope=self.scope, clients=self.rows, nested_layouts={self.ref:self.layout})

    def test_changed_layout_retained_once_and_read_only_probes_never_retain(self):
        calls = []
        def remote(config, verb, request):
            calls.append(verb)
            if verb=='inventory':
                return copy.deepcopy(self.payload)
            return dict(owner=self.scope['owner'], retained=[self.ref])
        with patch.object(direct_ssh,'query',side_effect=remote), \
                patch('codex_wake.measurements.utc_bounds',return_value=(1,2)):
            first = direct_ssh.Observations.probe(self.scope, {})
            again = direct_ssh.Observations.probe(self.scope, first)
            direct_ssh.Observations().get(self.scope)
        self.assertEqual(calls,['inventory','retain-layouts','inventory','inventory'])
        self.assertEqual(first['retained_layouts'],[self.ref])
        self.assertEqual(first['binding_times'],again['binding_times'])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            destination = root/'scope'
            persist_observation(root,destination,first)
            self.assertNotIn('nested_layouts', read(destination/'state.json')['payload'])
            path = root/'direct-ssh/layouts'/(self.ref+'.json')
            stamp = path.stat().st_mtime_ns
            persist_observation(root,destination,again)
            self.assertEqual(stamp,path.stat().st_mtime_ns)
            self.assertEqual(read(path),self.layout)

    def test_changed_generation_or_unknown_window_never_uses_a_matching_name(self):
        for key, value in [('session','0'*64),('window','@6'),('layout','1'*64)]:
            payload = copy.deepcopy(self.payload)
            payload['clients'][0]['nested'][key]=value
            with self.assertRaisesRegex(ViewError,'destination_mux_layout_unverified'):
                direct_ssh.qualify_nested(payload)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ViewError,'destination_mux_generation_changed'):
                recovery.current_window({'_directory':tmp,'owner':self.scope['owner'],'account':'alpha'},self.layout,dict(session='0'*64,window='@3'))

    def test_remote_capture_failure_keeps_verified_direct_clients(self):
        config = dict(harness={},managed_tmux={'session':'work'})
        row = dict(tty='/dev/pts/40',connection=['a','1','b','2'],process={'pid':40})
        with patch.object(direct_ssh_receiver,'scope',return_value=self.scope), \
             patch.object(direct_ssh_receiver,'_ssh_processes',return_value=[Path('/proc/40')]), \
             patch.object(direct_ssh_receiver,'client',return_value=row), \
             patch('codex_wake.direct_ssh_mux.discover',side_effect=ViewError('destination_mux_unavailable')):
            observed = direct_ssh_receiver.inventory(config)
        self.assertEqual(observed['clients'],[row])
        self.assertEqual(observed['nested_capability']['reason'],'destination_mux_unavailable')

    def test_remote_rebuild_requires_independent_retention_and_no_uncertain_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = dict(managed_tmux={'session':'work','socket':str(Path(tmp)/'sock')},_directory=tmp,**self.scope)
            request = dict(scope=self.scope,nested=self.rows[0]['nested'],rebuild=True,layout=self.layout)
            with patch.object(direct_ssh_receiver,'scope',return_value=self.scope), \
                 patch.object(recovery,'snapshot',return_value=None), \
                 patch.object(recovery,'_rebuild') as launch:
                with self.assertRaisesRegex(ViewError,'destination_saved_mux_layout_unavailable'):
                    recovery.recover(config,request,'check',Path(tmp))
                pending = recovery._directory(config)/('pending-'+self.session+'.json')
                write(pending,dict(stage='owned-unused'))
                with self.assertRaisesRegex(ViewError,'destination_mux_previous_rebuild_unverified'):
                    recovery.recover(config,request,'check',Path(tmp))
                default = recovery.recover(config,dict(request,rebuild=False),'check',Path(tmp))
                self.assertEqual(default['state'],'lost')
                launch.assert_not_called()

    @unittest.skipUnless(shutil.which('tmux'), 'tmux is required')
    def test_renamed_survivor_and_linked_window_keep_physical_identity(self):
        from codex_wake.direct_ssh_mux import snapshot
        with tempfile.TemporaryDirectory() as tmp:
            socket_path = str(Path(tmp)/'tmux.sock')
            config = dict(owner=self.scope['owner'], account=getpass.getuser(), hostname=socket.gethostname(),
                          managed_tmux=dict(session='managed',socket=socket_path), _directory=tmp)
            def tm(*args):
                subprocess.run(['tmux','-f','/dev/null','-S',socket_path,*args],capture_output=True,check=True,timeout=3)
            tm('new-session','-d','-s','managed','-n','first','/bin/sh')
            try:
                tm('new-window','-d','-t','managed:','-n','second','/bin/sh')
                layout,_ = snapshot(config)
                ref = digest(layout)
                scope = direct_ssh_receiver.scope(config)
                self.assertEqual(scope['harness'],'tmux')
                with patch.object(direct_ssh_receiver,'inventory',return_value={'nested_layouts': {ref:layout}}):
                    recovery.retain(config,dict(scope=scope,refs=[ref]))
                original = layout['identity']
                selected = dict(scope=scope, nested=dict(layout=ref, session=digest(original),window=layout['windows'][0]['id']))
                tm('rename-session','-t','managed','relocated')
                tm('new-session','-d','-s','managed','/bin/sh')
                renamed,_ = snapshot(config)
                self.assertEqual((renamed['name'],renamed['identity']),('relocated',original))
                self.assertEqual(recovery.recover(config,selected,'check',Path(tmp))['state'],'surviving')
                tm('rename-session','-t','managed','other')
                tm('link-window','-d','-s','relocated:first','-t','other:3')
                tm('kill-session','-t','relocated')
                with self.assertRaisesRegex(ViewError,'destination_mux_window_survives_in_another_session'):
                    recovery.recover(config,selected,'check',Path(tmp))
                selected['nested']['window']=layout['windows'][1]['id']
                self.assertEqual(recovery.recover(config,selected,'check',Path(tmp))['state'],'lost')
                with self.assertRaisesRegex(ViewError,'destination_mux_window_survives_in_another_session'):
                    recovery.recover(config,dict(selected,rebuild=True),'check',Path(tmp))
            finally:
                tm('kill-server')

    def test_windows_ssh_process_reports_missing_correlation(self):
        with self.assertRaisesRegex(ViewError,'windows_source_ssh_tty_correlation_unavailable'):
            direct_ssh.source(dict(executable='/host/ssh.exe',process={'pid':2}))


if __name__=='__main__':
    unittest.main()
