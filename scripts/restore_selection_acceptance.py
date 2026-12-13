#!/usr/bin/env python3
"""Exercise the installed manual restore through real native, Byobu and SSH terminals."""
import argparse
import hashlib
import http.server
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import uuid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--catalog', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source', required=True)
    parser.add_argument('--binding-observer-only', action='store_true', help='Qualify continuous native binding convergence')
    parser.add_argument('--identity-config-only', action='store_true', help='Qualify safe registered-home native identity configuration')
    parser.add_argument('--launches-only', action='store_true', help='Qualify Wake launch intent and exact native attachment confirmation')
    parser.add_argument('--bindings-only', action='store_true', help='Qualify exact stock client identity and retained binding transitions')
    parser.add_argument('--recent-pending-only', action='store_true', help='Qualify interrupted current-store selection without prior tab binding')
    parser.add_argument('--recent-stale-context-only', action='store_true', help='Qualify fresh terminal facts over cached layout uniqueness')
    parser.add_argument('--recent-overlap-only', action='store_true', help='Qualify overlapping same-title session lineages')
    parser.add_argument('--recent-single-pin-only', action='store_true', help='Qualify old one-tab pin with newer same-cwd peers')
    parser.add_argument('--recent-moved-only', action='store_true', help='Qualify single-view recency after replacement and renumbering')
    parser.add_argument('--recent-only', action='store_true', help='Qualify current-store per-tab recency selection')
    parser.add_argument('--shared-cwd-only', action='store_true', help='Qualify one-to-one recency for unbound same-cwd shell tabs')
    parser.add_argument('--associated-here-only', action='store_true', help='Qualify explicit current-tab recovery among same-cwd peers absent from pin')
    parser.add_argument('--unbound-here-only', action='store_true', help='Qualify real invoking-tab restore absent from an older pinned layout')
    parser.add_argument('--retired-build-only', action='store_true', help='Qualify exact restore after historical stock executable retirement')
    parser.add_argument('--home-store-only', action='store_true', help='Qualify restored store with changed filesystem generation')
    parser.add_argument('--in-place', action='store_true', help='Qualify normal existing-tab recovery')
    parser.add_argument('--here-only', action='store_true', help='Qualify the invoking-tab shortcut using this native fixture')
    parser.add_argument('--partial-history', action='store_true', help='Also run the 40-window, two-reboot recovery case')
    parser.add_argument('--corrections-only', action='store_true', help='Qualify explicit correction against native store with protected terminal state')
    parser.add_argument('--bound-restore-only', action='store_true')
    args = parser.parse_args()
    if sum((args.here_only, args.partial_history, args.in_place, args.home_store_only, args.retired_build_only, args.shared_cwd_only, args.associated_here_only, args.unbound_here_only, args.recent_only, args.recent_moved_only, args.recent_single_pin_only, args.recent_overlap_only, args.recent_stale_context_only, args.recent_pending_only, args.bindings_only, args.identity_config_only, args.corrections_only, args.launches_only, args.binding_observer_only, args.bound_restore_only)) > 1:
        parser.error('--here-only and --partial-history select different acceptance journeys')
    os.umask(0o077)
    import codex_wake
    from restore_loopback_ssh import endpoint as loopback_ssh
    from codex_wake.native_protocol import native_request
    from codex_wake.process import process_identity
    from codex_wake.native_clock import configuration
    from codex_wake.tab_traits import session_rows
    clock_config = configuration()
    clock_config = clock_config or ''
    prefix = Path(sys.prefix).resolve()
    package = Path(codex_wake.__file__).resolve().parent
    assert package.is_relative_to(prefix) and not os.environ.get('PYTHONPATH')
    report = dict(status='running', source_commit=args.source, prefix=str(prefix),
                  native_sha256=hashlib.sha256(args.binary.read_bytes()).hexdigest(),
                  checks=[], provider_turns=0,
                  production_touched=False, tier='focused', budget_seconds=360 if args.partial_history else 180)
    repository = Path(__file__).resolve().parents[1]
    commit = subprocess.check_output(['git','rev-parse','--verify',args.source+'^{commit}'],
                                     text=True,cwd=repository).strip()
    report['source_commit'] = commit
    report['installed_files'] = {}
    modules = ['cli', 'restore_cli', 'restore_local', 'restore_selection', 'tab_recovery', 'wake_restore_placement', 'restore_batch', 'restore_assignment', 'restore_history', 'restore_in_place']
    if args.recent_moved_only or args.recent_only or args.recent_single_pin_only or args.recent_overlap_only or args.recent_stale_context_only or args.recent_pending_only:
        modules.extend(['restore_recent', 'environment_roster'])
    if args.shared_cwd_only:
        modules.extend(['restore_recent','restore_recency_assignment','session_bindings'])
    if args.unbound_here_only or args.associated_here_only or args.shared_cwd_only:
        modules.extend(['restore_here_catalog','session_binding_corrections','session_catalog'])
    if args.retired_build_only:
        modules.append('restore_build')
    if args.here_only:
        modules.append('restore_here')
    if args.corrections_only:
        modules.extend(['sessions_cli','sessions','shared_app_server','session_bindings','session_binding_cli','session_binding_transport','session_binding_corrections','session_catalog','session_catalog_cli','mcp_server'])
    if args.identity_config_only:
        modules.extend(['session_identity_config', 'session_identity_config_cli', 'sessions', 'shared_app_server', 'session_bindings', 'session_binding_cli'])
    if args.bindings_only or args.launches_only or args.binding_observer_only or args.bound_restore_only:
        modules.extend(['sessions', 'shared_app_server', 'session_bindings', 'session_binding_cli'])
    if args.launches_only:
        modules.extend(['session_launches', 'session_lifecycle', 'tab_profile_create'])
    if args.binding_observer_only:
        modules.extend(['tab_observer', 'tab_traits', 'tab_observation', 'session_binding_observer'])
    if args.bound_restore_only:
        modules.extend(['restore_recent','restore_binding_evidence','restore_assignment','session_binding_corrections','session_bindings'])
    if args.partial_history:
        modules.extend(['environment_roster', 'restore_batch', 'restore_history', 'controller_tabs', 'tab_lifecycle', 'tab_workspace_discovery'])
    for name in modules:
        filename = name + '.py'
        source = subprocess.check_output(['git', 'show', commit+':src/codex_wake/'+filename], cwd=repository)
        installed = (package / filename).read_bytes()
        assert source == installed, filename+' differs between the installed CLI and source commit'
        report['installed_files'][filename] = hashlib.sha256(installed).hexdigest()
    if args.launches_only:
        import codex_profiles.build_channels
        source = subprocess.check_output(['git','show',commit+':src/codex_profiles/build_channels.py'],cwd=repository)
        installed = Path(codex_profiles.build_channels.__file__).read_bytes()
        assert source == installed, 'registered build launcher differs from source'
        report['installed_files']['codex_profiles/build_channels.py'] = hashlib.sha256(installed).hexdigest()
    calls = []
    class Trap(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append(self.command)
            self.send_response(503)
            self.end_headers()
        do_POST = do_GET
        def log_message(self, *unused):
            pass
    trap = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Trap)
    threading.Thread(target=trap.serve_forever, daemon=True).start()
    daemon = None
    owned = {}
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='wake815-') as directory:
        root = Path(directory)
        home = root / 'accounts/codex-test'
        home.mkdir(parents=True, mode=0o700)
        wake = root / 'wake'
        wake.mkdir(mode=0o700)
        workspace = root / 'work'
        workspace.mkdir()
        subprocess.run(['git', 'init', '-q', str(workspace)], check=True)
        endpoint = 'unix://' + str(root / 'native.sock')
        (root / ('tmux-'+str(os.getuid()))).mkdir(mode=0o700)
        mux = str(root / ('tmux-'+str(os.getuid())) / 'default')
        url = 'http://127.0.0.1:' + str(trap.server_port)
        env = {k: os.environ[k] for k in ('PATH', 'LANG') if k in os.environ}
        env.update(TMUX_TMPDIR=str(root), SHELL='/bin/bash', BYOBU_SESSION_STATE_DIR=str(root/'byobu-state'), HOME=str(root / 'house'), CODEX_HOME=str(home), TERM='xterm-256color',
                   HTTP_PROXY=url, HTTPS_PROXY=url, ALL_PROXY=url,
                   NO_PROXY='localhost,127.0.0.1', CODEX_BUILD_UPDATE_CHECK='0',
                   CODEX_WAKE_STABLE_TIME_CONFIG=clock_config)
        catalog = json.loads(args.catalog.read_text())
        (home / 'models.json').write_text(json.dumps(catalog))
        (home / 'config.toml').write_text(
            'model=' + json.dumps(catalog['models'][0]['slug']) + '\nmodel_provider="placement_fixture"\n'
            'model_catalog_json=' + json.dumps(str(home / 'models.json')) + '\ncheck_for_update_on_startup=false\n'
            '[analytics]\nenabled=false\n[model_providers.placement_fixture]\nname="No inference"\n'
            'base_url=' + json.dumps(url + '/no-turns') + '\nwire_api="responses"\nrequires_openai_auth=false\n'
            '[projects.' + json.dumps(str(workspace)) + ']\ntrust_level="trusted"\n')
        if args.bindings_only or args.corrections_only or args.launches_only or args.binding_observer_only or args.bound_restore_only:
            with (home / 'config.toml').open('a') as stream:
                stream.write('\n[tui]\nterminal_title=["session-id"]\nstatus_line=["session-id"]\n')
        def tmux(*argv, check=True):
            return subprocess.run(['tmux', '-S', mux, *argv], env=env, text=True,
                                  capture_output=True, check=check, timeout=8).stdout.strip()
        def cli(*argv, expected=0):
            value = subprocess.run([str(prefix / 'bin/codex-wake'), '--wake-root', str(wake),
                                    'tabs', *argv, '--json'], env=env, cwd=directory,
                                   text=True, capture_output=True, timeout=30)
            assert value.returncode == expected, (argv, value.stdout, value.stderr)
            return json.loads(value.stdout)
        def rpc(method, params):
            return native_request(endpoint, str(args.binary), method, params, 5)
        def bindings():
            view = session_rows(wake, socket_path=mux, endpoints=[endpoint], deadline=time.monotonic()+5)
            return {row['thread_id']: sorted(a['pane_id'] for a in row.get('attachments', []))
                    for row in view['sessions'] if row['thread_id'] in ids}
        try:
            with (root / 'native.log').open('wb') as log:
                daemon = subprocess.Popen([str(args.binary), 'app-server', '--listen', endpoint],
                                          env=env, cwd=workspace, stdout=log, stderr=log)
            owned[daemon.pid] = process_identity(daemon.pid)
            until = time.monotonic() + 15
            while not (root / 'native.sock').exists():
                assert daemon.poll() is None and time.monotonic() < until, 'native startup failed'
                time.sleep(.05)
            endpoint = 'unix://' + str((root / 'native.sock').resolve(strict=True))
            control = home / 'app-server-control'
            control.mkdir(mode=0o700, exist_ok=True)
            (control / 'app-server-control.sock').symlink_to(root / 'native.sock')
            (wake / 'controller-accounts.toml').write_text(
                '[profiles]\nstate_root=' + json.dumps(str(home.parent)) + '\nknown_profiles=["test"]\nshared_links=[]\n'
                '[accounts]\nenabled=["codex-test"]\n')
            def seed_native(name, *, cwd=None):
                cwd=workspace if cwd is None else cwd
                identifier = str(uuid.uuid4())
                # Deliberately synthetic fixed history time; not a trusted-time measurement.
                stamp = '2026-11-20T00:00:00Z'
                rollout = home / 'sessions/2026/11/20' / ('rollout-2026-11-20T00-00-00-' + identifier + '.jsonl')
                rollout.parent.mkdir(parents=True, exist_ok=True)
                meta = dict(id=identifier, session_id=identifier, timestamp=stamp, cwd=str(cwd),
                            originator='codex_cli_rs', cli_version='0.169.0', source='cli',
                            model_provider='placement_fixture', base_instructions={'text': 'Synthetic provider-free placement acceptance.'})
                rollout.write_text(json.dumps(dict(timestamp=stamp, type='session_meta', payload=meta))+'\n')
                if args.bindings_only or args.corrections_only or args.launches_only or args.binding_observer_only or args.bound_restore_only:
                    with rollout.open('a') as stream:
                        stream.write(json.dumps(dict(timestamp=stamp, type='response_item', payload=dict(
                            type='message', role='user', content=[dict(type='input_text', text='Synthetic shared-project marker.')])))+'\n')
                rpc('thread/resume', dict(threadId=identifier))
                rpc('thread/name/set', dict(threadId=identifier, name=name))
                command = shlex.join([str(args.binary), '--remote', endpoint, 'resume', identifier, '--no-alt-screen'])
                return identifier, command

            if args.partial_history:
                from restore_history_acceptance import history_case
                report['history'] = history_case(root, env, prefix, wake, workspace, endpoint, seed_native)
                report['checks'].append('forty-windows-five-restored-two-new-one-closed-second-reboot')
            config = wake / 'controller-tabs.json'
            config.write_text(json.dumps(dict(schema_version=1, workspaces=dict(fixture=dict(
                kind='byobu', socket_path=mux, session_id='$0'), other=dict(
                kind='tmux', socket_path=mux, session_id='$1')))))
            config.chmod(0o600)
            tmux('new-session', '-d', '-s', 'fixture', '-n', 'notes', '-x', '140', '-y', '45', 'exec sleep 180')
            tmux('set-option', '-g', 'automatic-rename', 'off')
            tmux('new-session', '-d', '-s', 'other', '-n', 'duplicate', 'sleep 180')
            tmux('new-window', '-d', '-t', 'other:', '-n', 'duplicate', 'sleep 180')
            ids = []
            windows = []
            for i in range(3):
                identifier, command = seed_native('native-'+str(i))
                ids.append(identifier)
                windows.append(tmux('new-window', '-d', '-P', '-F', '#{window_id}', '-t', 'fixture:', '-n', 'Common' if args.here_only and i else 'native-'+str(i),
                                    '-c', str(workspace), command))
            tmux('select-window', '-t', windows[0])
            until = time.monotonic() + 20
            while True:
                initial_bindings = bindings()
                if len(initial_bindings) == 3 and all(initial_bindings.values()):
                    break
                assert time.monotonic() < until, 'native bindings unavailable'
                time.sleep(.1)
            capture_until = time.monotonic() + 20
            report['initial_capture_attempts'] = []
            while True:
                cli('monitor-refresh')
                values = subprocess.check_output([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),'restore','--json'],env=env,cwd=root,text=True)
                actual = json.loads(values)
                verified = [p['binding'] for session in actual['sessions'] for tab in session['tabs'] for p in tab['panes'] if p.get('binding')]
                report['initial_capture_attempts'].append(dict(status=actual.get('observation_status'),
                    unavailable=actual.get('unavailable'), bindings=len(verified)))
                ready = sorted(ids) == sorted(p['conversation_id'] for p in verified)
                if ready and (not args.bound_restore_only or actual.get('observation_status') == 'complete'):
                    break
                assert time.monotonic() < capture_until, ('initial capture not ready', actual)
            assert sorted(ids)==sorted(p['conversation_id'] for p in verified), (actual, initial_bindings)
            assert all(p.get('build_sha256') and p.get('model_provider') and p.get('endpoint') for p in verified), verified
            report['checks'] += ['installed-roster-three-exact-native-conversations', 'cwd-account-build-remote-endpoint-observed']
            if args.bound_restore_only:
                from restore_binding_evidence_acceptance import run_case
                run_case(tmux,bindings,ids,windows,workspace,report,cli,root,env,prefix,wake,seed_native,endpoint)
            elif args.corrections_only:
                from session_binding_correction_acceptance import run_case
                run_case(tmux,bindings,ids,windows,workspace,report,cli,root,env,prefix,wake)
            elif args.binding_observer_only:
                from session_binding_observer_acceptance import binding_observer_case
                binding_observer_case(tmux, ids, windows, workspace, report, root, env, wake, args.binary, endpoint)
            elif args.identity_config_only:
                from session_identity_config_acceptance import identity_config_case
                identity_config_case(tmux, ids, windows, workspace, report, root, env, wake, args.binary, endpoint)
            elif args.launches_only:
                from session_launch_acceptance import launch_case
                launch_case(tmux, workspace, report, root, env, prefix, wake, args.binary, endpoint)
            elif args.bindings_only:
                from session_binding_acceptance import binding_case
                binding_case(tmux, ids, windows, workspace, report, root, env, wake, args.binary, endpoint)
            elif args.recent_pending_only:
                from restore_recent_acceptance import pending_case
                pending_case(tmux, bindings, ids, windows, workspace, report, cli, root, env, prefix, wake, seed_native, args.binary)
            elif args.recent_stale_context_only:
                from restore_recent_acceptance import stale_context_case
                stale_context_case(tmux, bindings, ids, windows, workspace, report, cli, env, prefix, wake)
            elif args.recent_overlap_only:
                from restore_recent_acceptance import overlap_case
                overlap_case(tmux, bindings, ids, windows, workspace, report, cli, env, prefix, wake, seed_native)
            elif args.recent_single_pin_only:
                from restore_recent_acceptance import single_pin_case
                single_pin_case(tmux, ids, windows, workspace, report, cli, env, prefix, wake)
            elif args.recent_moved_only:
                from restore_current_views_acceptance import current_views_case
                current_views_case(tmux,bindings,ids,windows,workspace,report,cli,root,env,prefix,wake,args.binary,seed_native)
            elif args.recent_only:
                from restore_recent_acceptance import recent_case
                recent_case(tmux, bindings, ids, windows, workspace, report, cli, root, env, prefix, wake, seed_native)
            elif args.shared_cwd_only:
                from restore_shared_cwd_acceptance import run_case
                run_case(tmux,bindings,ids,windows,workspace,report,cli,root,env,prefix,wake,args.binary,seed_native)
            elif args.associated_here_only:
                from restore_here_catalog_acceptance import unbound_here_case
                unbound_here_case(tmux,bindings,ids,windows,workspace,report,cli,root,env,prefix,wake,args.binary,seed_native,associated=True)
            elif args.unbound_here_only:
                from restore_here_catalog_acceptance import unbound_here_case
                unbound_here_case(tmux,bindings,ids,windows,workspace,report,cli,root,env,prefix,wake,args.binary,seed_native)
            elif args.retired_build_only:
                from restore_retired_build_acceptance import retired_build_case
                retired_build_case(tmux, bindings, ids, windows, workspace, report, cli, root, env, prefix, wake, args.binary, endpoint)
            elif args.home_store_only:
                from restore_in_place_acceptance import home_store_case
                home_store_case(tmux, bindings, ids, windows, workspace, report, cli, root, env, prefix, wake)
            elif args.in_place:
                shared = root/'byobu-state'
                shared.mkdir(exist_ok=True)
                (shared/'shared-session').write_text('fixture\n')
                Path(env['HOME']).mkdir(exist_ok=True)
                def restore(*argv, extra=None):
                    command = [str(prefix/'bin/codex-wake'), '--wake-root', str(wake), 'restore', *argv, '--json']
                    return json.loads(subprocess.check_output(command, text=True, env=env | (extra or {}), cwd=root))
                from restore_in_place_acceptance import run_case
                run_case(tmux, restore, bindings, ids, windows, workspace, report, cli, root, env, prefix, wake)
            elif args.here_only:
                from restore_here_acceptance import here_case
                report['here'] = here_case(root, env, prefix, wake, workspace, tmux, ids, windows, bindings, cli)
                report['checks'].extend(report['here']['checks'])
            else:
                shared = root/'byobu-state'
                shared.mkdir(exist_ok=True)
                (shared/'shared-session').write_text('fixture\n')
                Path(env['HOME']).mkdir(exist_ok=True)
                def restore(*argv, extra=None):
                    args = [str(prefix/'bin/codex-wake'), '--wake-root', str(wake), 'restore', *argv, '--json']
                    return json.loads(subprocess.check_output(args, text=True, env=env | (extra or {}), cwd=root))
                before = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in wake.rglob('*') if p.is_file()}
                assert {group['name'] for group in restore()['sessions']} == {'fixture', 'other'}
                assert len(restore('--all', '--dry-run')['outcomes']) == 6
                assert len(restore('--all', '--session', 'other', '--dry-run')['outcomes']) == 2
                assert not list((wake/'tab-recovery').glob('restore-*.json'))
                assert before == {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in wake.rglob('*') if p.is_file()}
                ambiguous = subprocess.run([str(prefix/'bin/codex-wake'), '--wake-root', str(wake), 'restore',
                                            '--session','other','--title','duplicate','--json'], env=env,
                                           cwd=root, text=True, capture_output=True, timeout=10)
                assert ambiguous.returncode == 2 and json.loads(ambiguous.stdout)['status'] == 'invalid_selection'
                receiver = root/'ssh-receiver'
                argv = [str(prefix/'bin/codex-wake'), '--wake-root', str(wake), 'restore', '--dry-run',
                        '--title', 'native-0', '--json']
                receiver.write_text('#!/bin/sh\ntest -n "$SSH_CONNECTION" || exit 1\n'
                                    + 'exec env -i SSH_CONNECTION="$SSH_CONNECTION" SSH_TTY="$SSH_TTY" ' + shlex.join([f'{k}={v}' for k,v in env.items()] + argv) + '\n')
                receiver.chmod(0o700)
                with loopback_ssh(receiver) as ssh_config:
                    ssh = subprocess.run(['ssh','-tt','-F',str(ssh_config),'fixture','restore'],
                                         stdin=subprocess.DEVNULL, capture_output=True,text=True,timeout=20,check=True)
                ssh_result = json.loads(ssh.stdout)
                assert ssh_result['default_session'] == 'fixture' and ssh_result['current_session'] is None
                assert ssh_result['outcomes'][0]['conversation_id'] == ids[0], ssh_result
                # Run inside an actual Byobu/tmux pane; let tmux set both containing-session variables.
                inside = root/'inside.json'
                override = root/'override.json'
                base = [str(prefix/'bin/codex-wake'), '--wake-root', str(wake), 'restore', '--preview', '--json']
                script = shlex.join(base+['1'])+' > '+shlex.quote(str(inside))+ ' && '+shlex.join(
                    base+['--session','fixture','1'])+' > '+shlex.quote(str(override))
                tmux('new-window','-d','-t','other:','-n','inspector',script)
                until = time.monotonic()+15
                while not override.exists() or override.stat().st_size == 0:
                    assert time.monotonic() < until, 'Attached shell inspection failed'
                    time.sleep(.05)
                assert json.loads(inside.read_text())['current_session']=='other'
                assert json.loads(inside.read_text())['outcomes'][0]['session']=='other'
                assert json.loads(override.read_text())['outcomes'][0]['conversation_id']==ids[0]
                report['checks'] += ['server-all-and-session-narrowing','ambiguous-title-refused',
                                     'real-SSH-shared-session-default','attached-numeric-selector-and-explicit-override']
                initial = restore('--preview','1-3')
                assert [o['status'] for o in initial['outcomes']]==['already_attached']*3, initial
                assert all(o['actual']['session']=='fixture' for o in initial['outcomes']), initial
                report['checks'].append('native-shell-preview-range')
                subprocess.run(['byobu-session-state','save','test','fixture'], check=True, env=env, cwd=root)
                tmux('rename-session','-t','fixture','moved')
                moved_only = restore('--dry-run','1')
                assert moved_only['outcomes'][0]['actual']['session'] == 'moved', moved_only
                tmux('kill-window','-t',windows[1])
                tmux('kill-window','-t',windows[2])
                subprocess.run(['byobu-session-state','restore','--no-restart-processes','test','fixture'], check=True, env=env, cwd=root)
                tmux('set-option','-g','automatic-rename','off')
                target = 'fixture:2'
                fmt = '#{window_id} #{pane_id} #{pane_pid}'
                original = tmux('display-message','-p','-t',target,fmt)
                pane = original.split()[1]
                draft='SAVED815_UNSENT'
                tmux('send-keys','-l','-t',pane,draft)
                tmux('respawn-pane','-k','-t','fixture:3','exec sleep 100')
                busy = tmux('display-message','-p','-t','fixture:3',fmt)
                focus = tmux('display-message','-p','-t','fixture:','#{window_id}')
                preview = restore('--preview','--session','fixture','1-3')
                assert [o['status'] for o in preview['outcomes']]==['already_attached','restoreable','restoreable'], preview
                assert preview['outcomes'][0]['actual']['session']=='moved'
                assert preview['outcomes'][2]['expected']['index'] > 3
                applied = restore('--session','fixture','1-3')
                attempts = [applied]
                until = time.monotonic() + 20
                while any(o['status'] in ('uncertain', 'held') for o in applied['outcomes']):
                    assert time.monotonic() < until, attempts
                    assert all(o['status'] in ('already_attached', 'resumed', 'uncertain', 'held')
                               for o in applied['outcomes']), applied
                    time.sleep(.2)
                    applied = restore('--session','fixture','1-3')
                    attempts.append(applied)
                assert applied['outcomes'][0]['status'] == 'already_attached', applied
                assert all(o['status'] in ('already_attached', 'resumed') for o in applied['outcomes']), applied
                report['recovery_attempts'] = attempts
                assert applied['outcomes'][2]['actual']['index'] > 3
                assert applied['outcomes'][2]['actual']['title'] == 'native-2-restored'
                assert tmux('display-message','-p','-t','fixture:3',fmt) == busy
                assert tmux('display-message','-p','-t','fixture:3','#{pane_current_command}') == 'sleep'
                again = restore('--session','fixture','1-3')
                assert [o['status'] for o in again['outcomes']]==['already_attached']*3,again
                assert tmux('display-message','-p','-t',pane,fmt)==original
                assert draft in tmux('capture-pane','-p','-t',pane)
                assert tmux('display-message','-p','-t','fixture:','#{window_id}') == focus, (focus,tmux('list-windows','-t','fixture','-F','#{window_index}:#{window_id} #{window_active} #{window_name}'))
                final_bindings = bindings()
                assert final_bindings[ids[0]] == initial_bindings[ids[0]] and all(len(final_bindings[i]) == 1 for i in ids)
                report['actual_outcomes'] = applied['outcomes']
                report['checks'] += ['supported-byobu-layout-restored','moved-conversation-reused','occupied-slot-preserved-new-tab','shell-draft-pid-and-focus-preserved','repeat-single-native-client']
                daemon.terminate()
                daemon.wait(timeout=10)
                archived = home.with_name('original-account')
                home.rename(archived)
                home.mkdir(mode=0o700)
                try:
                    stale = restore('--preview', '1')['outcomes'][0]
                    assert stale['status'] == 'held' and stale['reason'] == 'local_evidence_unavailable', stale
                finally:
                    home.rmdir()
                    archived.rename(home)
                report['checks'].append('unavailable-native-store-evidence-held')
            report['status'] = 'PASS'
        except BaseException as error:
            report.update(status='FAIL', error=str(error)[:3000])
            if isinstance(error, subprocess.CalledProcessError):
                report['command_stderr'] = (error.stderr or '')[-2000:]
                report['command_stdout'] = (error.stdout or '')[-6000:]
            raise
        finally:
            tmux('kill-server', check=False)
            if daemon:
                daemon.terminate()
                try:
                    daemon.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    daemon.kill()
                    daemon.wait(timeout=5)
            trap.shutdown()
            trap.server_close()
            until = time.monotonic()+5
            while any(process_identity(pid) == identity for pid, identity in owned.items()) and time.monotonic()<until:
                time.sleep(.05)
            report['owned_processes_remaining'] = [pid for pid, identity in owned.items() if process_identity(pid) == identity]
            report['owned_environment_processes_remaining'] = []
            for proc in Path('/proc').iterdir():
                if not proc.name.isdigit():
                    continue
                try:
                    if ('CODEX_HOME='+str(home)).encode() in (proc/'environ').read_bytes().split(b'\0'):
                        report['owned_environment_processes_remaining'].append(int(proc.name))
                except OSError:
                    pass
            report['trap_requests'] = calls
            report['elapsed_seconds'] = round(time.monotonic()-started, 3)
            report['budget_breach'] = report['elapsed_seconds'] > report['budget_seconds']
            report['owned_namespace_removed'] = subprocess.run(
                ['tmux', '-S', mux, 'list-sessions'], capture_output=True, timeout=5).returncode != 0
            if calls or report['owned_processes_remaining'] or report['owned_environment_processes_remaining'] or report['budget_breach']:
                report['status'] = 'FAIL'
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report))
    return 0 if report['status']=='PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
