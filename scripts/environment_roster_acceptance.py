"""Exercise installed roster observation in two private tmux terminal sessions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


def run(cli, root):
    sock = root / 'tmux.sock'
    env = {**os.environ, 'HOME': str(root), 'CODEX_HOME': str(root / 'home')}
    for key in ('TMUX', 'TMUX_PANE', 'PYTHONPATH', 'CODEX_WAKE_ROOT'):
        env.pop(key, None)

    def command(*args):
        return subprocess.check_output(args, text=True, env=env, cwd=root, timeout=30).strip()

    def tm(*args):
        return command('tmux', '-S', sock, *args)

    def wake(*args):
        return json.loads(command(cli, '--wake-root', root, *args, '--json'))

    builds = {}
    for channel in ('stock', 'modded'):
        binary = root / channel / 'codex'
        binary.parent.mkdir()
        shutil.copy('/bin/sleep', binary)
        builds[channel] = dict(executable=str(binary), sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                               upstream_version='fixture', revision='fixture',
                               source=('https://github.com/openai/codex/releases/download/fixture'
                                       if channel == 'stock' else 'fixture'))
    manifest = root / 'builds.json'
    manifest.write_text(json.dumps(dict(schema_version=1, builds=builds)))
    (root / 'controller-accounts.toml').write_text('[builds]\nmanifest=' + json.dumps(str(manifest)) + '\n')
    (root / 'controller-accounts.toml').chmod(0o600)
    workspaces = {}
    try:
        for session, channel in [('default', 'stock'), ('bots', 'modded')]:
            sid = tm('new-session', '-d', '-P', '-F', '#{session_id}', '-s', session,
                     '-n', channel, builds[channel]['executable'], '300')
            workspaces[session] = dict(kind='tmux', socket_path=str(sock), session_id=sid)
        config = root / 'controller-tabs.json'
        # Only one session is a configured control target. Recovery inventory
        # must still discover the sibling without widening controller scope.
        config.write_text(json.dumps(dict(schema_version=1, workspaces={'default': workspaces['default']})))
        config.chmod(0o600)
        wake('tabs', 'monitor-refresh')
        controlled = wake('tabs', 'list')
        assert {row['target']['workspace'] for row in controlled['resources']} == {'default'}, controlled
        first = wake('restore')
        assert {s['name'] for s in first['sessions']} == {'default', 'bots'}, first
        tabs = [t for s in first['sessions'] for t in s['tabs']]
        assert {p.get('build') for t in tabs for p in t['panes']} == {'stock', 'modded'}, tabs
        tm('new-window', '-d', '-t', 'default:', '-n', 'keep')
        tm('rename-window', '-t', 'default:stock', 'renamed')
        tm('move-window', '-s', 'default:renamed', '-t', 'bots:')
        wake('tabs', 'monitor-refresh')
        changed = wake('restore')
        grouped = {s['name']: sorted(t['title'] for t in s['tabs']) for s in changed['sessions']}
        assert grouped == {'bots': ['modded', 'renamed'], 'default': ['keep']}, grouped
        tm('kill-server')
        wake('tabs', 'monitor-refresh')
        after = wake('restore')
        assert after['selected_state'] == changed['selected_state']
        assert all(t['observation'] == 'last-known' for s in after['sessions'] for t in s['tabs'])
        print(json.dumps(dict(layout=grouped, build_traits=['stock','modded'], retained_after_loss=True,
                              installed_cli=str(cli), harnesses='process fixtures', provider_calls=0)))
    finally:
        if sock.exists():
            subprocess.run(['tmux', '-S', sock, 'kill-server'], capture_output=True, timeout=5)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--cli', type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='wake-roster-') as directory:
        run(args.cli.absolute(), Path(directory))
