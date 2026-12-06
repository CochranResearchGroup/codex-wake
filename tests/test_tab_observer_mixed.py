"""Scheduling through the normal observer tick for a mixed local/SSH workspace."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from codex_wake.tab_observation import ObservationCache
from codex_wake.tab_observer import TabObserver


class MixedObserverTests(unittest.TestCase):
    def test_mixed_frames_confirm_live_sources_and_keep_full_reconciliation(self):
        with tempfile.TemporaryDirectory() as directory:
            self.check_mixed_ticks(Path(directory))

    def check_mixed_ticks(self, tmp_path):
        now = [0.]
        cache = ObservationCache(tmp_path, monotonic=lambda: now[0])
        owner = SimpleNamespace(observation_cache=cache, workspaces={})
        observer = TabObserver(tmp_path, owner=owner, monotonic=lambda: now[0])
        transport = SimpleNamespace(available=True, value={'windows': []})
        owner.workspaces['w'] = dict(kind='tmux', transport=transport, socket_path='/unused', session_id='$0')
        feed = Mock()
        feed.poll.return_value = []
        feed.status.return_value = {'epoch': 'first'}
        observer.tmux['w'] = feed
        observer.epochs['tmux:w'] = 'first'
        observer.sequences['tmux:w'] = 1
        observer.tmux_factory = lambda *args, **kwargs: feed
        rows = {}
        remote = dict(status='observed', alias='dest')
        for index in range(50):
            pid = 1000 + index
            process = dict(pid=pid, start_ticks=index, boot_id='boot')
            raw = dict(pid=pid, pane_id=f'%{index}', pane_title=f'title {index}', pane_current_path='/cwd')
            window = dict(window_id=f'@{index}', panes=[raw])
            transport.value['windows'].append(window)
            pane = dict(pane_id=raw['pane_id'], processes=[process], process_complete=True,
                        traits=dict(activity=dict(source_available=True, status='observed', value='idle')))
            if index < 46:
                pane.update(binding={'fresh': True}, native_endpoint='unix:///native')
                program = 'codex'
            else:
                pane['direct_ssh'] = remote
                program = 'ssh'
            rows[pid] = [dict(process=process, executable='/usr/bin/' + program, argv=[program, 'dest'])]
            observer.resources.append(dict(target=dict(workspace='w'), window=window,
                                           presentation_source=dict(available=True), traits=dict(panes=[pane])))
        observer.last_inventory = 0.
        def full(deadline):
            observer.last_inventory = now[0]
        observer._inventory = Mock(side_effect=full)
        cache.unchanged_processes = Mock(side_effect=lambda pid, deadline: rows.get(pid))
        def tick(second, *, deadline=None):
            now[0] = second
            return observer.tick(deadline=deadline, materialize=False)['observer']
        with patch('codex_wake.direct_ssh.discover', return_value=remote) as discover:
            tick(4)
            assert discover.call_count == 0
            status = tick(5)
            assert status['costs']['scoped_confirmations'] == 1
            assert cache.unchanged_processes.call_count == 50 and discover.call_count == 4
            assert len({id(call.kwargs['routes']) for call in discover.call_args_list}) == 1
            tick(6)
            assert discover.call_count == 4
            tick(30)
            observer._inventory.assert_called_once_with(32)
            # Changed child, including an exec below a retained native shell.
            rows.pop(1000)
            tick(35)
            assert observer._inventory.call_count == 2
            rows[1000] = [dict(process=observer.resources[0]['traits']['panes'][0]['processes'][0])]
            # Lost remote authority and exhausted tick budgets trigger a full scan that tick.
            discover.return_value = {'status': 'stale'}
            tick(40)
            assert observer._inventory.call_count == 3
            discover.return_value = remote
            tick(45, deadline=44)
            observer._inventory.assert_called_with(44)
            # An unqualified plain tab stays on ordinary five-second discovery.
            pane = observer.resources[0]['traits']['panes'][0]
            binding = pane.pop('binding')
            count = discover.call_count
            tick(50)
            assert discover.call_count == count and observer._inventory.call_count == 5
            pane['binding'] = binding
            # New, renamed, or moved pane metadata uses normal event reconciliation.
            changed = dict(window_id='@0', panes=[dict(pid=1000, pane_id='%0', pane_title='changed', pane_current_path='/new')])
            feed.poll.return_value = [dict(kind='update', epoch='first', sequence=2,
                                          data=dict(snapshot=dict(windows=[changed])))]
            tick(51)
            assert observer._inventory.call_count == 6
            # Metadata loss (sequence gap) and a replacement server both force full scans.
            feed.poll.return_value[0]['sequence'] = 4
            tick(52)
            assert observer._inventory.call_count == 7 and not transport.available
            feed.poll.return_value = [dict(kind='baseline', epoch='second', sequence=1,
                                          data=dict(snapshot=dict(windows=[changed])))]
            tick(53)
            assert observer._inventory.call_count == 8 and transport.available

    def test_five_renames_keep_other_window_projections_and_fence_all_targets(self):
        from codex_wake.tab_format_monitor import semantic_revision

        with tempfile.TemporaryDirectory() as directory:
            owner = SimpleNamespace(observation_cache=ObservationCache(directory), workspaces={})
            observer = TabObserver(directory, owner=owner)
            rows = [
                dict(target=dict(workspace='w', generation='first'),
                     lifecycle_target=dict(workspace='w', generation='first'),
                     window=dict(window_id=f'@{i}', name=str(i), panes=[dict(pane_current_path='/initial')]),
                     server_generation='server', presentation_source=dict(epoch='native', available=True))
                for i in range(50)
            ]
            observer.resources = rows

            def tick():
                observer._projection_dirty = observer._all_revisions_dirty = True
                # Reconcile the populated producer rows, without a native fixture.
                observer.last_inventory = observer.monotonic()
                observer.tick(materialize=False)
                return ([row['projection_revision'] for row in rows],
                        [semantic_revision(row, trusted=True) for row in rows])

            initial, previous = tick()
            for i, row in enumerate(rows):
                row['target']['generation'] = row['lifecycle_target']['generation'] = 'next'
                if i < 5:
                    row['window']['name'] += '-changed'
            changed, current = tick()
            self.assertTrue(all(old != new for old, new in zip(initial, changed)))
            self.assertEqual([i for i in range(50) if previous[i] != current[i]], list(range(5)))
            rows[1]['window']['panes'][0]['pane_current_path'] = '/moved'
            rows[2]['server_generation'] = 'new-server'
            rows[3]['presentation_source']['epoch'] = 'new-epoch'
            rows[4]['presentation_source']['available'] = False
            _, fenced = tick()
            self.assertEqual([i for i in range(50) if current[i] != fenced[i]], [1, 2, 3, 4])
