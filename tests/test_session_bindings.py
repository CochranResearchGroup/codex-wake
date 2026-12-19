"""Public native session binding and retained-history contract."""
import unittest
from codex_wake.sessions import build_snapshot

A = '01a25d06-adf8-79b0-b9f2-2f1b0ee296ed'
B = '01a25d06-b017-7f81-8e7c-cdc6aedb2b8e'


def pane(title, identifier='%1', pid=123):
    return dict(socket='/private/tmux.sock', session_id='$1', session_name='default',
                window_id='@1', window_index='1', window_name='Shared', pane_id=identifier,
                pane_index='0', pane_title=title, pane_current_path='/work', pane_tty='/dev/pts/1',
                client_pid=pid, client_start_time_ticks='456', evidence='process_generation')


def view(identifier=A, *, panes=None, threads=None):
    return build_snapshot(threads or [dict(id=A, name='Shared', cwd='/work', status=dict(type='idle')),
                                      dict(id=B, name='Shared', cwd='/work', status=dict(type='idle'))],
                          panes or [pane(identifier[:29]+'...')],
                          dict(app_server=dict(availability='available', home='/private/codex', endpoint='unix:///private/native.sock'),
                               tmux=dict(availability='available')))


class IdentityBindingTests(unittest.TestCase):
    def test_displayed_id_disambiguates_same_name_and_directory(self):
        snapshot = view()
        bound = [row for row in snapshot['sessions'] if row['attachments'] and row['thread_id']]
        self.assertEqual([row['thread_id'] for row in bound], [A])
        self.assertEqual(bound[0]['binding_status'], 'identity_matched')


if __name__ == '__main__': unittest.main()


