"""Measure installed monitor recovery tracking with 46 local and four OpenSSH views."""
import argparse
from collections import Counter
from contextlib import ExitStack
import getpass
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import socket
import sqlite3
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from restore_loopback_ssh import endpoint
from websockets.sync.server import unix_serve

from codex_wake import measurements
from codex_wake.controller_hosts import HostRegistry
from codex_wake.native_clock import configuration
from codex_wake.shortcut_store import write


def sample_tree(owner, identities=None):
    cpu = rss = writes = 0
    processes = {}
    pending = [owner]
    seen = set()
    while pending:
        pid = pending.pop()
        if pid in seen:
            continue
        seen.add(pid)
        proc = Path('/proc', str(pid))
        try:
            # Linux supplies comm, birth, CPU and RSS in one record. Reading
            # comm again after exec or exit can mislabel that measured image.
            header, counters = (proc / 'stat').read_text().rsplit(')', 1)
            name = header.split('(', 1)[1]
            fields = counters.split()
            try:
                io = dict(line.split(': ') for line in (proc / 'io').read_text().splitlines())
            except PermissionError:
                # Setgid tmux control clients withhold /proc/PID/io.
                io = {'write_bytes': '0'}
            sub = [int(p) for thread in (proc / 'task').iterdir()
                   for p in (thread / 'children').read_text().split()]
        except (FileNotFoundError, ProcessLookupError):
            continue
        if identities is not None:
            identities[pid] = fields[19]
        pending.extend(sub)
        cpu += sum(int(fields[i]) for i in (11, 12, 13, 14))
        resident = int(fields[21]) * os.sysconf('SC_PAGE_SIZE')
        processes[name] = processes.get(name, 0) + resident
        rss += int(fields[21])
        writes += int(io['write_bytes'])
    return cpu / os.sysconf('SC_CLK_TCK'), rss * os.sysconf('SC_PAGE_SIZE'), writes, processes


def tracking_files(wake):
    folders = ['environment-roster', 'former-tabs']
    return {str(p.relative_to(wake)): p.stat().st_mtime_ns for folder in folders
            for p in (wake / folder).rglob('*') if p.is_file() and p.suffix in ('.sqlite', '.json')}


def read_state(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}


