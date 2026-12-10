"""Continuous observer publishes the same durable public binding history."""
import tempfile
import unittest
from unittest.mock import patch
from codex_wake.sessions import build_snapshot
from codex_wake.session_bindings import BindingHistory
from codex_wake.session_binding_observer import BindingObserver

A='01a25d06-adf8-79b0-b9f2-2f1b0ee296ed'
B='01a25d06-b017-7f81-8e7c-cdc6aedb2b8e'
SCOPE=dict(host='fixture',environment='linux',home='/private/home',endpoint='unix:///private/native',server='/private/tmux',server_generation='birth')

def snapshot(identifier=A):
    pane=dict(window_id='@1',pane_id='%1',client_pid=1,client_start_time_ticks='4',pane_title=identifier,pane_current_path='/work',window_name='Shared')
    return build_snapshot([dict(id=x,cwd='/work',name='Shared') for x in (A,B)],[pane],dict(app_server=dict(availability='available',home=SCOPE['home'],endpoint=SCOPE['endpoint']),tmux=dict(availability='available')))

class BindingObserverTests(unittest.TestCase):
    def test_resume_without_event_disconnect_restart_and_reconnect_are_durable(self):
        with tempfile.TemporaryDirectory() as root, patch('codex_wake.session_binding_observer._scope',return_value=SCOPE):
            observer=BindingObserver(root,servers=[SCOPE['server']])
            observer.observe(snapshot(),SCOPE['server'])
            store=BindingHistory(root);key=store.list()['bindings'][0]['attachment_key']
            observer.unavailable(SCOPE['endpoint'])
            self.assertNotEqual(store.show(key)['binding']['state'],'confirmed')
            self.assertEqual(store.show(key)['binding']['last_confirmed_conversation_id'],A)
            # An already-loaded thread switches while feed is disconnected; no event replay.
            observer.observe(snapshot(B),SCOPE['server'])
            self.assertEqual(store.show(key)['binding']['conversation_id'],B)
            count=len(store.history(key)['events'])
            observer.observe(snapshot(B),SCOPE['server'])
            self.assertEqual(len(store.history(key)['events']),count)
            restarted=BindingObserver(root,servers=[SCOPE['server']])
            self.assertNotEqual(store.show(key)['binding']['state'],'confirmed')
            restarted.observe(snapshot(B),SCOPE['server'])
            self.assertEqual(store.show(key)['binding']['conversation_id'],B)
            self.assertEqual(store.show(key)['binding']['location']['window_name'],'Shared')
