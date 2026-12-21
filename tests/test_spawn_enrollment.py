"""Wake-owned launch receipts and inventory at the native launch boundary."""
from contextlib import ExitStack, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from websockets.sync.server import unix_serve

from codex_wake.agent_lifecycle import spawn_command
from codex_wake.managed_inventory import ManagedInventory
from codex_wake.process import process_identity


THREAD = '00000000-0000-7000-8000-000000000920'
CLOCK = {'reason': 'authenticated_utc', 'utc': {'upper': 101, 'lower': 100},
         'counter': {'counter': 1000, 'frequency': 1000,
                     'epoch': '00000000-0000-7000-8000-000000000101', 'rate_ppm': 0}}


class SpawnEnrollmentTests(unittest.TestCase):
    def setUp(self):
        self.stack = self.enterContext(ExitStack())
        self.cwd = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.cwd / 'wake'
        self.home = self.cwd / 'home'
        self.home.mkdir()
        self.native_home = self.home
        self.socket = self.cwd / 'native.sock'
        self.endpoint = 'unix://' + str(self.socket)
        self.tmux_socket = str(self.cwd / 'tmux.sock')
        self.profiles = self.cwd / 'profiles.json'
        self.profiles.write_text(json.dumps(dict(version=1, profiles={'worker': dict(
            cwd=str(self.cwd), app_server=self.endpoint, codex_path='/bin/true',
            tmux_session='fixture', tmux_socket=self.tmux_socket,
            codex_home=str(self.home), timeout=2)})))
        self.args = SimpleNamespace(profiles=self.profiles, profile='worker',
            caller_thread_id=None, intent='fixture-spawn', name='worker',
            task='Execute fixture assignment', expires_at='2030-01-01T00:00:00Z', as_json=True)
        self.thread = dict(id=THREAD, name=None, cwd=str(self.cwd), modelProvider='fixture',
                           status={'type': 'idle'}, canAcceptDirectInput=True)
        self.effects = []
        self.snapshots = {}
        self.queue = None
        self.turns = []
        self.client = None
        self.disconnect = None
        self.server = self.enterContext(unix_serve(self.handle, str(self.socket)))
        worker = Thread(target=self.server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(self.server.shutdown)
        self.enterContext(patch('codex_wake.measurements.snapshot', return_value=CLOCK))
        self.enterContext(patch('codex_wake.measurements.utc_time', return_value=101))
        self.enterContext(patch('codex_wake.native_clock.snapshot', return_value=CLOCK))
        self.enterContext(patch('codex_wake.session_lifecycle.tmux_command', side_effect=self.tmux))
        self.enterContext(patch('codex_wake.sessions.tmux_inventory', side_effect=self.panes))
        self.enterContext(patch('codex_wake.refresh_goal.empty_composer_line', return_value=True))

    def inventory(self):
        return ManagedInventory(self.root).inspect()['agents']

    def journal(self):
        return json.loads(next((self.root / 'lifecycle').glob('*.json')).read_text())

    def invoke(self):
        output = StringIO()
        with redirect_stdout(output):
            code = spawn_command(self.args, self.root)
        return code, json.loads(output.getvalue())

    def panes(self, *_args, **_kwargs):
        if self.client is None:
            return []
        return [dict(pane_id='%4', window_id='@3', session_id='$1', session_name='fixture',
                     window_name='worker', pane_index='0', window_index='1', socket=self.tmux_socket,
                     pane_tty='/dev/fixture', pane_title=self.thread['name'],
                     pane_current_path=str(self.cwd), client_pid=self.client.pid,
                     client_start_time_ticks=process_identity(self.client.pid)['start_time_ticks'])]

    def tmux(self, _runtime, command, *args, **_kwargs):
        if command == 'has-session':
            return ''
        if command == 'new-window':
            self.effects.append(command)
            assignments = dict(item.split('=', 1) for item in shlex.split(args[-1])
                               if item.startswith(('CODEX_HOME=', 'CODEX_WAKE_LAUNCH_INTENT=')))
            self.client = subprocess.Popen(['/bin/sleep', '60'], env=os.environ | assignments)
            self.addCleanup(self.client.wait, 3)
            self.addCleanup(self.client.terminate)
            return '@3\t%4'
        return {'list-panes': '%4', 'capture-pane': 'fixture', 'display-message': '2,0'}[command]

    def handle(self, ws):
        for raw in ws:
            request = json.loads(raw)
            if 'id' not in request:
                continue
            method, params = request['method'], request['params']
            result = self.rpc(method, params)
            if method == self.disconnect:
                self.disconnect = None
                ws.close()
                return
            ws.send(json.dumps(dict(id=request['id'], result=result)))

    def rpc(self, method, params):
        if method == 'initialize':
            return {'codexHome': str(self.native_home), 'userAgent': 'fixture'}
        if method == 'thread/start':
            self.effects.append(method)
            self.snapshots[method] = self.journal(), self.inventory()
            return {'thread': self.thread}
        if method == 'thread/name/set':
            self.thread['name'] = params['name']
            return {}
        if method == 'thread/loaded/list':
            return {'data': [THREAD], 'nextCursor': None}
        if method == 'thread/read':
            return {'thread': dict(self.thread, turns=self.turns)}
        if method == 'thread/queue/add':
            self.effects.append(method)
            self.snapshots[method] = self.journal(), self.inventory()
            self.queue = dict(id='queue', clientUserMessageId=params['clientUserMessageId'],
                              input=params['input'])
            return {'queuedSubmission': self.queue}
        if method == 'thread/queue/list':
            return {'data': [self.queue] if self.queue else [], 'nextCursor': None}
        if method == 'thread/queue/start':
            self.effects.append(method)
            self.turns.append(dict(id='turn', status='completed', itemsView='full', items=[
                dict(type='userMessage', id='native-user', clientId=self.queue['clientUserMessageId'],
                     content=self.queue['input'])]))
            self.queue = None
            return {}
        if method == 'thread/turns/list':
            return {'data': self.turns, 'nextCursor': None}
        raise AssertionError('Unexpected RPC: ' + method)

    def test_inventory_is_persisted_before_native_accepts_assignment(self):
        code, receipt = self.invoke()
        self.assertEqual(code, 0, receipt)
        creation, before_creation = self.snapshots['thread/start']
        self.assertIsNone(creation['thread_id'])
        self.assertEqual(creation['uncertain_effect'], 'thread/start')
        self.assertEqual(before_creation, [])
        admission, agents = self.snapshots['thread/queue/add']
        self.assertEqual(len(agents), 1)
        self.assertEqual(agents[0]['conversation_id'], THREAD)
        self.assertTrue(agents[0]['binding_current'])
        self.assertFalse(agents[0]['grants_operations'])
        self.assertEqual(admission['enrollment']['managed_agent_id'], agents[0]['managed_agent_id'])
        self.assertEqual(admission['verified_runtime']['home'], str(self.home))
        self.assertEqual(admission['verified_runtime']['endpoint'], self.endpoint)
        self.assertEqual(receipt['execution']['execution'], 'turn_completed')

    def test_expiry_during_initial_enrollment_prevents_queue_add(self):
        self.check_expiry_during_enrollment(False)

    def test_expiry_during_repeat_enrollment_prevents_queue_start(self):
        self.check_expiry_during_enrollment(True)

    def check_expiry_during_enrollment(self, queued):
        from codex_wake.spawn_enrollment import enroll_spawn

        clock = CLOCK

        def enroll(*args):
            nonlocal clock
            result = enroll_spawn(*args)
            if (self.queue is not None) == queued:
                clock = dict(CLOCK, utc={'upper': 1893456001, 'lower': 1893456000})
            return result

        with (patch('codex_wake.spawn_enrollment.enroll_spawn', side_effect=enroll),
              patch('codex_wake.native_clock.snapshot', side_effect=lambda: clock)):
            code, receipt = self.invoke()
        self.assertEqual(code, 5, receipt['state'])
        self.assertEqual(receipt['state'], 'expired')
        self.assertEqual(receipt['reason'], 'expiry_reached')
        allowed = ['thread/start', 'new-window']
        if queued:
            allowed.append('thread/queue/add')
        self.assertEqual(self.effects, allowed)

    def test_interruption_after_creation_recovers_the_original_thread(self):
        from codex_wake.native_protocol import native_request

        def interrupt_after_reply(*args, **kwargs):
            result = native_request(*args, **kwargs)
            if args[2] == 'thread/start':
                raise SystemExit('fixture process interrupted after native reply')
            return result

        with patch('codex_wake.native_protocol.native_request', side_effect=interrupt_after_reply):
            with self.assertRaises(SystemExit):
                self.invoke()
        self.assertEqual(self.journal()['thread_id'], THREAD)
        self.assertEqual(self.journal()['state'], 'awaiting_preflight')
        self.assertEqual(self.inventory(), [])
        code, receipt = self.invoke()
        self.assertEqual(code, 0, receipt['state'])
        self.assertEqual(receipt['thread_id'], THREAD)
        self.assertEqual(self.effects, ['thread/start', 'new-window', 'thread/queue/add', 'thread/queue/start'])
        self.assertEqual(len(self.inventory()), 1)
        self.assertEqual(len(self.turns), 1)

    def test_ambiguous_creation_is_held_without_placeholder_or_replay(self):
        self.disconnect = 'thread/start'
        code, interrupted = self.invoke()
        self.assertEqual(code, 5)
        self.assertEqual(interrupted['uncertain_effect'], 'thread/start')
        self.assertIsNone(interrupted['thread_id'])
        code, repeated = self.invoke()
        self.assertEqual(code, 5)
        self.assertEqual(repeated['reason'], 'thread_creation_outcome_unknown')
        self.assertEqual(self.inventory(), [])
        self.assertEqual(self.effects, ['thread/start'])

    def test_interruption_after_acceptance_reconciles_input_and_execution_once(self):
        self.disconnect = 'thread/queue/add'
        code, interrupted = self.invoke()
        self.assertEqual(code, 5)
        self.assertEqual(interrupted['uncertain_effect'], 'thread/queue/add')
        self.assertEqual(self.queue['clientUserMessageId'], interrupted['submission_id'])
        self.assertEqual(self.turns, [])
        before = self.inventory()
        self.disconnect = 'thread/queue/start'
        code, accepted = self.invoke()
        self.assertEqual(code, 5)
        self.assertEqual(accepted['assignment_input']['state'], 'accepted')
        self.assertEqual(accepted['assignment_input']['client_message_id'], interrupted['submission_id'])
        self.assertNotIn('execution', accepted)
        self.assertEqual(accepted['uncertain_effect'], 'thread/queue/start')
        code, confirmed = self.invoke()
        self.assertEqual(code, 0)
        self.assertEqual(confirmed['execution']['execution'], 'turn_completed')
        self.assertEqual(confirmed['execution']['turn_id'], 'turn')
        self.assertEqual(confirmed['enrollment']['managed_agent_id'], before[0]['managed_agent_id'])
        self.assertEqual(len(self.inventory()), 1)
        self.assertEqual(len(self.turns), 1)
        self.assertEqual(self.invoke()[1], confirmed)
        self.assertEqual(self.effects, ['thread/start', 'new-window', 'thread/queue/add', 'thread/queue/start'])

    def test_enrollment_policy_blocks_assignment(self):
        ManagedInventory(self.root).configure('operator_only')
        code, refused = self.invoke()
        self.assertEqual(code, 5)
        self.assertEqual(refused['reason'], 'policy_denied')
        self.assertEqual(self.effects, ['thread/start', 'new-window'])
        self.assertEqual(self.inventory(), [])

    def test_suppression_after_accepted_input_prevents_queue_start(self):
        self.disconnect = 'thread/queue/add'
        self.assertEqual(self.invoke()[0], 5)
        managed = self.inventory()[0]['managed_agent_id']
        ManagedInventory(self.root).set_enrollment(managed, enabled=False)
        code, refused = self.invoke()
        self.assertEqual(code, 5)
        self.assertEqual(refused['reason'], 'enrollment_suppressed')
        self.assertEqual(refused['assignment_input']['state'], 'accepted')
        self.assertEqual(self.effects, ['thread/start', 'new-window', 'thread/queue/add'])
        self.assertEqual(self.turns, [])

    def test_changed_native_home_blocks_enrollment_and_assignment(self):
        tmux = self.tmux

        def change_home(runtime, command, *args, **kwargs):
            output = tmux(runtime, command, *args, **kwargs)
            if command == 'new-window':
                self.native_home = self.cwd / 'other-home'
                self.native_home.mkdir()
            return output

        with patch('codex_wake.session_lifecycle.tmux_command', side_effect=change_home):
            code, refused = self.invoke()
        self.assertEqual(code, 5)
        self.assertEqual(refused['reason'], 'launch_runtime_changed')
        self.assertEqual(self.effects, ['thread/start', 'new-window'])
        self.assertEqual(self.inventory(), [])