def run(root, mode, seconds, outage_seconds, identities):
    enabled = mode == 'enabled'
    wake, home = root / 'wake', root / 'home'
    wake.mkdir(mode=0o700)
    (home / 'app-server-control').mkdir(parents=True)
    stable_config = configuration() or ''
    env = dict(PATH=os.environ['PATH'], TERM='xterm-256color', HOME=str(root),
               CODEX_HOME=str(home), CODEX_WAKE_STABLE_TIME_CONFIG=stable_config)
    cli = Path(sys.executable).parent / 'codex-wake'
    native_path = home / 'app-server-control/app-server-control.sock'
    native = 'unix://' + str(native_path)
    mux = root / 'mux'
    binary = root / 'codex'
    subprocess.run(['cc', '-x', 'c', '-o', binary, '-'], input='#include <unistd.h>\nint main(){for(;;)pause();}',
                          text=True, check=True, capture_output=True)
    ids = [str(uuid.UUID(int=i+1)) for i in range(50)]
    native_methods = Counter()
    remote_methods = Counter()
    remote_methods_by_pid = {}
    destination_requests = root / 'destination-requests'
    remote_path = root / 'dest.sock'
    remote_native = 'unix://' + str(remote_path)
    def protocol(ws, counters, threads):
        for raw in ws:
            value = json.loads(raw)
            if 'id' not in value:
                continue
            method = value['method']
            counters[method] += 1
            if counters is remote_methods:
                peer_pid = struct.unpack('3i', ws.socket.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]
                remote_methods_by_pid.setdefault(peer_pid, Counter())[method] += 1
            if method == 'initialize':
                result = dict(codexHome=str(home), userAgent='isolated-fixture')
            elif method == 'thread/loaded/list':
                result = dict(data=threads, nextCursor=None)
            elif method == 'thread/list':
                result = dict(data=[dict(id=i, cwd=str(root), modelProvider='fixture') for i in threads], nextCursor=None)
            elif method == 'thread/read':
                i = value['params']['threadId']
                result = dict(thread=dict(id=i, name='thread-'+str(ids.index(i)), cwd=str(root),
                                         modelProvider='fixture', status=dict(type='idle', activeFlags=[])))
            else:
                raise ValueError(method)
            ws.send(json.dumps(dict(id=value['id'], result=result)))

    def command(*parts):
        return subprocess.check_output(parts, env=env, cwd=root, text=True, timeout=30).strip()

    def tm(*parts):
        return command('tmux', '-S', str(mux), *parts)

    with ExitStack() as stack:
        from functools import partial
        for path, counter, threads in [(native_path,native_methods,ids[:46]), (remote_path,remote_methods,ids[46:])]:
            server = stack.enter_context(unix_serve(partial(protocol, counters=counter, threads=threads), path=str(path)))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
        profile = root / 'destination.json'
        prefix = [str(cli), 'ssh-views', 'destination', '--config', str(profile)]
        receiver = root / 'receiver'
        receiver.write_text('#!'+sys.executable+'\nimport os, shlex\n'
            +'args=shlex.split(os.environ.get("SSH_ORIGINAL_COMMAND",""))\n'
            +'os.environ.update('+repr({k:env[k] for k in ('HOME','CODEX_HOME','TERM','CODEX_WAKE_STABLE_TIME_CONFIG')})+')\n'
            +'os.chdir('+repr(str(root))+')\n'
            +'if args[:1]==["manual"] and args[1:] in '+repr([[i] for i in ids[-4:]])+':\n'
            +'    os.execv('+repr(str(binary))+', '+repr([str(binary),'--remote',remote_native,'resume'])+'+args[1:])\n'
            +'if args[:5]=='+repr(prefix)+' and args[5:6]==["inventory"]:\n'
            +'    with open('+repr(str(destination_requests))+', "a") as journal:\n'
            +'        print(os.environ["WAKE_BENCH_REQUEST"], os.getpid(), file=journal)\n'
            +'    os.execv(args[0],args)\nraise SystemExit(2)\n')
        receiver.chmod(0o700)
        listeners = []
        ssh_config = stack.enter_context(endpoint(receiver, on_listen=listeners.append, benchmark_request_ids=True))
        ssh_config.chmod(0o600)
        transport = root / 'inventory-ssh'
        attempts = root / 'requests'
        transport.write_text('#!/bin/sh\necho "$$" >> '+shlex.quote(str(attempts))+'\n'
            +'exec /usr/bin/ssh -o "SetEnv=WAKE_BENCH_REQUEST=$$" "$@"\n')
        transport.chmod(0o700)
        registry = root / 'registry.sqlite'
        owner = HostRegistry(registry).register('fixture-host', 'fixture-linux', kind='linux',
            authority='test-owner', destination='fixture', command=shlex.join(prefix),
            ssh_executable=str(transport), operator=True)['target']
        route_file = wake / 'direct-ssh/routes/fixture.json'
        write(route_file, dict(owner=owner, registry=str(registry), account=getpass.getuser(), ssh_config=str(ssh_config)))
        write(profile, dict(owner=owner, hostname=socket.gethostname(), account=getpass.getuser(),
                            harness=dict(codex=str(binary), codex_home=str(home), endpoint=remote_native)))
        windows = []
        for i, identifier in enumerate(ids):
            argv = ([str(binary),'--remote',native,'resume',identifier] if i < 46 else
                    ['ssh','-tt','-F',str(ssh_config),'fixture','manual',identifier])
            sub = ['new-window','-t','fixture:'] if i else ['new-session','-s','fixture']
            windows.append(tm(*sub,'-d','-P','-F','#{window_id}','-n','tab-'+str(i),
                              '-c',str(root),shlex.join(argv)))
            if not i:
                stack.callback(subprocess.run, ['tmux','-S',str(mux),'kill-server'], capture_output=True)
                tm('set-option','-g','automatic-rename','off')
            tm('select-pane','-t',windows[-1],'-T','thread-'+str(i))
        write(wake/'controller-tabs.json', dict(schema_version=1, workspaces=dict(fixture=dict(
            kind='tmux', socket_path=str(mux), session_id='$0'))))
        # The comparison arm bypasses exactly the two tracking consumers in
        # this process. Its fixture, registered route and installed code match.
        # Keep module/serve operands on argv for the owner's identity check.
        module = ['codex_wake.tab_monitor','--serve',str(wake)]
        runner = [sys.executable,'-m',*module]
        if not enabled:
            runner = [sys.executable,'-c',
                'from codex_wake import direct_ssh,tab_monitor; import sys; '
                'direct_ssh.discover=lambda *a,**kw:None; '
                'tab_monitor.TabMonitor._remember_former_tabs=lambda *a:True; '
                'tab_monitor.main(sys.argv[2:])', *module]
        log = stack.enter_context((root/'monitor.log').open('wb'))
        monitor = subprocess.Popen(runner,cwd=root,env=env,stdout=log,stderr=log)
        def stop():
            monitor.terminate()
            monitor.wait(timeout=15)
        stack.callback(stop)
        snap = wake/'tab-monitor/snapshot.json'
        start = time.monotonic()
        db = wake/'former-tabs/bindings.sqlite'
        while True:
            rows = read_state(snap).get('resources', [])
            panes = [p for row in rows for p in row['traits']['panes']]
            local = sum(bool(p.get('binding')) for p in panes)
            remote = sum(bool((p.get('direct_ssh') or {}).get('conversation')) for p in panes)
            present = 0
            if db.exists():
                with sqlite3.connect(db) as con:
                    present = con.execute('SELECT count(*) FROM bindings WHERE present=1').fetchone()[0]
            if len(rows)==50 and local==46 and (not enabled or (remote==4 and present==46)):
                break
            if time.monotonic()-start > 65 or monitor.poll() is not None:
                raise RuntimeError(('binding barrier',len(rows),local,remote,present,read_state(wake/'tab-monitor/owner.json').get('last_error'),
                    [p.get('direct_ssh',{}) for p in panes if p.get('direct_ssh')][:1],
                    (root/'monitor.log').read_text()[-500:]))
            time.sleep(.25)
        sample_tree(int(tm('display-message','-p','#{pid}')), identities)
        sample_tree(listeners[0].pid, identities)
        def requests():
            return attempts.read_text().splitlines() if attempts.exists() else []
        results = {}
        for phase in ('idle','changes','outage'):
            duration = outage_seconds if phase=='outage' else seconds
            if phase=='outage':
                listeners[0].terminate()
                listeners[0].wait(timeout=5)
            started = time.monotonic()
            before = sample_tree(monitor.pid, identities)
            first = measurements.snapshot()
            last_files = tracking_files(wake)
            changes = Counter()
            n_requests = len(requests())
            native_before = native_methods.copy()
            remote_before = remote_methods.copy()
            rss = before[1]
            peak_components = before[3]
            intervals = []
            interval_start = started
            interval_sample = before
            interval_rss = rss
            samples = 0
            scheduled = 0
            bursts = 0
            last_publication = snap.stat().st_mtime_ns
            publications = 0
            retries = []
            next_clock = started + duration
            while True:
                if time.monotonic() >= next_clock:
                    lo, hi = measurements.elapsed_bounds(first, measurements.snapshot())
                    if lo >= duration:
                        break
                    next_clock = time.monotonic()+max(.1, duration-lo)
                if phase=='changes' and time.monotonic() >= scheduled:
                    for j in range(5):
                        tm('rename-window','-t',windows[j],'burst-'+str(bursts)+'-'+str(j))
                    scheduled = time.monotonic()+5
                    bursts += 1
                reading = sample_tree(monitor.pid, identities)
                if reading[1] > rss:
                    rss, peak_components = reading[1], reading[3]
                interval_rss = max(interval_rss, reading[1])
                if time.monotonic()-interval_start >= 10:
                    intervals.append(dict(cpu_seconds=reading[0]-interval_sample[0],
                        peak_rss_bytes=interval_rss, disk_write_bytes=reading[2]-interval_sample[2]))
                    interval_start, interval_sample, interval_rss = time.monotonic(), reading, reading[1]
                samples += 1
                current = tracking_files(wake)
                changes.update(p for p,v in current.items() if last_files.get(p)!=v)
                last_files = current
                mt = snap.stat().st_mtime_ns
                if mt!=last_publication:
                    publications += 1
                    last_publication = mt
                for state_file in (wake/'direct-ssh/observations').glob('*/state.json'):
                    state = read_state(state_file)
                    info = (state_file.parent.name,state.get('status'),state.get('next'),state.get('delay'))
                    if not retries or retries[-1]!=info:
                        retries.append(info)
                time.sleep(.1)
            after = sample_tree(monitor.pid, identities)
            lo, hi = measurements.elapsed_bounds(first, measurements.snapshot())
            changed_by_directory = Counter()
            for path, count in changes.items():
                changed_by_directory[str(Path(path).parent)] += count
            phase_requests = requests()[n_requests:]
            results[phase] = dict(elapsed_seconds=[lo,hi], cpu_seconds=after[0]-before[0],
                cpu_percent_one_core=(after[0]-before[0])*100/lo, peak_tree_rss_bytes=rss,
                disk_write_bytes=after[2]-before[2], peak_rss_by_process_name=peak_components,
                sample_intervals=intervals,
                changed_tracking_files=dict(changed_by_directory), inventories=len(phase_requests), request_ids=phase_requests,
                monitor_publications=publications, samples=samples, renamed_windows=5*bursts,
                native_methods=dict(native_methods-native_before), remote_native_methods=dict(remote_methods-remote_before),
                shared_observations=retries)
            print(mode,phase,results[phase]['cpu_percent_one_core'],rss,flush=True)
        if enabled:
            assert len(retries) and len({s[0] for s in retries})==1
        accepted = [line.split() for line in destination_requests.read_text().splitlines()] if destination_requests.exists() else []
        # The installed destination receiver execs the CLI in place. Its Unix
        # peer PID therefore ties native calls to the source SSH invocation.
        lifecycle = dict(attempts=requests(), receivers=accepted,
                         native_methods={str(pid): dict(counts) for pid, counts in remote_methods_by_pid.items()})
        return dict(mode=mode, phases=results, local_bound=local, remote_bound=remote,
                    former_tab_rows=present, remote_request_lifecycle=lifecycle)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--seconds', type=int, default=65)
    parser.add_argument('--outage-seconds', type=int, default=125)
    parser.add_argument('--mode', choices=['enabled','disabled'],required=True)
    parser.add_argument('--receipt',type=Path,required=True)
    args = parser.parse_args()
    assert not args.receipt.exists()
    import codex_wake
    package = Path(codex_wake.__file__).resolve().parent
    assert package.is_relative_to(Path(sys.prefix).resolve()) and 'site-packages' in package.parts
    assert not os.environ.get('PYTHONPATH')
    repo = Path(__file__).resolve().parents[1]
    source = subprocess.check_output(['git','rev-parse','HEAD'], cwd=repo,text=True).strip()
    files = sorted((repo/'src/codex_wake').rglob('*.py'))
    digest = hashlib.sha256()
    for reference in files:
        name = reference.relative_to(repo/'src/codex_wake')
        data = (package/name).read_bytes()
        assert data == reference.read_bytes(), str(name)+' is different from installed package'
        digest.update(str(name).encode()+b'\0'+hashlib.sha256(data).digest())
    identities = {}
    with tempfile.TemporaryDirectory(prefix='wake820-') as directory:
        result=run(Path(directory),args.mode,args.seconds,args.outage_seconds, identities)
    for attempt in range(25):
        remaining = {}
        for pid, birth in identities.items():
            try:
                fields = Path('/proc',str(pid),'stat').read_text().rsplit(')',1)[1].split()
            except FileNotFoundError:
                continue
            if fields[19] == birth:
                remaining[pid] = fields[0]
        if not remaining:
            break
        time.sleep(.2)
    result.update(source_commit=source, installed_source_sha256=digest.hexdigest(), verified_files=len(files),
                  fixture_process_identities=len(identities), remaining_fixture_processes=remaining)
    result.update(package=str(package),platform=platform.platform(),python=sys.version,
                  method='sampled monitor tree inclusive of reaped child CPU and writes; RSS sampled at 100ms',
                  seconds_requested=args.seconds, outage_seconds_requested=args.outage_seconds,
                  comparison='same installed code and route; disabled bypasses history persistence and direct SSH discovery',
                  write_counter='monitor and waited descendants /proc/io write_bytes plus readable live children; '
                    'setgid tmux client io is withheld until reaped; destination/fixture writes excluded')
    args.receipt.write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':
    main()
