"""Root poll read budget and canonical wake visibility."""
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from codex_wake.daemon import poll_once
from codex_wake.records import archive_record, cancel_record, find_record, write_record
from codex_wake.recurring_schedules import ScheduleStore, poll_schedules
from codex_wake.signal_records import signal_journal_path
from codex_wake.signal_store import SQLiteSignalModule
from codex_wake.signals import SourceReconcileResult


NOW = datetime.fromtimestamp(2_000_000_000, UTC)
CLOCK = {
    'utc': {'lower': NOW.timestamp(), 'upper': NOW.timestamp(),
            'status': 'network', 'sources': ['fixture-a', 'fixture-b']},
    'counter': None,
}


def register(root, *, start_at):
    with patch('codex_wake.sessions.observe', return_value={'complete': False, 'sessions': []}):
        return ScheduleStore(root).register({
            'idempotency_key': 'wake-read-budget',
            'thread_id': '11111111-1111-4111-8111-111111111111',
            'prompt': 'Inspect result',
            'session_mode': 'background',
            'cadence': {'kind': 'interval', 'seconds': 3600, 'start_at': start_at},
            'end': {'kind': 'count', 'count': 2},
            'missed': {'policy': 'latest', 'max_lateness_seconds': 3600},
            'overlap': {'policy': 'queue', 'limit': 1},
            'delivery_window_seconds': 60,
        }, codex_path=sys.executable)


@contextmanager
def count_record_reads(paths):
    reads = Counter()
    open_path = Path.open

    def record_read(path, mode='r', *args, **kwargs):
        if path in paths and mode.startswith('r'):
            reads[path] += 1
        return open_path(path, mode, *args, **kwargs)

    with patch.object(Path, 'open', record_read):
        yield reads


