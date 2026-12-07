"""Finite monitored tmux jobs preserve argv, private descriptors, and deadlines."""
from concurrent.futures import ThreadPoolExecutor
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from codex_wake.tab_tmux_launcher import TmuxCommandLauncher


@unittest.skipUnless(sys.platform.startswith('linux') and os.path.isdir('/dev/shm') and os.access('/bin/bash', os.X_OK), 'Linux launcher required')
class TmuxLaunchTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.command = self.root / 'tmux'
        self.command.write_text('#!' + sys.executable + '\n' + """
import json, os, signal, sys, time
from pathlib import Path
if sys.argv[1] == 'wait':
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    Path(sys.argv[2]).write_text(str(os.getpid()))
    time.sleep(10)
if sys.argv[1] == 'fail':
    print('ordinary output')
    print('ordinary error', file=sys.stderr)
    sys.exit(7)
fds = [fd for fd in os.listdir('/proc/self/fd') if int(fd) > 2 and os.path.exists('/proc/self/fd/' + fd)]
print(json.dumps([os.getpid(), os.getppid(), sys.argv[1:], fds]))
""")
        self.command.chmod(0o700)
        self.stack.enter_context(patch.dict(os.environ, {'PATH': str(self.root)}))
        self.launcher = self.stack.enter_context(TmuxCommandLauncher())

    def run_args(self, args):
        return json.loads(self.launcher.run(args, time.monotonic() + 5).stdout)

    def test_finite_processes_exact_argv_and_serialized_concurrent_replies(self):
        # Larger than a pipe buffer, including characters that have shell meaning.
        args = ['title\n; $HOME "foo" café', '', 'x' * 40000, 'y' * 40000]
        with ThreadPoolExecutor(max_workers=3) as pool:
            outputs = list(pool.map(self.run_args, [args, ['next'], ['another']]))
        pid = self.launcher.process.pid
        self.assertEqual(self.launcher.status(), dict(owned_pid=pid, starts=1, completed=3))
        self.assertEqual(os.fstat(self.launcher.arguments.fileno()).st_size, 0)
        self.assertEqual(os.fstat(self.launcher.output.fileno()).st_size, 0)
        self.assertEqual(os.fstat(self.launcher.errors.fileno()).st_size, 0)
        self.assertEqual(len({row[0] for row in outputs}), 3)
        self.assertTrue(all(row[1] == pid and row[3] == [] for row in outputs))
        self.assertEqual([row[2] for row in outputs], [args, ['next'], ['another']])
        self.stack.close()
        self.assertFalse(Path('/proc', str(pid)).exists())
        self.assertTrue(all(not Path('/proc', str(row[0])).exists() for row in outputs))

    def test_timeout_reaps_descendant_and_preserves_next_command(self):
        marker = self.root / 'running'
        with self.assertRaises(subprocess.TimeoutExpired):
            self.launcher.run(['wait', str(marker)], time.monotonic() + .5)
        child = int(marker.read_text())
        self.assertFalse(Path('/proc', str(child)).exists())
        self.assertEqual(self.run_args(['next'])[2], ['next'])
        with self.assertRaises(subprocess.CalledProcessError) as failed:
            self.launcher.run(['fail'], time.monotonic() + 3)
        self.assertEqual((failed.exception.returncode, failed.exception.stdout, failed.exception.stderr),
                         (7, 'ordinary output\n', 'ordinary error\n'))
        marker.unlink()
        with self.assertRaises(subprocess.TimeoutExpired):
            self.launcher.run(['wait', str(marker)], time.monotonic() - 1)
        self.assertFalse(marker.exists())

    def test_partial_frame_is_never_submitted(self):
        self.run_args(['warm'])
        backing = self.launcher.arguments
        broken = Mock(wraps=backing)
        chunks = []
        def partial(data):
            if chunks:
                raise OSError('staged frame interrupted')
            chunks.append(1)
            return backing.write(data[:1])
        broken.write.side_effect = partial
        self.launcher.arguments = broken
        marker = self.root / 'should-never-run'
        with self.assertRaisesRegex(OSError, 'staged frame interrupted'):
            self.launcher.run(['wait', str(marker)], time.monotonic() + 2)
        self.assertFalse(marker.exists())
        self.assertEqual(self.run_args(['recovered'])[2], ['recovered'])

    def test_environment_change_and_relative_path_use_current_cwd(self):
        marker = self.root / 'shell-started'
        startup = self.root / 'startup'
        startup.write_text(f'echo unsafe > {marker}\n')
        with patch.dict(os.environ, BASH_ENV=str(startup)):
            self.run_args(['first'])
        self.assertFalse(marker.exists())
        old = self.launcher.process.pid
        with contextlib.chdir(self.root), patch.dict(os.environ, PATH='.'):
            self.assertEqual(self.run_args(['relative'])[2], ['relative'])
        self.assertFalse(Path('/proc', str(old)).exists())
        with patch.dict(os.environ, PATH=str(self.root / 'missing')):
            self.assertIsNone(self.launcher.run(['-V'], time.monotonic() + 1))

    def test_background_inventory_and_finite_jobs_share_bounded_launch_gate(self):
        from codex_wake.direct_ssh_observation import MonitorObservations
        scheduler = MonitorObservations()
        entered, release = threading.Event(), threading.Event()
        def observe(*args):
            with scheduler.local.launch_gate:
                entered.set()
                self.assertTrue(release.wait(5))
        with tempfile.TemporaryFile() as lease, patch('codex_wake.direct_ssh_observation.observe', side_effect=observe):
            with scheduler.background():
                self.launcher.resource_gate = scheduler.launch_gate
                scheduler._start(self.root, 'fixture', 'user', 'scope', lease.fileno())
                try:
                    self.assertTrue(entered.wait(2))
                    with self.assertRaises(subprocess.TimeoutExpired):
                        self.launcher.run(['blocked'], time.monotonic() + .05)
                    self.assertIsNone(self.launcher.process)
                finally:
                    release.set()
            self.assertEqual(self.run_args(['after-inventory'])[2], ['after-inventory'])
            marker = self.root / 'timed-job'
            with self.assertRaises(subprocess.TimeoutExpired):
                self.launcher.run(['wait', str(marker)], time.monotonic() + .3)
            self.assertTrue(scheduler.launch_gate.acquire(blocking=False))
            scheduler.launch_gate.release()
            self.assertFalse(Path('/proc', marker.read_text()).exists())

    def test_gate_wait_rechecks_socket_generation_before_submission(self):
        import socket
        from codex_wake.tab_organization import TmuxTransport, TabError
        path = self.root / 'tmux.socket'
        first = self.stack.enter_context(socket.socket(socket.AF_UNIX))
        first.bind(str(path))
        transport = TmuxTransport(path, '$0')
        gate = threading.Lock()
        self.launcher.resource_gate = gate
        gate.acquire()
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(transport.command, time.monotonic() + 3, 'display-message',
                                     launcher=self.launcher)
                try:
                    until = time.monotonic() + 1
                    while not self.launcher.lock.locked() and time.monotonic() < until:
                        time.sleep(.005)
                    self.assertTrue(self.launcher.lock.locked())
                    path.unlink()
                    second = self.stack.enter_context(socket.socket(socket.AF_UNIX))
                    second.bind(str(path))
                finally:
                    gate.release()
                with self.assertRaises(TabError) as error:
                    future.result(timeout=2)
                self.assertEqual(error.exception.code, 'workspace_changed')
                self.assertIsNone(self.launcher.process)
        finally:
            if gate.locked():
                gate.release()
