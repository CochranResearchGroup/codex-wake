"""Schedule bounded destination inventory outside the terminal monitor's I/O budget."""
from contextlib import contextmanager
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import threading
import time

from .process import boot_id_value
from .shortcut_store import private_directory, read, write


def scope_key(config):
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()


def _read(path):
    try:
        return read(path)
    except FileNotFoundError:
        return {}


def _due(prior):
    return prior.get('boot') != boot_id_value() or time.monotonic() >= prior.get('next', 0)


def _lease(path):
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError('invalid_observation_lease')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except BlockingIOError:
        os.close(fd)
        return None
    except BaseException:
        os.close(fd)
        raise


class MonitorObservations:
    def __init__(self):
        self.retained = {}
        self.workers = {}
        self.threads = None
        self.launch_gate = threading.Lock()
        self.local = threading.local()

    @contextmanager
    def background(self):
        """The long-lived monitor can share its interpreter with bounded I/O workers."""
        self.threads = []
        try:
            yield
        finally:
            for thread in self.threads:
                thread.join()
            self.threads = None

    def _start(self, root, alias, account, key, fd):
        if self.threads is None:
            # A one-shot refresh exits before the remote command completes.
            self.workers = {k:p for k,p in self.workers.items() if p.poll() is None}
            argv = [sys.executable, '-m', 'codex_wake.direct_ssh_observation',
                    str(root), alias, account, key, str(fd)]
            self.workers[key] = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True, pass_fds=(fd,))
            return
        self.threads = [thread for thread in self.threads if thread.is_alive()]
        if len(self.threads) >= 2:
            return
        lease = os.dup(fd)
        def probe():
            try:
                self.local.launch_gate = self.launch_gate
                observe(root, alias, account, key, lease)
            except (OSError, ValueError):
                pass
            finally:
                del self.local.launch_gate
                os.close(lease)
        thread = threading.Thread(target=probe, name='ssh-inventory')
        try:
            thread.start()
        except BaseException:
            os.close(lease)
            raise
        self.threads.append(thread)

    def get(self, root, alias, config, *, schedule):
        key = scope_key(config)
        now = time.monotonic()
        prior, next_read = self.retained.get((root, key), ({}, 0))
        if now < next_read:
            return prior
        directory = root / 'direct-ssh' / 'observations' / key
        prior = _read(directory / 'state.json')
        if schedule and _due(prior) and now >= next_read:
            private_directory(directory)
            fd = _lease(directory / 'observe.lock')
            if fd is not None:
                try:
                    # Another monitor may have finished between read and lock.
                    prior = _read(directory / 'state.json')
                    if _due(prior):
                        self._start(root, alias, config['account'], key, fd)
                finally:
                    os.close(fd)
        # The shared retry is kept on disk. A shortened read interval only
        # checks for the completion of an owned worker, without a new SSH call.
        until = now + .5 if _due(prior) else prior['next']
        if len(self.retained) >= 256 and (root, key) not in self.retained:
            self.retained.pop(next(iter(self.retained)))
        self.retained[(root, key)] = prior, until
        return prior


observations = MonitorObservations()


def persist_observation(root, directory, observed):
    from .restore_history import digest
    for ref, layout in observed.get('payload', {}).get('nested_layouts', {}).items():
        if digest(layout) != ref:
            raise ValueError('destination_mux_layout_unverified')
        path = root / 'direct-ssh' / 'layouts' / (ref + '.json')
        if not path.exists():
            write(path, layout)
    payload = observed.get('payload')
    if payload and 'nested_layouts' in payload:
        observed = dict(observed, payload={k:v for k,v in payload.items() if k != 'nested_layouts'})
    write(directory / 'state.json', observed)


def observe(root, alias, account, expected_key, lease):
    from .direct_ssh import Observations, route
    config = route(root, alias, account)
    key = scope_key(config)
    if key != expected_key:
        return 1
    directory = root / 'direct-ssh' / 'observations' / key
    if not os.path.samestat(os.fstat(lease), (directory / 'observe.lock').stat()):
        return 1
    # Acquire on this very open file description; a receiver invoked without
    # the parent's lease cannot start a competing observation.
    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
    prior = _read(directory / 'state.json')
    if _due(prior):
        persist_observation(root, directory, Observations.probe(config, prior))
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('alias')
    parser.add_argument('login')
    parser.add_argument('key')
    parser.add_argument('lease', type=int)
    args = parser.parse_args()
    return observe(args.root, args.alias, args.login, args.key, args.lease)


if __name__ == '__main__':
    raise SystemExit(main())