class WakePollRecordReadsTests(unittest.TestCase):
    def test_pending_native_wake_does_not_rescan_unrelated_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            schedule = register(root, start_at='2033-05-18T03:33:20Z')
            poll_schedules(root, CLOCK, include_receipts=False)
            ScheduleStore(root).path(schedule['id']).unlink()
            history = write_record(root, {'id': 'unrelated', 'schema_version': 8,
                                          'status': 'submitted'})
            early = {**CLOCK, 'utc': {**CLOCK['utc'], 'lower': NOW.timestamp() - 1,
                                      'upper': NOW.timestamp() - 1}}
            with (count_record_reads({history}) as reads,
                  patch('codex_wake.native_clock.snapshot', return_value=early)):
                result = poll_once(root, NOW, dispatch=False)
            self.assertEqual(result.pending, 1)
            self.assertLessEqual(reads[history], 1)

    def test_root_poll_reads_unrelated_history_at_most_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            register(root, start_at='2033-05-18T04:33:20Z')
            history = {
                write_record(root, {'id': f'legacy-{index}', 'schema_version': 1,
                                    'status': 'submitted'})
                for index in range(8)
            } | {
                write_record(root, {'id': f'wake_intent_{index:032x}', 'schema_version': 8,
                                    'status': 'submitted'})
                for index in range(8)
            }
            with (count_record_reads(history) as reads,
                  patch('codex_wake.native_clock.snapshot', return_value=CLOCK)):
                result = poll_once(root, NOW, dispatch=False)

            self.assertEqual(result.checked, 0)
            self.assertLessEqual(sum(reads.values()), len(history))

    def test_completed_legacy_occurrence_does_not_force_history_scan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            schedule = register(root, start_at='2033-05-18T04:33:20Z')
            store = ScheduleStore(root)
            value = store.read(schedule['id'])
            write_record(root, {'id': 'legacy-completed', 'schema_version': 1,
                                'status': 'submitted'})
            archived = archive_record(root, 'legacy-completed', now=NOW)
            history = write_record(root, {'id': 'unrelated-history', 'schema_version': 1,
                                          'status': 'submitted'})
            value['occurrences'] = [{'wake_id': 'legacy-completed', 'state': 'completed'}]
            store.save(value)

            with (count_record_reads({archived, history}) as reads,
                  patch('codex_wake.native_clock.snapshot', return_value=CLOCK)):
                result = poll_once(root, NOW, dispatch=False)

            self.assertEqual(result.checked, 0)
            self.assertEqual(store.read(schedule['id'])['occurrences'], value['occurrences'])
            self.assertEqual(reads[archived], 0)
            self.assertLessEqual(reads[history], 1)

    def test_new_scheduled_occurrence_is_evaluated_in_its_emitting_poll(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            schedule = register(root, start_at='2033-05-18T03:33:20Z')
            with patch('codex_wake.native_clock.snapshot', return_value=CLOCK):
                result = poll_once(root, NOW, dispatch=False)

            self.assertEqual(result.checked, 1)
            self.assertEqual(result.fired, 1)
            occurrence = ScheduleStore(root).read(schedule['id'])['occurrences'][0]
            self.assertEqual(find_record(root, occurrence['wake_id']).record['status'], 'firing')

    def test_unchanged_schedule_child_is_read_at_most_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            schedule = register(root, start_at='2033-05-18T03:33:20Z')
            poll_schedules(root, CLOCK)
            store = ScheduleStore(root)
            wake_id = store.read(schedule['id'])['occurrences'][0]['wake_id']
            child = cancel_record(root, wake_id, now=NOW)

            with (count_record_reads({child}) as reads,
                  patch('codex_wake.native_clock.snapshot', return_value=CLOCK)):
                result = poll_once(root, NOW, dispatch=False)

            self.assertEqual(result.checked, 0)
            self.assertEqual(store.read(schedule['id'])['occurrences'][0]['state'], 'cancelled')
            self.assertLessEqual(reads[child], 1)

    def test_same_path_cancellation_between_phases_excludes_old_pending_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            schedule = register(root, start_at='2033-05-18T03:33:20Z')
            poll_schedules(root, CLOCK)
            occurrence = ScheduleStore(root).read(schedule['id'])['occurrences'][0]
            wake_id = occurrence['wake_id']
            original = find_record(root, wake_id)
            self.assertEqual(original.record['status'], 'pending')

            class CancellationSource:
                published = None

                def reconcile(self, module, now, limits):
                    self.published = cancel_record(root, wake_id, now=NOW)
                    return SourceReconcileResult('fixture', 1, 1, 0)

            source = CancellationSource()
            runtime = SQLiteSignalModule(signal_journal_path(root), lease_clock=lambda: NOW)
            with patch('codex_wake.native_clock.snapshot', return_value=CLOCK):
                result = poll_once(
                    root, NOW, dispatch=False, signal_runtime=runtime, signal_runners=(source,),
                )

            self.assertEqual(source.published, original.path)
            self.assertEqual(result.checked, 0)
            self.assertEqual(result.fired, 0)
            self.assertEqual(find_record(root, wake_id).record['status'], 'cancelled')

    def test_schedule_still_observes_a_legacy_child_after_archival(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            schedule = register(root, start_at='2033-05-18T03:33:20Z')
            poll_schedules(root, CLOCK)
            store = ScheduleStore(root)
            value = store.read(schedule['id'])
            wake_id = value['occurrences'][0]['wake_id']
            original = find_record(root, wake_id)
            # Older child files are not necessarily schema 8 or in pending/.
            write_record(root, {'id': wake_id, 'schema_version': 1, 'status': 'cancelled'})
            original.path.unlink()
            archived = archive_record(root, wake_id, now=NOW)
            evidence = archived.read_bytes()

            with patch('codex_wake.native_clock.snapshot', return_value=CLOCK):
                result = poll_once(root, NOW, dispatch=False)

            self.assertEqual(result.checked, 0)
            self.assertEqual(archived.read_bytes(), evidence)
            occurrence = store.read(schedule['id'])['occurrences'][0]
            self.assertEqual(occurrence['state'], 'archived')
