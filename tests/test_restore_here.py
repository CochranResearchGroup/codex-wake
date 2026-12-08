"""Invoking-tab selection through the real restore CLI and terminal context."""
import json
import os
import shlex
import shutil
import time
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class RestoreHereTests(unittest.TestCase):
    def test_without_a_terminal_context_reports_an_actionable_selection_error(self):
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
            env.pop('TMUX', None)
            env.pop('TMUX_PANE', None)
            result = subprocess.run([sys.executable, '-m', 'codex_wake.entrypoint',
                                     '--wake-root', directory, 'restore', '--here', '--preview', '--json'],
                                    env=env, text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 2)
            value = json.loads(result.stdout)
            self.assertEqual(value['status'], 'invalid_selection')
            self.assertIn('invoking', value['reason'].lower())
            self.assertFalse((Path(directory) / 'environment-roster/recovery').exists())

    def test_conflicting_here_selectors_are_rejected_before_terminal_discovery(self):
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
            env.pop('TMUX', None)
            env.pop('TMUX_PANE', None)
            for conflicting in (['1'], ['--all'], ['--title', 'Example'], ['--session', 'Example'],
                                ['--history'], ['--abandon']):
                with self.subTest(conflicting=conflicting):
                    result = subprocess.run([sys.executable, '-m', 'codex_wake.entrypoint',
                                             '--wake-root', directory, 'restore', '--here', *conflicting, '--json'],
                                            env=env, text=True, capture_output=True, timeout=10)
                    self.assertEqual(result.returncode, 2)
                    value = json.loads(result.stdout)
                    self.assertIn('cannot be combined', value['reason'])
            self.assertFalse((Path(directory) / 'environment-roster/recovery').exists())

    @unittest.skipUnless(shutil.which('tmux'), 'tmux required')
    def test_here_reports_the_invoking_tab_even_when_another_tab_is_focused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            socket = root / 'tmux.sock'
            gate, output = root / 'gate', root / 'result.json'
            source = str(Path(__file__).resolve().parents[1] / 'src')
            command = shlex.join(['env', 'PYTHONPATH=' + source, sys.executable,
                                  '-m', 'codex_wake.entrypoint', '--wake-root', str(root / 'wake'),
                                  'restore', '--here', '--preview', '--json'])
            script = ('while [ ! -f ' + shlex.quote(str(gate)) + ' ]; do sleep .01; done; '
                      + command + ' > ' + shlex.quote(str(output)) + '; sleep 60')
            env = dict(os.environ)
            env.pop('TMUX', None)
            env.pop('TMUX_PANE', None)
            def tmux(*args):
                return subprocess.check_output(['tmux', '-f', '/dev/null', '-S', str(socket), *args],
                                               env=env, text=True, timeout=5).strip()
            try:
                current = tmux('new-session', '-d', '-P', '-F', '#{window_id} #{pane_id}',
                               '-s', 'fixture', '-n', 'Here', 'sh', '-c', script).split()
                tmux('new-window', '-t', 'fixture:', '-n', 'Other', 'sleep 60')
                gate.touch()
                until = time.monotonic() + 5
                while not output.exists() or not output.stat().st_size:
                    self.assertLess(time.monotonic(), until)
                    time.sleep(.01)
                value = json.loads(output.read_text())
                self.assertEqual(value['status'], 'invalid_selection')
                self.assertEqual(value['current_target']['window_id'], current[0])
                self.assertEqual(value['current_target']['pane_id'], current[1])
                self.assertEqual(value['current_target']['title'], 'Here')
                self.assertIn('saved', value['reason'].lower())
                self.assertEqual(tmux('list-windows', '-t', 'fixture', '-F', '#{window_name}').splitlines(),
                                 ['Here', 'Other'])
                # Copying another pane's environment cannot turn this external
                # process into the command actually running in that pane.
                server_pid = tmux('display-message', '-p', '-t', current[1], '#{pid}')
                session_id = tmux('display-message', '-p', '-t', current[1], '#{session_id}')[1:]
                stale_env = dict(env, PYTHONPATH=source, TMUX=f'{socket},{server_pid},{session_id}',
                                 TMUX_PANE=current[1])
                stale = subprocess.run([sys.executable, '-m', 'codex_wake.entrypoint',
                                        '--wake-root', str(root / 'wake'), 'restore', '--here',
                                        '--preview', '--json'], env=stale_env, capture_output=True,
                                       text=True, timeout=5)
                self.assertEqual(stale.returncode, 2)
                self.assertIn('stale', json.loads(stale.stdout)['reason'])
            finally:
                subprocess.run(['tmux', '-S', str(socket), 'kill-server'], env=env, capture_output=True)
