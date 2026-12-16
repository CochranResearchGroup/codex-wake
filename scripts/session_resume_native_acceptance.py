#!/usr/bin/env python3
"""Real native/TUI regression for unnamed saved-conversation attachment discovery.

Uses two successful local Responses fixtures, a private native home/socket and a
private tmux server. No external inference, production tabs or shared restart.
Run with the exact candidate/installed interpreter and intended PYTHONPATH.
"""
import argparse
import hashlib
import os
import json
import subprocess
import sys
import tempfile
import time
import signal
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from codex_wake.native_protocol import native_request
parser = argparse.ArgumentParser(description='Opt-in exact saved-session close/resume through real native and private tmux; loopback fixture only.')
parser.add_argument('--native', type=Path, required=True)
parser.add_argument('--models', type=Path, required=True, help='Existing local model catalog; prevents remote catalog discovery.')
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--stale-shell-recovery', action='store_true')
options = parser.parse_args()
binary = str(options.native.resolve(strict=True))
output = options.output.resolve()
output.mkdir(parents=True, mode=0o700, exist_ok=False)
started = time.monotonic()
with open(binary, 'rb') as executable:
    native_sha256 = hashlib.file_digest(executable, 'sha256').hexdigest()
count = 0

class LocalOnly(BaseHTTPRequestHandler):

    def do_POST(self):
        global count
        count += 1
        if count > 2:
            self.send_error(429)
            return
        self.rfile.read(int(self.headers.get('Content-Length', '0')))
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Connection', 'close')
        self.end_headers()
        events = [{'type': 'response.created', 'response': {'id': f'fixture-{count}'}}, {'type': 'response.output_item.done', 'item': {'id': f'msg-{count}', 'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': 'LOCAL RECOVERY FIXTURE'}]}}, {'type': 'response.completed', 'response': {'id': f'fixture-{count}', 'usage': {'input_tokens': 10, 'input_tokens_details': {'cached_tokens': 0}, 'output_tokens': 3, 'total_tokens': 13}}}]
        for event in events:
            self.wfile.write(('event: ' + event['type'] + '\n' + 'data: ' + json.dumps(event) + '\n\n').encode())
            self.wfile.flush()
        self.close_connection = True

    def log_message(self, *args):
        pass
