"""Disposable tmux and native protocol peer, no real account or provider."""
from contextlib import redirect_stdout
from datetime import UTC, datetime
from io import StringIO
import json
import os
from pathlib import Path
import shlex
import signal
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from websockets.sync.server import unix_serve
from codex_wake.cli import run
from codex_wake.managed_inventory import ManagedInventory
from codex_wake.records import all_records
from codex_wake.session_permissions import PermissionStore, Principal
from codex_wake.unified_wakes import WakeControls
from codex_wake.wake_policy import _write
from test_recurring_schedules import request, THREAD
from test_wake_session_modes import CLOCK


CLIENT = r"""
import ctypes, json, os, signal, sys
from pathlib import Path
root = Path(__file__).parent
args = sys.argv[1:]
if args[0] == 'queue':
    thread = args[args.index('--thread')+1]
    message = args[args.index('--message')+1]
    with (root/'input').open('a') as stream:
        print(json.dumps([thread, message]), file=stream)
    if (root/'withhold-ack').exists():
        signal.pause()
    print('Queued message 20000000-0000-4000-a000-000000000001 for thread ' + thread + '.')
else:
    assert args[0] == 'resume'
    thread = args[args.index('--remote')-1]
    assert ctypes.CDLL(None).prctl(15, b'codex', 0, 0, 0) == 0
    print('\033]2;Demo | '+thread+'\007', flush=True)
    print('Conversation '+thread, flush=True)
    with (root/'clients').open('a') as stream:
        print(os.getpid(), thread, file=stream)
    signal.pause()
"""

POLL = """
import sys,json
from pathlib import Path
from unittest.mock import patch
from codex_wake.daemon import poll_once
clock = json.loads(sys.argv[2])
with patch('codex_wake.native_clock.snapshot', return_value=clock), patch(
        'codex_wake.measurements.snapshot', return_value=clock):
    poll_once(Path(sys.argv[1]))
"""


