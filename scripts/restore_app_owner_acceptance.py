"""Exercise installed restore with a disposable codex-bots HTTP owner and tmux."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import time
import shutil
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', required=True, type=Path)
    parser.add_argument('--bots-service', required=True, type=Path)
    args = parser.parse_args()
    cli = args.cli.resolve(strict=True)
    service = args.bots_service.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='wake-owner-') as directory:
        root = Path(directory)
        shutil.copy2(Path('/usr/bin/python3').resolve(), root/'codex')
        wake = root / 'wake'
        wake.mkdir(mode=0o700)
        socket_dir = root / ('tmux-' + str(os.getuid()))
        socket_dir.mkdir(mode=0o700)
        mux = str(socket_dir / 'default')
        env = dict(PATH=os.environ['PATH'], HOME=directory, TMUX_TMPDIR=directory,
                   BYOBU_RESTORE_SESSION='shared', TERM='xterm')
        from codex_wake.native_clock import configuration
        if clock_config := configuration():
            env['CODEX_WAKE_STABLE_TIME_CONFIG'] = str(clock_config)
        def run(*argv):
            result = subprocess.run(argv, env=env, cwd=root, timeout=30, text=True, stdout=subprocess.PIPE)
            assert result.returncode == 0, (argv, result.stdout)
            return result.stdout.strip()
        def tmux(*argv):
            return run('tmux', '-S', mux, *argv)
        def command(*argv):
            return json.loads(run(cli, '--wake-root', wake, *argv, '--json'))
        def private(path, value):
            path.write_text(json.dumps(value))
            path.chmod(0o600)
        def focus():
            return tmux('display-message', '-p', '-t', '=shared:', '#{window_id}:#{pane_pid}')
        def app(result):
            return next(row for row in result['outcomes'] if row['session'] == 'codex-bots')

        @contextmanager
        def owner(mode):
            script = Path(__file__).with_name('restore_app_owner_fixture.mjs').resolve()
            with subprocess.Popen(['node', script, service, root, mux, mode], env=env, cwd=root,
                                  stdout=subprocess.PIPE, text=True) as process:
                try:
                    url = process.stdout.readline().strip()
                    assert url.startswith('http://127.0.0.1:'), url
                    private(wake / 'restore-app-owners.json', {mux: {'codex-bots-port': int(url.rsplit(':',1)[1])}})
                    yield
                finally:
                    process.terminate()
                    process.wait(timeout=10)

        tmux('new-session','-d','-s','shared','-n','draft','sleep 300')
        try:
            tmux('new-session','-d','-s','codex-bots','-n','sample',str(root/'codex'),'-c','import time;time.sleep(300)','resume','original-thread')
            tmux('set-option','-t','=codex-bots:','@codex-bots-owner','codex-bots-service')
            for key, value in [('bot-id','sample'), ('thread-id','original-thread')]:
                tmux('set-option','-w','-t','=codex-bots:', '@codex-bots-'+key, value)
            before = focus()
            command('tabs','monitor-refresh')
            listing = command('restore')
            assert {s['name'] for s in listing['sessions']} == {'shared','codex-bots'}, listing
            held = app(command('restore','--all'))
            assert (held['status'],held['application_recovery']) == ('held','layout_only'), held
            with owner('live'):
                live = app(command('restore','--all'))
                assert (live['status'], live['reason']) == ('already_attached','owner_reused'), live
                pid = tmux('display-message','-p','-t','=codex-bots:','#{pane_pid}')
                assert app(command('restore','--all'))['actual'] == live['actual']
                assert pid == tmux('display-message','-p','-t','=codex-bots:','#{pane_pid}')
                tmux('set-option','-t','=codex-bots:','-u','@codex-bots-owner')
                assert app(command('restore','--all'))['reason'] == 'owner_layout_conflict'
            tmux('kill-session','-t','=codex-bots')
            with owner('missing'):
                preview = app(command('restore','--all','--preview'))
                assert preview['reason'] == 'owner_retry_available', preview
                assert tmux('list-sessions','-F','#{session_name}') == 'shared'
                recovered = app(command('restore','--all'))
                assert (recovered['status'], recovered['reason']) == ('resumed','owner_retry_verified'), recovered
                assert app(command('restore','--all'))['status'] == 'already_attached'
                record = json.loads((root/'owner-missing/state.json').read_text())['recovery']['sample']
                assert list(record['manualRetries']) == [recovered['request_id']]
            tmux('kill-session','-t','=codex-bots')
            with owner('late'):
                unknown = app(command('restore','--all'))
                assert unknown['status'] == 'uncertain', unknown
                time.sleep(1)
                confirmed = app(command('restore','--all'))
                assert confirmed['reason'] == 'owner_retry_verified' and confirmed['request_id'] == unknown['request_id']
                retries = json.loads((root/'owner-late/state.json').read_text())['recovery']['sample']['manualRetries']
                assert list(retries) == [confirmed['request_id']]
            # Close via the public lifecycle API after the owner recreated its session.
            tmux('new-window', '-d', '-t', 'codex-bots:', '-n', 'keep-open')
            resources = command('tabs', 'list')['resources']
            assert any(r['window']['window_id'] == confirmed['actual']['window_id'] for r in resources)
            close = command('tabs', 'close', '--workspace', 'codex-bots', '--window',
                            confirmed['actual']['window_id'], '--force')['result']['operation']['result']
            assert close['status'] == 'applied', close
            bulk = app(command('restore', '--state', listing['selected_state'], '--all', '--preview'))
            assert bulk['status'] == 'skipped_closed' and bulk['close_receipt'] == close['receipt_id'], bulk
            assert focus() == before
            print(json.dumps(dict(verified_existing=live, missing_owner_retry=recovered, focus_preserved=True)))
        finally:
            subprocess.run(['tmux','-S',mux,'kill-server'], env=env, check=False)


if __name__ == '__main__':
    main()
