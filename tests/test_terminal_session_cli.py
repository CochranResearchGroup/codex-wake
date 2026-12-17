import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from codex_wake.controller_tabs import ControllerTabs
from codex_wake.tab_commands import command
from codex_wake.terminal_session_cli import select_workspace


class SessionCliTests(unittest.TestCase):
    def test_readable_and_json_public_cli(self):
        with tempfile.TemporaryDirectory() as d:
            tabs=ControllerTabs(Path(d),workspaces={},host='test',environment='fixture')
            tabs.execute('tabs.session.create',{'name':'bots'})
            for structured in (False,True):
                out=io.StringIO()
                with contextlib.redirect_stdout(out):
                    status=command(SimpleNamespace(wake_root=d,tab_command='session-list',arguments={},as_json=structured),owner=tabs)
                self.assertEqual(status,0)
                self.assertIn('"sessions"' if structured else 'HEALTH / ACTIVITY',out.getvalue())
                self.assertIn('bots',out.getvalue())

    def test_exact_current_context_and_noninteractive_candidates(self):
        class Owner:
            def execute(self,*unused):
                return {'sessions':[dict(id='a',name='same',server='/tmp/a',backend='tmux',state='running',workspace='one',snapshot={'session_id':'$2'}),dict(id='b',name='same',server='/tmp/b',backend='tmux',state='running',workspace='two',snapshot={'session_id':'$2'})]}
        with patch.dict(os.environ,{'TMUX':'/tmp/b,123,2'}):
            self.assertEqual(select_workspace(Owner()),'two')
        with self.assertRaises(ValueError) as error:
            select_workspace(Owner(),'same',interactive=False)
        self.assertEqual(len(error.exception.candidates),2)
        self.assertEqual(select_workspace(Owner(),'same',server='/tmp/a'),'one')

    def test_generated_parser_exposes_session_alias(self):
        import argparse
        from codex_wake.tab_organization_commands import register_parser
        parser=argparse.ArgumentParser()
        register_parser(parser.add_subparsers(dest='command'))
        args=parser.parse_args(['tabs','show','--session','bots','--server','/tmp/private','--json'])
        self.assertEqual(args.session_selector,'bots')
        self.assertEqual(args.session_server,'/tmp/private')
        self.assertTrue(args.as_json)

    def test_current_context_from_real_private_tmux(self):
        import subprocess
        with tempfile.TemporaryDirectory(prefix='wake-532-context-') as d:
            tabs=ControllerTabs(Path(d),workspaces={},host='test',environment='fixture')
            record=tabs.execute('tabs.session.create',{'name':'current','start':True})['session']
            sock=record['server']
            try:
                tabs.execute('tabs.session.create',{'name':'other','start':True})
                native=record['snapshot']['session_id'].lstrip('$')
                with patch.dict(os.environ,{'TMUX':sock+',123,'+native}):
                    self.assertEqual(select_workspace(tabs),record['workspace'])
            finally:
                subprocess.run(['tmux','-S',sock,'kill-server'],capture_output=True)

    def test_current_context_follows_a_tab_moved_to_another_session(self):
        import subprocess
        with tempfile.TemporaryDirectory(prefix='wake-moved-context-') as d:
            tabs=ControllerTabs(Path(d),workspaces={},host='test',environment='fixture')
            origin=tabs.execute('tabs.session.create',{'name':'origin','start':True})['session']
            sock=origin['server']
            try:
                destination=tabs.execute('tabs.session.create',{'name':'destination','start':True})['session']
                self.assertEqual(destination['server'],sock)
                def tmux(*argv):
                    return subprocess.run(['tmux','-S',sock,*argv],capture_output=True,text=True,check=True).stdout.strip()
                window,pane=tmux('new-window','-d','-t',origin['snapshot']['session_id']+':','-P','-F','#{window_id} #{pane_id}').split()
                tmux('move-window','-d','-s',window,'-t',destination['snapshot']['session_id']+':')
                # tmux never rewrites TMUX inside a pane; it still names the birth session.
                stale=sock+',123,'+origin['snapshot']['session_id'].lstrip('$')
                with patch.dict(os.environ,{'TMUX':stale,'TMUX_PANE':pane}):
                    self.assertEqual(select_workspace(tabs),destination['workspace'])
                with patch.dict(os.environ,{'TMUX':stale,'TMUX_PANE':'%999999'}):
                    self.assertEqual(select_workspace(tabs),origin['workspace'])
                # A window linked into both sessions stays with the session the caller is in.
                tmux('link-window','-d','-s',window,'-t',origin['snapshot']['session_id']+':')
                for session in (origin,destination):
                    current=sock+',123,'+session['snapshot']['session_id'].lstrip('$')
                    with patch.dict(os.environ,{'TMUX':current,'TMUX_PANE':pane}):
                        self.assertEqual(select_workspace(tabs),session['workspace'])
            finally:
                subprocess.run(['tmux','-S',sock,'kill-server'],capture_output=True)

