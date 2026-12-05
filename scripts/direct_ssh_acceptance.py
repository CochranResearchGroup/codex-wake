"""Exercise two manually opened SSH views against an isolated SSH and native protocol fixture."""
import argparse
from contextlib import ExitStack
import getpass
import hashlib
import http.server
import json
import os
from pathlib import Path
import shlex
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from restore_loopback_ssh import endpoint
from websockets.sync.server import unix_serve


def start_native(stack, binary, catalog, home, work, native, ids, env, calls):
    """Populate exactly two synthetic histories on a disposable native app-server."""
    from codex_wake.native_protocol import native_request
    class Trap(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            calls.append(self.command)
            self.send_error(503)
        do_GET = do_POST
        def log_message(self, *unused):
            pass
    trap = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Trap)
    trap_worker = threading.Thread(target=trap.serve_forever, daemon=True)
    trap_worker.start()
    stack.callback(trap.server_close)
    stack.callback(trap.shutdown)
    model = json.loads(catalog.read_text())['models'][0]
    (home / 'models.json').write_text(json.dumps(dict(models=[model])))
    url = 'http://127.0.0.1:' + str(trap.server_port)
    (home / 'config.toml').write_text('model=' + json.dumps(model['slug'])
        + '\nmodel_provider="direct_fixture"\nmodel_catalog_json=' + json.dumps(str(home / 'models.json'))
        + '\ncheck_for_update_on_startup=false\n[analytics]\nenabled=false\n[model_providers.direct_fixture]\n'
        + 'name="no inference"\nbase_url=' + json.dumps(url) + '\nwire_api="responses"\nrequires_openai_auth=false\n'
        + '[projects.' + json.dumps(str(work)) + ']\ntrust_level="trusted"\n')
    env.update(HTTP_PROXY=url, HTTPS_PROXY=url, ALL_PROXY=url, NO_PROXY='localhost,127.0.0.1')
    log = stack.enter_context((home / 'server.log').open('wb'))
    daemon = subprocess.Popen([binary, 'app-server', '--listen', native], env=env, cwd=work,
                              stdout=log, stderr=log)
    def stop():
        daemon.terminate()
        try:
            daemon.wait(timeout=3)
        except subprocess.TimeoutExpired:
            daemon.kill()
            daemon.wait(timeout=3)
    stack.callback(stop)
    for _ in range(150):
        if Path(native.removeprefix('unix://')).exists():
            break
        assert daemon.poll() is None
        time.sleep(.05)
    native = 'unix://' + str(Path(native.removeprefix('unix://')).resolve(strict=True))
    for i, identifier in enumerate(ids):
        stamp = '2026-11-20T00:00:00Z'
        rollout = home / 'sessions/2026/11/20' / ('rollout-2026-11-20T00-00-00-' + identifier + '.jsonl')
        rollout.parent.mkdir(parents=True, exist_ok=True)
        meta = dict(id=identifier, session_id=identifier, timestamp=stamp, cwd=str(work),
                    originator='codex_cli_rs', cli_version='0.169.0', source='cli', model_provider='direct_fixture',
                    base_instructions={'text': 'Synthetic direct SSH qualification.'})
        rollout.write_text(json.dumps(dict(timestamp=stamp, type='session_meta', payload=meta))+'\n')
        native_request(native, str(binary), 'thread/resume', dict(threadId=identifier), 5)
        native_request(native, str(binary), 'thread/name/set', dict(threadId=identifier, name='ssh-'+str(i)), 5)
    return native


