"""Public Wake launch provenance and retry contract."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


class LaunchIntentTests(unittest.TestCase):
    def test_new_launch_intent_is_durable_without_invented_conversation(self):
        from codex_wake.session_launches import LaunchJournal
        with TemporaryDirectory() as directory:
            journal=LaunchJournal(directory)
            record=journal.begin('new-tab',home='/private/codex',endpoint='unix:///private/native.sock',
                                 intended_attachment=dict(server='/private/tmux.sock',session='default',name='worker',cwd='/work'))
            self.assertEqual(record['status'],'pending')
            self.assertIsNone(record['requested_conversation_id'])
            retained=LaunchJournal(directory).show('new-tab')
            self.assertEqual(retained['intent'],'new-tab')
            self.assertEqual(retained['phase'],'prepared')


if __name__=='__main__':unittest.main()


class LaunchRetryTests(unittest.TestCase):
    def test_pending_attempt_is_reused_without_collapsing_distinct_mirrors(self):
        from codex_wake.session_launches import LaunchJournal
        with TemporaryDirectory() as directory:
            journal=LaunchJournal(directory)
            parameters=dict(home='/private/codex',endpoint='unix:///private/native.sock',
                            intended_attachment=dict(server='/private/tmux.sock',session='default',name='worker',cwd='/work'))
            first=journal.begin('first',**parameters)
            self.assertEqual(journal.begin(None,**parameters)['intent'],'first')
            mirror=dict(parameters,intended_attachment=dict(parameters['intended_attachment'],slot='second-view'))
            second=journal.begin('second',**mirror)
            self.assertNotEqual(first['intent'],second['intent'])
            self.assertEqual(len(journal.list()),2)
            with self.assertRaisesRegex(ValueError,'scope_changed'):
                journal.begin('first',**dict(parameters,home='/different/codex'))
            journal.advance('first','failed',reason='preflight_rejected')
            self.assertNotEqual(journal.begin(None,**parameters)['intent'],'first')

    def test_ambiguous_legacy_retry_never_invents_another_intent(self):
        from codex_wake.session_launches import LaunchJournal
        with TemporaryDirectory() as directory:
            journal=LaunchJournal(directory)
            parameters=dict(home='/private/codex',endpoint='unix:///private/native.sock',
                            intended_attachment=dict(server='/private/tmux.sock',session='default',name='worker',cwd='/work'))
            journal.begin('first',**parameters)
            journal.begin('second',**parameters)
            with self.assertRaisesRegex(ValueError,'launch_pending_ambiguous'):
                journal.begin(None,**parameters)
            self.assertEqual(len(journal.list()),2)

    def test_pending_and_failed_intents_do_not_replace_confirmed_binding(self):
        from codex_wake.session_launches import LaunchJournal,annotate_bindings
        from codex_wake.session_bindings import BindingHistory
        from test_session_bindings import view,A,B
        scope=dict(host='fixture',environment='linux',home='/private/codex',endpoint='unix:///private/native.sock',server='/private/tmux.sock',server_generation='birth')
        with TemporaryDirectory() as directory:
            bindings=BindingHistory(directory)
            current=bindings.observe(view(),scope=scope)
            launches=LaunchJournal(directory)
            launches.begin('new-work',home=scope['home'],endpoint=scope['endpoint'],requested_conversation_id=B,
                           intended_attachment=dict(server=scope['server'],session='default',name='Shared',cwd='/work'))
            enriched=annotate_bindings(directory,current,home=scope['home'])
            self.assertEqual(enriched['bindings'][0]['conversation_id'],A)
            self.assertEqual(enriched['launch_intents'][0]['status'],'pending')
            launches.advance('new-work','failed',reason='preflight_rejected')
            self.assertEqual(annotate_bindings(directory,current,home=scope['home'])['launch_intents'][0]['status'],'failed')
            self.assertEqual(len(bindings.history(current['bindings'][0]['attachment_key'])['events']),1)
            self.assertEqual(annotate_bindings(directory,dict(bindings=[]),home='/other/codex')['launch_intents'],[])


class NativeStoreBindingTests(unittest.TestCase):
    def test_private_store_identity_is_distinct_from_daemon_metadata(self):
        from codex_wake.session_bindings import BindingHistory
        from test_session_bindings import view,A
        snapshot=view()
        snapshot['sources'].pop('app_server')
        snapshot['sources']['native_store']=dict(home='/private/codex',availability='available')
        scope=dict(host='fixture',environment='linux',home='/private/codex',endpoint='native-store:///private/codex',server='/private/tmux.sock',server_generation='birth')
        with TemporaryDirectory() as directory:
            store=BindingHistory(directory)
            binding=store.observe(snapshot,scope=scope)['bindings'][0]
            self.assertEqual(binding['conversation_id'],A)
            self.assertEqual(binding['evidence'],'client_identity_and_native_store')
            snapshot['sources']['native_store']['availability']='unavailable'
            self.assertEqual(store.observe(snapshot,scope=scope)['bindings'][0]['state'],'unknown')
            snapshot['sources']['app_server']=dict(home='/different/codex',availability='available')
            with self.assertRaisesRegex(ValueError,'binding_home_changed'):
                store.observe(snapshot,scope=scope)


class RegisteredTitleLaunchTests(unittest.TestCase):
    def test_registered_identity_title_survives_foreground_launcher(self):
        import hashlib,io,json
        from codex_profiles.build_channels import Build,run_build
        class Foreground(io.StringIO):
            def isatty(self):return True
        with TemporaryDirectory() as directory:
            root=Path(directory);home=root/'codex';home.mkdir()
            native=root/'native'
            native.write_text('#!/usr/bin/env python3\nimport json,os,sys\nopen(os.environ["CODEX_HOME"]+"/seen.json","w").write(json.dumps(sys.argv[1:]))\n')
            native.chmod(0o700)
            build=Build('modded',native,hashlib.sha256(native.read_bytes()).hexdigest(),'fixture','fixture','synthetic')
            (home/'config.toml').write_text('[tui]\nterminal_title=["thread","session-id"]\n')
            self.assertEqual(run_build(build,home,'fixture',[],output=Foreground()),0)
            self.assertNotIn('tui.terminal_title=[]',json.loads((home/'seen.json').read_text()))
            (home/'config.toml').write_text('[tui]\nterminal_title=["thread"]\n')
            self.assertEqual(run_build(build,home,'fixture',[],output=Foreground()),0)
            self.assertIn('tui.terminal_title=[]',json.loads((home/'seen.json').read_text()))
