from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from codex_wake.environment_roster import EnvironmentRoster
from codex_wake.tab_monitor import TabMonitor


def resource(session, number, title, conversation):
    pane_id = '%' + str(number)
    return dict(target=dict(workspace=session, host='fixture', environment='posix', presentation='tmux'),
                window=dict(name=title, index=number, window_id='@' + str(number),
                            panes=[dict(pane_id=pane_id, pane_current_path='/fixture')]),
                terminal_server='/fixture/server', terminal_session=session,
                traits=dict(panes=[dict(pane_id=pane_id,
                     traits=dict(session_presence=dict(status='observed'), harness=dict(value='codex', status='observed')),
                     binding=dict(fresh=True, source='native_metadata', namespace='fixture',
                                  runtime='codex', conversation_id=conversation))]))


class RosterTest(unittest.TestCase):
    def test_cold_partial_inventory_exposes_workspace_failure(self):
        with TemporaryDirectory() as directory:
            unavailable = [dict(workspace='fixture', reason='probe_deadline')]
            result = EnvironmentRoster(directory).inventory(dict(
                status='partial', freshness='fresh', resources=[], unavailable=unavailable))
            self.assertEqual(result['sessions'], [])
            self.assertEqual(result['observation_status'], 'partial')
            self.assertEqual(result['unavailable'], unavailable)

    def test_control_census_avoids_repeat_probe_only_when_all_sessions_are_configured(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from codex_wake.roster_siblings import RosterSiblings
        from codex_wake.shortcut_store import write
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = str(root/'socket')
            write(root/'controller-tabs.json', dict(schema_version=1, workspaces=dict(
                fixture=dict(kind='tmux', socket_path=path, session_id='$0'))))
            siblings = RosterSiblings(root)
            feed = SimpleNamespace(socket=path, state='available', observed_sessions={'$0'})
            siblings.feeds = {'fixture':feed}
            with patch('codex_wake.roster_siblings.TmuxAttachmentTransport', side_effect=OSError) as probe:
                siblings.observe({}, [])
                probe.assert_not_called()
                feed.observed_sessions = {'$0','$1'}
                siblings.observe({}, [])
                probe.assert_called_once()
                probe.reset_mock()
                feed.state = 'disconnected'
                feed.observed_sessions = {'$0'}
                siblings.observe({}, [])
                probe.assert_called_once()

    def test_daemon_reuses_unchanged_projection_and_rechecks_changed_stores(self):
        from unittest.mock import patch
        from codex_wake import environment_roster, former_tabs
        with TemporaryDirectory() as tmp:
            monitor = TabMonitor(Path(tmp), clock=lambda: 100.)
            rows = [resource('main', i, str(i), str(i)) for i in range(2)]
            for i, row in enumerate(rows):
                row['projection_revision'] = 'row-'+str(i)
            frame = dict(origin='daemon', projection_revision='initial', observed_at=100.,
                         observation_scope={'host':'fixture','environment':'posix'}, workspaces=['main'])
            with patch.object(environment_roster, '_saved_row', wraps=environment_roster._saved_row) as project,                  patch.object(former_tabs, '_binding', wraps=former_tabs._binding) as binding:
                self.assertTrue(monitor._remember_former_tabs(frame, rows))
                self.assertTrue(monitor._remember_former_tabs(dict(frame, observed_at=110.), rows))
                self.assertEqual((project.call_count,binding.call_count),(2,2))
                rows[0]['window']['name'] = 'changed'
                rows[0]['projection_revision'] = 'renamed'
                frame['projection_revision'] = 'new-frame'
                self.assertTrue(monitor._remember_former_tabs(frame, rows))
                self.assertEqual((project.call_count,binding.call_count),(3,3))
                head = Path(tmp)/'environment-roster'/'latest.json'
                head.unlink()
                self.assertTrue(monitor._remember_former_tabs(frame, rows))
                self.assertTrue(head.exists())
                self.assertTrue(monitor._remember_former_tabs(dict(frame, origin='manual'), rows))
                self.assertEqual((project.call_count,binding.call_count),(5,5))

    def test_monitor_retains_changed_layout_and_unchanged_tabs_after_loss(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            monitor = TabMonitor(root, clock=lambda: 123.0)
            roster = EnvironmentRoster(root)
            one = resource('default', 1, 'first', 'conversation-A')
            two = resource('bots', 2, 'second', 'conversation-B')
            def publish(rows):
                frame = dict(resources=rows, observed_at=123., workspaces=['default', 'bots'])
                monitor.publish_observation(frame, {}, settings={'interval': 1, 'stale_after': 20})
            publish([one, two])
            first = roster.inventory()
            publish([one, two])
            self.assertEqual(len(list((roster.directory / 'states').iterdir())), 1)
            one['window']['name'] = 'renamed'
            publish([one, two])
            publish([])
            last = roster.inventory()
            self.assertNotEqual(last['selected_state'], first['selected_state'])
            tabs = [tab for s in last['sessions'] for tab in s['tabs']]
            self.assertEqual({'renamed', 'second'}, {tab['title'] for tab in tabs})
            self.assertEqual({'conversation-A','conversation-B'}, {
                t['panes'][0]['binding']['conversation_id'] for t in tabs})
            self.assertEqual(3, len(list((roster.directory / 'tabs').iterdir())))
            self.assertTrue(all(t['observation'] == 'last-known' for t in tabs))