def run(cli, root, *, native_binary=None, catalog=None):
    import codex_wake
    repository = Path(__file__).resolve().parents[1]
    package = Path(codex_wake.__file__).resolve().parent
    assert package.is_relative_to(Path(sys.prefix).resolve()) and not os.environ.get('PYTHONPATH')
    assert cli.samefile(Path(sys.prefix) / 'bin/codex-wake')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repository, text=True).strip()
    modules = ('direct_ssh', 'direct_ssh_observation', 'direct_ssh_receiver', 'restore_direct_ssh',
               'restore_batch', 'environment_roster', 'tab_monitor', 'tab_observer', 'tab_observation',
               'tab_traits', 'entrypoint')
    installed_files = {}
    for name in modules:
        filename = name + '.py'
        installed = (package / filename).read_bytes()
        tracked = subprocess.check_output(['git', 'show', commit+':src/codex_wake/'+filename], cwd=repository)
        assert tracked == installed, filename+' differs between installed CLI and source commit'
        installed_files[filename] = hashlib.sha256(installed).hexdigest()
    from codex_wake.controller_hosts import HostRegistry
    from codex_wake.shortcut_store import write
    account = getpass.getuser()
    mux = root / 'tmux.sock'
    work = root / 'work'
    work.mkdir()
    home = root / 'native-home'
    home.mkdir()
    wake = root / 'wake'
    wake.mkdir(mode=0o700)
    if native_binary:
        binary = native_binary.resolve(strict=True)
        subprocess.run(['git', 'init', '-q', work], check=True)
    else:
        binary = root / 'codex'
        source = root / 'harness.c'
        source.write_text('#include <unistd.h>\nint main(void) { for (;;) pause(); }\n')
        subprocess.run(['cc', '-o', binary, source], check=True)
    native = 'unix://' + str(root / 'native.sock')
    ids = [str(uuid.uuid4()), str(uuid.uuid4())]
    verbs = []
    def protocol(ws):
        for raw in ws:
            message = json.loads(raw)
            if 'id' not in message:
                continue
            method = message['method']
            verbs.append(method)
            if method == 'initialize':
                value = dict(codexHome=str(home))
            elif method == 'thread/loaded/list':
                value = dict(data=ids, nextCursor=None)
            elif method == 'thread/list':
                value = dict(data=[dict(id=i, cwd=str(work), modelProvider='fixture',
                                        name='manual fixture' if i == ids[0] else None) for i in ids], nextCursor=None)
            elif method == 'thread/read':
                identifier = message['params']['threadId']
                assert identifier in ids and message['params']['includeTurns'] is False
                value = dict(thread=dict(id=identifier, cwd=str(work), modelProvider='fixture',
                                         name='manual fixture' if identifier == ids[0] else None,
                                         status=dict(type='idle' if identifier == ids[0] else 'notLoaded')))
            else:
                raise AssertionError(method)
            ws.send(json.dumps(dict(id=message['id'], result=value)))
    env = {k:os.environ[k] for k in ('PATH','LANG') if k in os.environ}
    from codex_wake.native_clock import configuration
    env['CODEX_WAKE_STABLE_TIME_CONFIG'] = configuration() or ''
    env.update(HOME=str(root), CODEX_HOME=str(home), BYOBU_RESTORE_SESSION='direct', TERM='xterm-256color')
    def command(*args):
        completed = subprocess.run(args, capture_output=True, cwd=work, env=env, text=True, timeout=45)
        assert completed.returncode == 0, (args, completed.stderr, completed.stdout)
        return completed.stdout.strip()
    def tm(*args):
        return command('tmux', '-S', mux, *args)
    def api(*args):
        return json.loads(command(cli, '--wake-root', wake, *args, '--json'))
    def restore(*args):
        return api('restore', '--session', 'direct', *args)
    def observed():
        api('tabs', 'monitor-refresh')
        inventory = api('restore', '--state', 'latest')
        return [t for group in inventory['sessions'] for t in group['tabs']]
    calls = []
    receiver = root / 'receiver'
    profile_path = root / 'destination.json'
    prefix = [str(cli), 'ssh-views', 'destination', '--config', str(profile_path)]
    receiver.write_text('#!'+sys.executable+'\n' + """import os, shlex
args = shlex.split(os.environ.get('SSH_ORIGINAL_COMMAND', ''))
""" + 'ids = '+repr(ids)+'\n' + 'prefix = '+repr(prefix)+'\n'
        + 'binary = '+repr(str(binary))+'\nnative = '+repr(native)+'\ncontrolled = '+repr(not bool(native_binary))+'\n'
        + 'os.environ["HOME"] = '+repr(str(root))+'\nos.environ["TERM"] = "xterm-256color"\n'
        + 'os.environ["CODEX_HOME"] = '+repr(str(home))+'\nos.chdir('+repr(str(work))+')\n'
        + """if args == ['plain-shell']:
    os.execv('/bin/bash', ['bash', '--noprofile', '--norc', '-i'])
if len(args) == 2 and args[0] == 'manual' and args[1] in ids:
    if controlled and args[1] == ids[0]:
        os.write(1, bytes([27]) + b']2;manual fixture' + bytes([7]))
        os.execv(binary, [binary, '--remote', native])
    os.execv(binary, [binary, '--remote', native, 'resume', args[1], '--no-alt-screen'])
if args[:len(prefix)] == prefix and args[len(prefix):len(prefix)+1] in (['inventory'], ['check'], ['present']):
    os.execv(prefix[0], args)
raise SystemExit(2)
""")
    receiver.chmod(0o700)
    with ExitStack() as stack:
        if native_binary:
            resolved = start_native(stack, binary, catalog, home, work, native, ids, env, calls)
            receiver.write_text(receiver.read_text().replace(repr(native), repr(resolved)))
            native = resolved
        else:
            server = stack.enter_context(unix_serve(protocol, path=str(root / 'native.sock')))
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            stack.callback(server.shutdown)
        ssh_config = stack.enter_context(endpoint(receiver))
        ssh_config.chmod(0o600)
        registry_path = root / 'registry.sqlite'
        target = HostRegistry(registry_path).register('fixture-host', 'fixture-linux', kind='linux',
                        authority='test-owner', destination='fixture', command=shlex.join(prefix), operator=True)['target']
        write(wake/'direct-ssh/routes/fixture.json', dict(owner=target, registry=str(registry_path),
                                                         account=account, ssh_config=str(ssh_config)))
        write(profile_path, dict(owner=target, hostname=socket.gethostname(), account=account,
                                 allow_saved_resume=True, harness=dict(codex=str(binary), codex_home=str(home),
                                                                      endpoint=native)))
        tm('new-session', '-d', '-s', 'direct', '-n', 'anchor', 'sleep 180')
        stack.callback(subprocess.run, ['tmux','-S',mux,'kill-server'], capture_output=True)
        tm('set-option', '-g', 'automatic-rename', 'off')
        write(wake/'controller-tabs.json', dict(schema_version=1, workspaces=dict(direct=dict(
            kind='tmux', socket_path=str(mux), session_id='$0'))))
        for i, identifier in enumerate(ids):
            tm('new-window', '-d', '-t', 'direct:', '-n', 'view'+str(i), '-c', str(work),
               shlex.join(['ssh','-tt','-F',str(ssh_config),'fixture','manual',identifier]))
        for i in range(2):
            tm('new-window', '-d', '-t', 'direct:', '-n', 'plain'+str(i), '-c', str(work),
               shlex.join(['ssh', '-tt', '-F', str(ssh_config), 'fixture', 'plain-shell']))
        time.sleep(.8)
        for _ in range(8):
            tabs = observed()
            views = {t['title']: t['panes'][0].get('direct_ssh', {}) for t in tabs}
            if all(views.get('view'+str(i), {}).get('status') == 'observed' for i in range(2)):
                break
            time.sleep(.1)
        if not all(views.get('view'+str(i), {}).get('conversation') for i in range(2)):
            from codex_wake.direct_ssh_receiver import client
            from codex_wake.shared_app_server import SharedAppServerReader
            latest = json.loads(next((wake/'direct-ssh/observations').glob('*/state.json')).read_text())
            clients = latest.get('payload', {}).get('clients', [])
            print('Fixture SSH clients', [client(Path('/proc') / str(c['process']['pid']),
                json.loads(profile_path.read_text())['harness']) for c in clients], file=sys.stderr)
            with SharedAppServerReader(native) as reader:
                print('Fixture native thread IDs', [t['id'] for t in reader.request('thread/list',
                    dict(limit=100, cursor=None, archived=False))['data']], file=sys.stderr)
            raise AssertionError(views)
        assert [views['view'+str(i)]['conversation']['thread_id'] for i in range(2)] == ids, views
        ttys = [views['view'+str(i)]['tty'] for i in range(2)]
        assert len(set(ttys)) == 2
        shells = [views['plain'+str(i)] for i in range(2)]
        assert all(v.get('terminal_kind') == 'shell' and v.get('tty') for v in shells), shells
        assert len({v['tty'] for v in shells} | set(ttys)) == 4
        first = restore('--dry-run', '--all')['outcomes']
        assert all(o['status'] == 'held' for o in first if o['title'].startswith('plain'))
        assert [o['status'] for o in first].count('already_attached') == 2, first
        focus = tm('display-message', '-p', '-t', 'direct:', '#{window_id}')
        tm('move-window', '-d', '-s', 'direct:view0', '-t', 'direct:6')
        moved = restore('--title', 'view0')['outcomes'][0]
        assert moved['status'] == 'already_attached' and moved['actual']['index'] == 6, moved
        saved_index = tm('display-message', '-p', '-t', 'direct:view1', '#{window_index}')
        tm('kill-window','-t','direct:view1')
        occupied = tm('new-window', '-d', '-P', '-F', '#{window_id}', '-t', 'direct:' + saved_index,
                      '-n', 'new-work', '-c', str(work), '/bin/bash')
        for _ in range(30):
            if not Path('/proc', str(views['view1']['destination_process']['pid'])).exists():
                break
            time.sleep(.05)
        preview = restore('--dry-run','--title','view1')['outcomes'][0]
        assert preview['status'] == 'restoreable', preview
        assert preview['expected']['index'] != int(saved_index), preview
        recovered = restore('--title','view1')['outcomes'][0]
        assert recovered['status'] == 'resumed' and recovered['conversation_id'] == ids[1], recovered
        assert tm('display-message', '-p', '-t', 'direct:' + saved_index, '#{window_id}') == occupied
        again = restore('--title','view1')['outcomes'][0]
        assert again['status'] == 'already_attached' and again['actual'] == recovered['actual'], again
        assert tm('display-message','-p','-t','direct:','#{window_id}') == focus
        before = tm('list-panes','-a','-F','#{pane_id}')
        # Terminate only the isolated listening daemon. Existing SSH terminals
        # remain open while new inventory connections are refused.
        listener = int((ssh_config.parent/'pid').read_text())
        command_line = (Path('/proc') / str(listener) / 'cmdline').read_bytes()
        assert os.fsencode(ssh_config.parent / 'sshd.conf') in command_line
        os.kill(listener, signal.SIGTERM)
        partial = restore('--all')
        assert partial['status'] == 'partial' and any(o['status'] == 'layout_present' for o in partial['outcomes'])
        assert before == tm('list-panes','-a','-F','#{pane_id}')
        state_path, = (wake/'direct-ssh/observations').glob('*/state.json')
        last = json.loads(state_path.read_text())
        time.sleep(max(0, last['next'] - time.monotonic()) + .1)
        for _ in range(4):
            tabs = observed()
            stale = next(t['panes'][0]['direct_ssh'] for t in tabs if t['title'] == 'view0')
            if stale.get('status') == 'stale':
                break
        assert stale.get('status') == 'stale' and stale['conversation']['thread_id'] == ids[0], stale
        assert stale['verified_at'] == last['verified_at']
        retry = json.loads(state_path.read_text())
        unchanged = state_path.stat().st_mtime_ns
        observed()
        assert state_path.stat().st_mtime_ns == unchanged
        assert json.loads(state_path.read_text())['next'] == retry['next']
        assert not calls
        return dict(status='PASS', source_commit=commit, installed_files=installed_files, installed_cli=str(cli), fixture_native_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                    conversation_ids=ids, destination_ttys=ttys, recovered=recovered['actual'],
                    after_outage=[o['status'] for o in partial['outcomes']],
                    stale_binding_retained=True, shared_retry_seconds=retry['delay'],
                    manually_moved_source_index=moved['actual']['index'],
                    missing_view_action=recovered.get('action'), native_methods=sorted(set(verbs)),
                    provider_requests=calls, harness='native Codex' if native_binary else 'controlled executable and read-only native protocol', ssh='isolated real OpenSSH')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--cli', required=True, type=Path)
    parser.add_argument('--native', type=Path)
    parser.add_argument('--catalog', type=Path)
    args = parser.parse_args()
    if bool(args.native) != bool(args.catalog):
        parser.error('--native and --catalog must be supplied together')
    with tempfile.TemporaryDirectory(prefix='wake817-') as directory:
        print(json.dumps(run(args.cli.absolute(), Path(directory), native_binary=args.native, catalog=args.catalog), sort_keys=True))