@unittest.skipUnless(sys.platform == 'linux' and shutil.which('tmux'), 'requires Linux tmux')
class LiveRecoveryAcceptance(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ))
        os.environ.pop('CODEX_WAKE_MESSAGE_DB_DSN', None)
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='cw-')))
        self.root = self.base/'state'
        self.home = self.base/'home'
        self.home.mkdir(mode=0o700)
        self.socket = str(self.base/'tmux')
        self.endpoint = 'unix://' + str(self.base/'app')
        self.client = self.base/'codex'
        self.client.write_text('#!' + sys.executable + '\n' + CLIENT)
        self.client.chmod(0o700)
        self.clock = dict(CLOCK, reason='authenticated_utc', valid_for_ns=1000000000,
            counter=dict(epoch='c357309d-c209-4467-b757-e1488e6b1aaa',
                         counter=1000, frequency=1000, rate_ppm=0))
        self.enterContext(patch.dict(os.environ, {'TMUX':self.socket+',1,0', 'HOME':str(self.home),
            'CODEX_HOME':str(self.home), 'XDG_CONFIG_HOME':str(self.home/'config'),
            'XDG_STATE_HOME':str(self.home/'state')}))
        for name in ['native_clock.snapshot', 'measurements.snapshot']:
            self.enterContext(patch('codex_wake.'+name, return_value=self.clock))
        self.enterContext(patch('codex_wake.signal_records.probe_managed_reader_capability')
                          ).return_value.schema_versions = [8,9]
        self.enterContext(patch('codex_wake.monitor.read_monitor_health', return_value=dict(mode='loop',
            reader_capabilities=['wake_session_modes_v1','native_file_until_event_v1','recurring_schedules_v1'])))
        self.principal = Principal(THREAD)
        PermissionStore(self.root).configure(dict(version=1), Principal('owner','operator'), expected_revision=0)
        _write(self.root/'controller-tabs.json', dict(schema_version=1, workspaces=dict(
            demo=dict(kind='byobu', socket_path=self.socket, session_id='$0'))))
        server = unix_serve(self.handle, str(self.base/'app'))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)
        self.addCleanup(self.tmux, 'kill-server', check=False)
        self.tmux('new-session','-d','-s','demo','-n','Demo','-c',str(self.base),
                  shlex.join([str(self.client),'resume',THREAD,'--remote',self.endpoint]))
        self.wait_for(lambda: self.loaded() and THREAD in self.tmux('list-panes','-F','#{pane_title}'))

    def wait_for(self, predicate):
        end = time.monotonic() + 5
        while not predicate():
            if time.monotonic() > end:
                self.fail('terminal state did not settle')
            time.sleep(.03)

    def wait_for_supervisor(self, process, health, predicate):
        # A fresh interpreter, worker and restored client can outlast a pane
        # transition. Observe the actual effect and fail early on service exit.
        end = time.monotonic() + 30
        while not predicate():
            if process.poll() is not None or time.monotonic() >= end:
                progress = json.loads(health.read_text()) if health.exists() else {}
                states = [item.record['status'] for item in all_records(self.root, include_archive=True)]
                self.fail(f'supervisor exit={process.returncode}, last poll={progress.get("checked_at")}, '
                          f'poll error={bool(progress.get("last_error"))}, wakes={states}')
            time.sleep(.03)

    def tmux(self, *args, check=True):
        return subprocess.run(['tmux','-f','/dev/null','-S',self.socket,*args],
                              capture_output=True, check=check, timeout=5, text=True).stdout.strip()

    def loaded(self):
        path = self.base/'clients'
        if not path.exists():
            return False
        pid = path.read_text().splitlines()[-1].split()[0]
        return (Path('/proc')/pid/'exe').exists()

    def handle(self, ws):
        for raw in ws:
            packet = json.loads(raw)
            if 'id' not in packet:
                continue
            method = packet['method']
            if method == 'initialize':
                value = dict(codexHome=str(self.home))
            elif method == 'thread/loaded/list':
                value = dict(data=[THREAD] if self.loaded() else [])
            elif method == 'thread/read':
                self.assertEqual(packet['params']['threadId'], THREAD)
                value = dict(thread=dict(id=THREAD, name='Demo', cwd=str(self.base),
                    modelProvider='fixture', canAcceptDirectInput=True,
                    status=dict(type='idle' if self.loaded() else 'notLoaded')))
            elif method in ('thread/queue/list','thread/turns/list','thread/items/list'):
                value = dict(data=[], nextCursor=None)
            else:
                ws.send(json.dumps(dict(id=packet['id'], error=dict(code=-32601, message='unsupported'))))
                continue
            ws.send(json.dumps(dict(id=packet['id'], result=value)))

    def poll(self):
        subprocess.run([sys.executable, '-B','-c',POLL,str(self.root),json.dumps(self.clock)],
                       check=True, timeout=60)

    def boot_supervisor(self):
        from tests.stable_time_fixture import stable_time_fixture
        from codex_wake.monitor import monitor_health_path
        from codex_wake.supervisor import build_supervisor_config, enroll_root, render_supervisor_unit
        from codex_wake.supervisor_recovery import recovery_tick

        origin = datetime.fromtimestamp(self.clock['utc']['lower'], UTC)
        clock_config = self.enterContext(stable_time_fixture(utc_origin=origin))
        cli = self.base / 'wake-cli'
        cli.write_text('#!/bin/sh\nexec ' + shlex.quote(sys.executable)
                       + ' -B -m codex_wake.entrypoint "$@"\n')
        cli.chmod(0o700)
        config = build_supervisor_config(codex_wake_path=str(cli), interval=0.2,
            registry_dir=self.base / 'registry', state_dir=self.base / 'supervisor')
        enroll_root(wake_root=self.root, registry_dir=config.registry_dir, root_id='fixture',
                    now=origin)
        inflight = config.state_dir / 'inflight'
        inflight.mkdir(parents=True)
        (inflight / 'previous.json').write_text(json.dumps({
            'root_id': 'fixture', 'wake_root': str(self.root), 'token': 'boot-interrupted',
            'recovery_schema': 1,
        }))
        command = next(line.split('=', 1)[1] for line in render_supervisor_unit(config).splitlines()
                       if line.startswith('ExecStart='))
        log = self.enterContext((self.base / 'supervisor.log').open('w'))

        def activate():
            process = subprocess.Popen(shlex.split(command), stdin=subprocess.DEVNULL,
                stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                env=dict(os.environ, CODEX_WAKE_STABLE_TIME_CONFIG=str(clock_config)))
            def stop():
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait(timeout=5)
            self.addCleanup(stop)
            return process

        started = []
        def restart(argv, *, check=True):
            self.assertEqual(argv, ['systemctl', '--user', 'restart', config.name])
            started.append(activate())
            return subprocess.CompletedProcess(argv, 0, '', '')

        manager = SimpleNamespace(run=restart)
        now = origin.timestamp()
        with patch('codex_wake.measurements.utc_bounds', return_value=(now, now)):
            result = recovery_tick(config, runner=manager)
            self.assertEqual(result['status'], 'suspect', result)
        with patch('codex_wake.measurements.utc_bounds', return_value=(now+60, now+60)):
            result = recovery_tick(config, runner=manager)
            self.assertEqual(result['status'], 'recovering', result)
            self.assertNotIn('restart_error', result)
        process, = started
        return config, process, activate, monitor_health_path(
            self.root, config.state_dir.parent / 'monitors')

    def register(self, recurring):
        if recurring:
            owner = WakeControls(self.root, principal=self.principal, codex_path=str(self.client),
                                 endpoint=self.endpoint)
            receipt = owner.execute('wakes.schedules.register', dict(request=request(session_mode='reopen_live')))
        else:
            out = StringIO()
            with redirect_stdout(out):
                run(['--wake-root',str(self.root),'native','file','--json','--session-mode','reopen_live',
                     '--observation-policy','until_event_or_cancel','--wake-lifetime','persistent',
                     '--idempotency-key','demo','--codex-path',str(self.client),'--endpoint',self.endpoint,
                     THREAD,str(self.base/'done'),'--','Check status'], permission_principal=self.principal)
            receipt = json.loads(out.getvalue())
        self.assertTrue(receipt['armed'], receipt.get('restoration'))
        return receipt

    def exercise(self, recurring):
        self.register(recurring)
        origin, = ManagedInventory(self.root).inspect()['agents']
        if recurring:
            self.tmux('new-window','-d','-n','Neighbor','-c',str(self.base),'sleep 120')
            self.tmux('kill-window','-t','demo:0')
            self.tmux('move-window','-s','demo:1','-t','demo:0')
        else:
            self.tmux('kill-server')
        self.wait_for(lambda: not self.loaded())
        (self.base/'done').touch()
        config, process, activate, health = self.boot_supervisor()

        def submitted():
            return any(item.record['status'] == 'submitted'
                       for item in all_records(self.root, include_archive=True))

        self.wait_for_supervisor(process, health, submitted)
        found, = all_records(self.root, include_archive=True)
        self.wait_for_supervisor(process, health, health.exists)
        receipt = config.state_dir / 'reconciled' / 'boot-interrupted.json'
        self.assertEqual(json.loads(receipt.read_text())['recovery'], 'record_scoped')
        process.terminate()
        self.assertEqual(process.wait(timeout=5), 0)
        previous = json.loads(health.read_text())['checked_at']
        restarted = activate()
        self.wait_for_supervisor(restarted, health,
            lambda: json.loads(health.read_text())['checked_at'] != previous)
        self.assertEqual(json.loads(health.read_text())['source'], 'supervisor')
        retained, = all_records(self.root, include_archive=True)
        self.assertEqual(retained.record['native_delivery'], found.record['native_delivery'])
        lines = (self.base/'clients').read_text().splitlines()
        self.assertEqual([line.split()[1] for line in lines], [THREAD, THREAD])
        agent, = ManagedInventory(self.root).inspect()['agents']
        self.assertEqual(agent['managed_agent_id'], origin['managed_agent_id'])
        self.assertEqual(agent['process']['pid'], int(lines[-1].split()[0]))
        self.assertNotEqual(agent['process'], origin['process'])
        pane = agent['attachments'][0]['pane_id']
        self.assertIn('Conversation '+THREAD, self.tmux('capture-pane','-p','-t',pane))
        self.assertEqual(self.tmux('display-message','-p','-t',pane,
            '#{session_name}:#{window_name}:#{@codex_wake_restoration_pending}'), 'demo:Demo:1')
        if recurring:
            self.assertEqual(self.tmux('display-message','-p','-t','demo:0','#{window_name}'), 'Neighbor')
            self.assertNotEqual(agent['attachments'][0]['window_index'], '0')
        entry, = (self.base/'input').read_text().splitlines()
        recipient, prompt = json.loads(entry)
        self.assertEqual(recipient, THREAD)
        self.assertIn('WAKE_TRIGGER_ID='+found.record['id'], prompt)
        self.assertIn('WAKE_NATIVE_SUBMISSION_ID='+found.record['native_delivery']['submission_id'], prompt)

    def test_lost_server(self):
        self.exercise(False)

    def test_closed_tab(self):
        self.exercise(True)

    def test_interruption_during_acknowledgement_holds_original_submission(self):
        self.register(False)
        (self.base / 'done').touch()
        (self.base / 'withhold-ack').touch()
        config, process, activate, health = self.boot_supervisor()
        received = self.base / 'input'
        self.wait_for_supervisor(process, health, lambda: received.exists() and received.read_text().endswith('\n'))
        original, = all_records(self.root)
        self.assertEqual(original.record['native_delivery']['state'], 'uncertain')
        admission_path, = (config.state_dir / 'inflight').glob('*.json')
        admission = json.loads(admission_path.read_text())
        os.killpg(process.pid, signal.SIGKILL)
        self.assertEqual(process.wait(timeout=5), -signal.SIGKILL)
        (self.base / 'withhold-ack').unlink()

        restarted = activate()
        self.wait_for_supervisor(restarted, health, health.exists)

        def unresolved():
            item, = all_records(self.root)
            return item.record['native_delivery'].get('reconciliation', {}).get('state') == 'unresolved'

        self.wait_for_supervisor(restarted, health, unresolved)
        retained, = all_records(self.root)
        receipt = config.state_dir / 'reconciled' / (admission['token'] + '.json')
        self.assertEqual(json.loads(receipt.read_text())['recovery'], 'record_scoped')
        self.assertEqual(retained.record['id'], original.record['id'])
        self.assertEqual(retained.record['scheduling_intent'], original.record['scheduling_intent'])
        delivery = retained.record['native_delivery']
        self.assertEqual(delivery['state'], 'uncertain')
        self.assertEqual(delivery['submission_id'], original.record['native_delivery']['submission_id'])
        entry, = (self.base / 'input').read_text().splitlines()
        recipient, prompt = json.loads(entry)
        self.assertEqual(recipient, THREAD)
        self.assertIn('WAKE_NATIVE_SUBMISSION_ID=' + delivery['submission_id'], prompt)

    def test_moved_live_tab_is_reused(self):
        self.register(False)
        self.tmux('move-window', '-s', 'demo:0', '-t', 'demo:4')
        self.tmux('rename-window', '-t', 'demo:4', 'Moved')
        (self.base/'done').touch()
        self.poll()
        self.assertEqual(self.tmux('list-windows', '-F', '#{window_index}:#{window_name}'), '4:Moved')
        self.assertEqual(len((self.base/'clients').read_text().splitlines()), 1)
        self.assertEqual(len((self.base/'input').read_text().splitlines()), 1)

    def test_changed_declared_socket_cannot_launch(self):
        self.register(False)
        self.tmux('kill-server')
        self.wait_for(lambda: not self.loaded())
        other = str(self.base/'other')
        _write(self.root/'controller-tabs.json', dict(schema_version=1, workspaces=dict(
            demo=dict(kind='byobu', socket_path=other, session_id='$0'))))
        (self.base/'done').touch()
        self.poll()
        found, = all_records(self.root)
        self.assertEqual(found.record['status'], 'pending')
        self.assertEqual(len((self.base/'clients').read_text().splitlines()), 1)
        self.assertFalse((self.base/'input').exists())
        self.assertFalse(Path(other).exists())

    def test_cancelled_schedule_does_not_restore(self):
        receipt = self.register(True)
        owner = WakeControls(self.root, principal=self.principal)
        owner.execute('wakes.schedules.cancel', dict(schedule_id=receipt['id'], expected_revision=1))
        self.tmux('kill-server')
        self.wait_for(lambda: not self.loaded())
        self.poll()
        self.assertFalse((self.base/'input').exists())
        self.assertEqual(len((self.base/'clients').read_text().splitlines()), 1)