with tempfile.TemporaryDirectory(prefix='cw-close-resume-', dir=output) as tmp:
    root = Path(tmp)
    home = root / 'home'
    home.mkdir(mode=0o700)
    (root / 'wake').mkdir(mode=0o700)
    model = ThreadingHTTPServer(('127.0.0.1', 0), LocalOnly)
    threading.Thread(target=model.serve_forever, daemon=True).start()
    model_info = json.loads(options.models.read_text())['models'][0]
    catalog = home / 'models.json'
    catalog.write_text(json.dumps({'models': [model_info]}))
    (home / 'config.toml').write_text(f'model={json.dumps(model_info["slug"])}\nmodel_catalog_json={json.dumps(str(catalog))}\ncheck_for_update_on_startup=false\nmodel_provider="local_fixture"\napproval_policy="never"\n[analytics]\nenabled=false\n[model_providers.local_fixture]\nname="No external inference"\nbase_url="http://127.0.0.1:{model.server_port}/v1"\nwire_api="responses"\nrequires_openai_auth=false\nsupports_websockets=false\nrequest_max_retries=0\nstream_max_retries=0\n[projects.{json.dumps(str(root))}]\ntrust_level="trusted"\n')
    env = dict({k: v for k, v in os.environ.items() if not k.startswith('CODEX_')}, CODEX_HOME=str(home), HOME=str(root), XDG_CONFIG_HOME=str(root / 'config'), XDG_STATE_HOME=str(root / 'state'), TERM='xterm-256color', CODEX_WAKE_STABLE_TIME_CONFIG='')
    # Match the supported launcher identity wiring without copying user config.
    with (home / 'config.toml').open('a') as stream:
        stream.write('\n[tui]\nterminal_title=["activity","thread-name","project-name","session-id"]\n')
    for k in ('CODEX_THREAD_ID', 'TMUX', 'TMUX_PANE'):
        env.pop(k, None)
    endpoint = 'unix://' + str(root / 'native.sock')
    sock = str(root / 'tmux.sock')

    def tmux(*args, check=True):
        return subprocess.run(['tmux', '-f', '/dev/null', '-S', sock, *args], env=env, capture_output=True, text=True, check=check, timeout=10)
    with (root / 'server.log').open('w') as log:
        proc = subprocess.Popen([binary, 'app-server', '--listen', endpoint], env=env, stdout=log, stderr=log, start_new_session=True)
        try:
            until = time.monotonic() + 15
            while not (root / 'native.sock').exists():
                if proc.poll() is not None:
                    raise RuntimeError('private native exited')
                if time.monotonic() > until:
                    raise TimeoutError('private socket readiness')
                time.sleep(0.05)
            endpoint = 'unix://' + str((root / 'native.sock').resolve(strict=True))

            def rpc(method, **params):
                return native_request(endpoint, binary, method, params, 5)
            threads = []
            for i in range(2):
                identity = rpc('thread/start', cwd=str(root))['thread']['id']
                threads.append(identity)
                rpc('turn/start', threadId=identity, input=[{'type': 'text', 'text': 'Disposable recovery qualification. No tools or external work.', 'text_elements': []}])
                deadline = time.monotonic() + 15
                while count < i + 1:
                    if time.monotonic() > deadline:
                        raise TimeoutError('local fixture request readiness')
                    time.sleep(0.05)
                while True:
                    rows = rpc('thread/read', threadId=identity, includeTurns=True)['thread']['turns']
                    if rows and all((t['status'] != 'inProgress' for t in rows)):
                        break
                    if time.monotonic() > deadline:
                        raise TimeoutError('local-only turn termination')
                    time.sleep(0.05)
                saved = rpc('thread/read', threadId=identity, includeTurns=False)['thread']
                assert Path(saved['path']).exists(), 'seed did not persist history'
            assert count == 2, count
            histories = {t: rpc('thread/read', threadId=t, includeTurns=True)['thread']['turns'] for t in threads}
            tmux('new-session', '-d', '-s', 'fixture', '-n', 'sentinel', 'sleep 120')
            cli = [sys.executable, '-m', 'codex_wake.cli', '--wake-root', str(root / 'wake'), 'sessions']

            def wake(*args):
                selected = list(args)
                if selected[0] == 'open':
                    selected += ['--intent', hashlib.sha256(json.dumps(args).encode()).hexdigest()[:32]]
                deadline = time.monotonic() + 15
                while True:
                    result = subprocess.run(cli + selected + ['--app-server', endpoint, '--tmux-socket', sock, '--timeout', '8', '--json'], env=env, capture_output=True, text=True, timeout=20)
                    if result.returncode:
                        raise RuntimeError('public CLI failed: ' + result.stdout[-1400:] + result.stderr[-400:])
                    value = json.loads(result.stdout)
                    if value.get('action') != 'pending' or time.monotonic() >= deadline:
                        return value
                    # Reconcile the same public open intent; never start another.
                    time.sleep(0.1)
            opened = []
            for i, t in enumerate(threads):
                result = wake('open', '--resume', t, '--name', f'conversation-{i}', '--tmux-session', 'fixture', '--codex-path', binary)
                if result.get('ready') is not True and result.get('action') != 'reused':
                    snapshot = wake('list')
                    (output / 'attachment-snapshot.json').write_text(json.dumps(snapshot, indent=2) + '\n')
                    print(json.dumps({'native_threads': [{'id': r.get('thread_id'), 'name': r.get('name'), 'binding_status': r.get('binding_status'), 'attachments': len(r.get('attachments', [])), 'candidates': r.get('candidates')} for r in snapshot['sessions']]}))
                    pane = tmux('capture-pane', '-p', '-t', result['pane_id'], check=False).stdout
                    (output / 'native-session-pane.txt').write_text(pane)
                    raise AssertionError(str(result) + ' pane=' + pane[-2000:])
                row = next(r for r in wake('list')['sessions'] if r.get('thread_id') == t)
                assert row['attachments'], row
                opened.append(dict(result, attachments=row['attachments']))
            first = wake('open', '--resume', threads[0], '--name', 'duplicate-must-not-open', '--tmux-session', 'fixture', '--codex-path', binary)
            assert first['action'] == 'reused', first
            before = tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').stdout.splitlines()
            stale_result = None
            if options.stale_shell_recovery:
                from datetime import datetime, timezone
                from codex_wake.managed_inventory_commands import RuntimeObserver
                from codex_wake.managed_inventory import ManagedInventory
                from codex_wake.session_permissions import PermissionStore, Principal
                from codex_wake.wake_live_restore import LiveWakeRestorer
                from codex_wake.sessions import observe, may_have_native_client

                observer = RuntimeObserver(endpoint=endpoint, socket_path=sock,
                                           now=time.time, allow_idle_saved=True)
                sample = observer({'conversation_id': threads[0]})
                managed = ManagedInventory(root / 'wake', now=time.time)
                agent = managed.enroll(sample)['agent']
                profiles = root / 'profiles.json'
                profiles.write_text(json.dumps(dict(version=1, profiles=dict(saved=dict(
                    cwd=str(root), app_server=endpoint, codex_path=binary,
                    codex_home=str(home), tmux_socket=sock, tmux_session='fixture', timeout=30)))))
                profiles.chmod(0o600)
                PermissionStore(root / 'wake', now=time.time).configure(
                    {'version': 1, 'global': {'actions': {'wake.new_tab': 'allow'}}},
                    Principal('fixture-operator', 'operator'), expected_revision=0)
                target = dict(transport='native', session_mode='reopen_live',
                              thread_id=threads[0], endpoint=endpoint, codex_cmd=binary,
                              tmux_socket=sock)
                restorer = LiveWakeRestorer(root / 'wake', now=time.time)
                restorer.bind(target, profiles=profiles,
                              managed_agent_id=agent['managed_agent_id'], profile='saved',
                              authorize=lambda: None)
                original = opened[0]['attachments'][0]
                os.kill(original['client_pid'], signal.SIGTERM)
                deadline = time.monotonic() + 10
                while any(r.get('thread_id') == threads[0] and r.get('attachments')
                          for r in observe(endpoint=endpoint, socket_path=sock)['sessions']):
                    if time.monotonic() > deadline:
                        raise TimeoutError('owned fixture client did not detach')
                    time.sleep(0.1)
                tmux('new-window', '-d', '-t', 'fixture:' + original['window_index'],
                     '-n', 'conversation-0', '-c', str(root), '/bin/bash --noprofile --norc -i')
                tmux('select-pane', '-t', 'fixture:' + original['window_index'], '-T', 'conversation-0')
                deadline = time.monotonic() + 10
                while True:
                    snapshot = observe(endpoint=endpoint, socket_path=sock, shell_metadata=True)
                    candidates = [r for r in snapshot['sessions'] if threads[0] in r.get('candidates', [])]
                    if snapshot['complete'] and candidates and all(not may_have_native_client(r) for r in candidates):
                        break
                    if time.monotonic() > deadline:
                        raise TimeoutError('positive stale-shell evidence not observed')
                    time.sleep(0.1)
                observer({'conversation_id': threads[0]})
                shell_pid = candidates[0]['attachments'][0]['pane_pid']
                target.update(_wake_permission_context=dict(subject=threads[0], role='session', tasks=[],
                              target=threads[0], task_id=None, revision=1),
                              _wake_occurrence_id='owned-stale-shell-once',
                              _wake_expires_at=datetime.fromtimestamp(time.time() + 120, timezone.utc).isoformat())
                prepared = restorer.prepare(target)
                restored_windows = tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').stdout.splitlines()
                repeated = restorer.prepare(target)
                assert prepared['thread_id'] == repeated['thread_id'] == threads[0]
                assert tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').stdout.splitlines() == restored_windows
                fresh = observe(endpoint=endpoint, socket_path=sock, shell_metadata=True)
                live = next(r for r in fresh['sessions'] if r.get('thread_id') == threads[0])
                assert live['attachments'][0]['window_index'] == original['window_index'], live
                assert any(p['pane_pid'] == shell_pid for r in fresh['sessions'] for p in r.get('attachments', []))
                stale_result = dict(real_detach=True, positive_stale_shell=True,
                                    exact_restore=True, repeated_prepare_reused=True,
                                    original_tab_index_restored=True, displaced_shell_preserved=True,
                                    provider_requests_unchanged=count == 2)
                before = tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').stdout.splitlines()
            closed = wake('close', 'thread:' + threads[0])
            assert closed['action'] == 'closed' and closed['conversation'] == 'preserved', closed
            saved = rpc('thread/read', threadId=threads[0], includeTurns=False)['thread']
            assert saved['id'] == threads[0]
            restored = wake('open', '--resume', threads[0], '--name', 'conversation-0-restored', '--tmux-session', 'fixture', '--codex-path', binary)
            assert (restored.get('ready') is True or restored.get('action') == 'reused') and restored['thread_id'] == threads[0], restored
            after = tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').stdout.splitlines()
            assert len(before) == len(after) == (4 if options.stale_shell_recovery else 3), (before, after)
            assert count == 2, 'resume or close caused unexpected provider request'
            for t in threads:
                assert rpc('thread/read', threadId=t, includeTurns=True)['thread']['turns'] == histories[t], 'saved history changed'
            repeat = wake('open', '--resume', threads[0], '--name', 'must-reuse-restored', '--tmux-session', 'fixture', '--codex-path', binary)
            assert repeat['action'] == 'reused' and repeat['thread_id'] == threads[0], repeat
            assert rpc('thread/read', threadId=threads[0], includeTurns=False)['thread']['name'] == 'conversation-0', 'existing name changed'
            rows = wake('list')['sessions']
            peer = next((r for r in rows if r.get('thread_id') == threads[1]))
            assert peer['attachments'] == opened[1]['attachments'], 'peer attachment changed'
            assert tmux('list-windows', '-t', 'fixture', '-F', '#{window_id}').stdout.splitlines() == after, 'duplicate resume created a tab'
            report = {'status': 'PASS', 'native_version': subprocess.check_output([binary, '--version'], text=True).strip(), 'native_sha256': native_sha256, 'elapsed_seconds': round(time.monotonic() - started, 3), 'peer_attachment_unchanged': True, 'existing_name_preserved': True, 'saved_turn_history_preserved': True, 'repeat_after_restore_reused': True, 'distinct_conversations_same_cwd': 2, 'public_open_ready': True, 'duplicate_open_reused': True, 'close_preserved_conversation': True, 'exact_resume_ready': True, 'window_count_before_after': [len(before), len(after)], 'local_fixture_requests': count, 'external_inference': False, 'production_touched': False}
            report['stale_shell_recovery'] = stale_result
            (output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
            print(json.dumps(report))
        except Exception as exc:
            report = {'status': 'FAIL', 'error': str(exc), 'local_fixture_requests': count, 'production_touched': False}
            (output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
            print(json.dumps(report))
            raise
        finally:
            tmux('kill-server', check=False)
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait(timeout=5)
            (output / 'native.log').write_bytes((root / 'server.log').read_bytes())
            model.shutdown()
            model.server_close()