class RetainedBindingTests(unittest.TestCase):
    def test_uncertain_observation_retains_last_confirmed_identity(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from codex_wake.session_bindings import BindingHistory
        scope = dict(host='fixture', environment='linux', home='/private/codex',
                     endpoint='unix:///private/native.sock', server='/private/tmux.sock', server_generation='birth')
        with TemporaryDirectory() as directory:
            store = BindingHistory(Path(directory))
            saved = store.observe(view(), scope=scope)['bindings'][0]
            unknown = view(panes=[pane('Shared')])
            result = store.observe(unknown, scope=scope)['bindings'][0]
            self.assertEqual(result['state'], 'unknown')
            self.assertEqual(result['last_confirmed_conversation_id'], A)
            self.assertEqual(store.history(saved['attachment_key'])['events'][-1]['conversation_id'], A)


class BindingContractTests(unittest.TestCase):
    def test_mirrors_switches_and_renames_keep_independent_histories(self):
        from tempfile import TemporaryDirectory
        from codex_wake.session_bindings import BindingHistory
        scope = dict(host='fixture', environment='linux', home='/private/codex',
                     endpoint='unix:///private/native.sock', server='/private/tmux.sock', server_generation='birth')
        with TemporaryDirectory() as directory:
            store = BindingHistory(directory)
            peers = [pane(A[:29]+'...'), dict(pane(A[:29]+'...', '%2', 124),window_id='@2')]
            first = store.observe(view(panes=peers),scope=scope)['bindings']
            self.assertEqual([r['conversation_id'] for r in first], [A,A])
            for r in first:self.assertEqual(len(store.history(r['attachment_key'])['events']),1)
            peers[0].update(pane_title=B[:29]+'...',window_name='Renamed',window_index='9')
            store.observe(view(panes=peers),scope=scope)
            store.observe(view(panes=peers),scope=scope)
            current = store.list()['bindings']
            changed = next(r for r in current if r['location']['pane_id']=='%1')
            self.assertEqual(changed['conversation_id'],B)
            self.assertEqual(changed['location']['window_name'],'Renamed')
            self.assertEqual([e['conversation_id'] for e in store.history(changed['attachment_key'])['events']],[B,A])
            mirror = next(r for r in current if r['location']['pane_id']=='%2')
            self.assertEqual(len(store.history(mirror['attachment_key'])['events']),1)

    def test_conflicts_and_legacy_evidence_do_not_confirm(self):
        from tempfile import TemporaryDirectory
        from codex_wake.session_bindings import BindingHistory
        scope = dict(host='fixture', environment='linux', home='/private/codex',
                     endpoint='unix:///private/native.sock', server='/private/tmux.sock', server_generation='birth')
        duplicate = A[:-1]+('f' if A[-1]!='f' else 'e')
        cases = [view(panes=[dict(pane(A),status_conversation_id=B)]),
                 view(threads=[dict(id=A,name='Shared',cwd='/work'),dict(id=duplicate,name='Other',cwd='/work')]),
                 view(panes=[pane('Shared')]),
                 view(panes=[pane(A,pid=None)])]
        with TemporaryDirectory() as directory:
            store=BindingHistory(directory)
            for snapshot in cases:
                result=store.observe(snapshot,scope=scope)['bindings']
                self.assertTrue(all(row['state']!='confirmed' for row in result))
            with self.assertRaisesRegex(ValueError,'binding_home_changed'):
                store.observe(view(),scope=dict(scope,home='/other/codex'))

    def test_source_loss_and_client_replacement_remain_distinct_history(self):
        from tempfile import TemporaryDirectory
        from codex_wake.session_bindings import BindingHistory
        scope=dict(host='fixture',environment='linux',home='/private/codex',endpoint='unix:///private/native.sock',server='/private/tmux.sock',server_generation='birth')
        with TemporaryDirectory() as directory:
            store=BindingHistory(directory)
            first=store.observe(view(),scope=scope)['bindings'][0]
            snapshot=view();snapshot['complete']=False
            store.observe(snapshot,scope=scope)
            uncertain=store.show(first['attachment_key'])['binding']
            self.assertEqual(uncertain['state'],'unknown')
            self.assertEqual(uncertain['last_confirmed_conversation_id'],A)
            replacement=view(panes=[dict(pane(B),client_start_time_ticks='789',launch_conversation_id=B)])
            store.observe(replacement,scope=scope)
            events=store.history(first['attachment_key'])['events']
            self.assertEqual([e['process']['start_ticks'] for e in events],['789','456','456'])
            self.assertEqual(events[0]['conversation_id'],B)

    def test_public_saved_operations_use_one_retained_model(self):
        from tempfile import TemporaryDirectory
        from codex_wake.session_bindings import BindingHistory
        from codex_wake.session_binding_cli import request, binding_tools
        scope=dict(host='fixture',environment='linux',home='/private/codex',endpoint='unix:///private/native.sock',server='/private/tmux.sock',server_generation='birth')
        with TemporaryDirectory() as directory:
            BindingHistory(directory).observe(view(),scope=scope)
            result=request(directory,'list',saved=True)
            self.assertFalse(result['live_verified'])
            key=result['bindings'][0]['attachment_key']
            self.assertEqual(request(directory,'show',saved=True,selector=key)['binding']['conversation_id'],A)
            self.assertEqual(request(directory,'history',selector=key)['events'][0]['conversation_id'],A)
            self.assertEqual(request(directory,'list',saved=True,home='/other/codex')['bindings'],[])
            self.assertEqual(set(binding_tools()),{'wake_environment_discovery_bindings_list','wake_environment_discovery_bindings_show','wake_environment_discovery_bindings_history'})


class ClientBirthIdentityTests(unittest.TestCase):
    def test_new_client_cannot_inherit_predecessor_title_as_confirmation(self):
        from tempfile import TemporaryDirectory
        from codex_wake.session_bindings import BindingHistory
        scope=dict(host='fixture',environment='linux',home='/private/codex',endpoint='unix:///private/native.sock',server='/private/tmux.sock',server_generation='birth')
        with TemporaryDirectory() as directory:
            store=BindingHistory(directory)
            original=store.observe(view(),scope=scope)['bindings'][0]
            inherited=view(panes=[dict(pane(A,pid=789),client_start_time_ticks='999',launch_conversation_id=B)])
            first=store.observe(inherited,scope=scope)['bindings'][0]
            self.assertEqual(first['state'],'unknown')
            self.assertEqual(first['reason'],'client_identity_not_refreshed')
            self.assertEqual(first['last_confirmed_conversation_id'],A)
            actual=view(panes=[dict(pane(B,pid=789),client_start_time_ticks='999',launch_conversation_id=B)])
            self.assertEqual(store.observe(actual,scope=scope)['bindings'][0]['state'],'confirmed')
            switched=view(panes=[dict(pane(A,pid=789),client_start_time_ticks='999',launch_conversation_id=B)])
            self.assertEqual(store.observe(switched,scope=scope)['bindings'][0]['conversation_id'],A)
            self.assertEqual(store.show(original['attachment_key'])['binding']['process']['pid'],789)

    def test_bare_new_process_waits_for_post_birth_identity_change(self):
        from tempfile import TemporaryDirectory
        from codex_wake.session_bindings import BindingHistory
        scope=dict(host='fixture',environment='linux',home='/private/codex',endpoint='unix:///private/native.sock',server='/private/tmux.sock',server_generation='birth')
        with TemporaryDirectory() as directory:
            store=BindingHistory(directory)
            store.observe(view(),scope=scope)
            inherited=view(panes=[dict(pane(A,pid=789),client_start_time_ticks='999')])
            self.assertEqual(store.observe(inherited,scope=scope)['bindings'][0]['state'],'unknown')
            self.assertEqual(store.observe(inherited,scope=scope)['bindings'][0]['state'],'unknown')
            fresh=view(panes=[dict(pane(B,pid=789),client_start_time_ticks='999')])
            result=store.observe(fresh,scope=scope)['bindings'][0]
            self.assertEqual(result['state'],'confirmed')
            self.assertEqual(result['conversation_id'],B)
