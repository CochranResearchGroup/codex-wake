"""Host prompt events enroll without inspecting text or requiring a tool call."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import fcntl
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from codex_wake.hook import main
from codex_wake.managed_inventory import InventoryError, ManagedInventory
from codex_wake.turn_enrollment import ensure_enrollment
from test_managed_inventory import THREAD, SUCCESSOR, NOW, observation


class FirstTurnTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'codex-wake/lifecycle'
        self.event = dict(hook_event_name='UserPromptSubmit', session_id=THREAD,
                          turn_id='turn-1', cwd='/fixture/repo', prompt='ordinary prompt')

    def submit(self, sample, *, environment=None, **changes):
        if environment is None:
            environment = {'XDG_STATE_HOME': str(self.root.parents[1]),
                           'CODEX_WAKE_WAKE_ROOT': str(self.root)}
        with (patch.dict(os.environ, environment),
              patch('sys.stdin', io.StringIO(json.dumps(dict(self.event, **changes)))),
              patch('sys.stdout', new_callable=io.StringIO) as output,
              patch('codex_wake.managed_inventory_commands.RuntimeObserver') as observer,
              patch('codex_wake.measurements.snapshot', return_value=NOW),
              patch('codex_wake.measurements.utc_time', return_value=NOW)):
            observer.return_value.return_value = sample
            self.assertEqual(main(), 0)
            self.assertEqual(output.getvalue(), '')

    def agents(self):
        code = ('import json,sys; from codex_wake.managed_inventory import ManagedInventory; '
                'print(json.dumps(ManagedInventory(sys.argv[1],now=lambda:1792872000.).inspect()["agents"]))')
        return json.loads(subprocess.check_output([sys.executable, '-B', '-c', code, str(self.root)]))

    def test_first_ordinary_turn_and_replay(self):
        self.assertFalse(self.root.exists())
        self.submit(observation())
        first, = self.agents()
        self.assertEqual(first['conversation_id'], THREAD)
        self.assertEqual(first['enrollment'], 'enrolled')
        self.submit(observation())
        self.assertEqual(self.agents(), [first])
        ManagedInventory(self.root, now=lambda: NOW).set_enrollment(first['managed_agent_id'], enabled=False)
        self.submit(observation(), turn_id='turn-2')
        self.assertEqual(self.agents()[0]['enrollment'], 'suppressed')

    def test_cli_readback_uses_verified_workspace_or_explicit_host_root(self):
        workspace = self.root.parents[1] / 'workspace'
        workspace.mkdir()
        source = Path(__file__).resolve().parents[1] / 'src'
        for override in (None, self.root.parents[1] / 'explicit-wake'):
            with self.subTest(override=override), patch.dict(os.environ):
                for key in ('CODEX_WAKE_WAKE_ROOT', 'CODEX_WAKE_LIFECYCLE_ROOT'):
                    os.environ.pop(key, None)
                if override is not None:
                    os.environ['CODEX_WAKE_WAKE_ROOT'] = str(override)
                self.submit(observation(root=str(workspace)), environment={}, cwd=str(workspace))
                code = ('from codex_wake.cli import run; '
                        'raise SystemExit(run(["agents", "list", "--json"]))')
                output = subprocess.check_output([sys.executable, '-B', '-c', code],
                    cwd=workspace, env=os.environ | {'PYTHONPATH': str(source)})
                agent, = json.loads(output)['agents']
                self.assertEqual(agent['conversation_id'], THREAD)
                self.assertEqual(agent['enrollment'], 'enrolled')
                root = override or workspace / '.codex/wake'
                self.assertTrue((root / 'managed-inventory/inventory.json').is_file())

    def test_native_attachment_verified_without_a_tool_call(self):
        from test_managed_inventory_commands import Reader
        from test_session_bindings import pane
        from codex_wake.sessions import build_snapshot
        endpoint = 'unix:///fixture/server'
        thread = dict(id=THREAD, cwd='/fixture/repo', name='Shared', status={'type': 'active'})
        from codex_wake.process import process_identity
        client = dict(pane('Shared', pid=os.getpid()), pane_current_path=thread['cwd'],
                      client_start_time_ticks=process_identity(os.getpid())['start_time_ticks'])
        sources = dict(app_server=dict(availability='available', home='/fixture/codex',
                                       endpoint=endpoint), tmux=dict(availability='available'))
        clock = dict(reason='authenticated_utc', valid_for_ns=1000000000, utc=dict(status='network', upper=NOW, lower=NOW), counter=dict(
            epoch='c357309d-c209-4467-b757-e1488e6b1aaa', counter=1000, frequency=1000, rate_ppm=0))
        with (patch.dict(os.environ, {'CODEX_WAKE_WAKE_ROOT': str(self.root)}),
              patch('codex_wake.shared_app_server.SharedAppServerReader', Reader),
              patch('codex_wake.shared_app_server.locate_shared_endpoint', return_value=endpoint),
              patch('codex_wake.sessions.observe', side_effect=lambda **_: build_snapshot(
                  [thread], [client], sources)),
              patch('codex_wake.process.codex_client_scope', return_value=True),
              patch('codex_wake.sessions.revalidate_attachment', return_value=True),
              patch('codex_wake.measurements.snapshot', return_value=clock),
              patch('codex_wake.measurements.utc_time', return_value=NOW)):
            for title, count in [('Shared', 0), ('Shared | ' + THREAD, 1)]:
                client['pane_title'] = title
                with patch('sys.stdin', io.StringIO(json.dumps(self.event))):
                    self.assertEqual(main(), 0)
                self.assertEqual(len(self.agents()), count)

    def test_busy_inventory_does_not_block_prompt(self):
        inventory = ManagedInventory(self.root, now=lambda: NOW)
        with ThreadPoolExecutor(max_workers=1) as worker:
            with os.fdopen(os.open(inventory.lock_path, os.O_RDWR | os.O_CREAT, 0o600), 'w') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                result = worker.submit(self.submit, observation())
                result.result(timeout=1)
        self.assertEqual(self.agents(), [])
        self.submit(observation())
        self.assertEqual(len(self.agents()), 1)

    def test_concurrent_first_observations_do_not_enroll_two_accounts(self):
        gap = Barrier(2)
        refresh = ManagedInventory.refresh_attachment

        def race(inventory, sample, **kwargs):
            result = refresh(inventory, sample, **kwargs)
            if result['status'] == 'not_enrolled':
                gap.wait(timeout=3)
            return result

        def enroll(namespace):
            try:
                return ensure_enrollment(self.root, observation(namespace=namespace))['enrollment']
            except InventoryError as error:
                return error.code

        with (patch.object(ManagedInventory, 'refresh_attachment', race),
              patch('codex_wake.measurements.snapshot', return_value=NOW),
              patch('codex_wake.measurements.utc_time', return_value=NOW),
              ThreadPoolExecutor(max_workers=2) as worker):
            self.assertCountEqual(worker.map(enroll, ['account-a', 'account-b']),
                                  ['enrolled', 'identity_changed'])
        self.assertEqual(len(self.agents()), 1)

    def test_conflicting_or_incomplete_events(self):
        self.submit(observation(), turn_id=None)
        self.submit(observation(), thread_id=SUCCESSOR)
        self.submit(observation(), cwd='/elsewhere')
        self.submit(observation(SUCCESSOR))
        self.submit(observation(state='ambiguous'))
        self.assertEqual(self.agents(), [])
