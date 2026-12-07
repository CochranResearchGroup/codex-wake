"""Standalone Wake lifecycle with durable activation and host-owned service adapters.

Quiescence adapters must retain admission custody until resume(lease), including
across updater crashes. A one-time idle observation is not a quiescence lease.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from .release_set import verify_release_set, fetch_release_set, fetch_withdrawal
from .release_admission import admission, UpdateHeld

_VERSION = re.compile(r'[A-Za-z0-9][A-Za-z0-9.+-]{0,63}')


def _save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name('.' + path.name + '.' + uuid4().hex)
    try:
        with temporary.open('x') as stream:
            os.chmod(temporary, 0o600)
            json.dump(value, stream, sort_keys=True, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        if os.name != 'nt':
            descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
    finally:
        temporary.unlink(missing_ok=True)


def _inventory(root):
    result = {}
    for path in sorted(root.rglob('*')):
        name = str(path.relative_to(root))
        if path.is_symlink():
            result[name] = {'link': os.readlink(path)}
        elif path.is_file():
            with path.open('rb') as stream:
                result[name] = {'sha256': hashlib.file_digest(stream, 'sha256').hexdigest(),
                                'mode': path.stat().st_mode & 0o777}
        elif not path.is_dir():
            raise ValueError('unsupported package file')
    return result


class CommandAdapter:
    """Configured argument-vector commands, with JSON quiesce/verify responses."""
    def __init__(self, commands):
        self.commands = commands

    def _run(self, operation, *arguments, response=False):
        command = self.commands.get(operation)
        if not isinstance(command, list) or not command or not all(isinstance(x, str) for x in command):
            raise ValueError('missing host adapter command: ' + operation)
        result = subprocess.run([*command, *arguments], check=True, capture_output=True,
                                text=True, timeout=120)
        return json.loads(result.stdout) if response else None

    def quiesce(self, lease): return self._run('quiesce', lease, response=True)
    def preflight(self, version): return self._run('preflight', version, response=True)
    def stop(self): self._run('stop')
    def start(self): self._run('start')
    def resume(self, lease): self._run('resume', lease)
    def verify(self, version): return self._run('verify', version, response=True)


class Lifecycle:
    def __init__(self, config, *, clock=None, adapter=None, discover=None, retrieve=None):
        self.config = config
        self.prefix = Path(config['prefix']).resolve()
        self.state_root = self.prefix / 'lifecycle'
        self.clock = clock or self._trusted_time
        if adapter is not None:
            self.adapter = adapter
        elif config.get('service_manager') == 'systemd-user':
            from .linux_release_services import LinuxServices
            self.adapter = LinuxServices(config)
        elif config.get('service_manager') == 'windows-task':
            from .windows_release_services import WindowsServices
            self.adapter = WindowsServices(config)
        else:
            self.adapter = CommandAdapter(config.get('commands', {}))
        self.discover = discover or self._discover
        self.retrieve = retrieve or self._retrieve

    @staticmethod
    def _discover(channel):
        if channel not in ('stable', 'prerelease'):
            raise ValueError('unknown release channel')
        request = Request('https://api.github.com/repos/CochranResearchGroup/codex-wake/releases?per_page=100',
                          headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'codex-wake-updater'})
        with urlopen(request, timeout=30) as response:
            releases = json.loads(response.read(4 * 1024 * 1024 + 1))
        for release in releases:
            tag = release.get('tag_name', '')
            if (not release.get('draft') and release.get('immutable') is True
                    and tag.startswith('v') and _VERSION.fullmatch(tag)
                    and bool(release.get('prerelease')) == (channel == 'prerelease')):
                return tag
        raise ValueError('no immutable release in channel')

    def _retrieve(self, version, directory):
        result = fetch_release_set(version, directory, Path(self.config['trusted_key']), target=self.config['target'])
        try:
            fetch_withdrawal(version, Path(self.config['trusted_key']), directory / 'wake-withdrawal.sig')
        except HTTPError as error:
            if error.code != 404:
                raise
        else:
            raise ValueError('release_withdrawn')
        return result

    @staticmethod
    def _trusted_time():
        from .native_clock import snapshot, valid_utc
        observation = snapshot()
        if not valid_utc(observation.get('utc')):
            raise ValueError('trusted_time_unavailable')
        return observation['utc']['lower'], observation['utc']['upper']

    @contextmanager
    def _locked(self):
        self.state_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with (self.state_root / 'owner.lock').open('a+b') as stream:
            if os.name == 'nt':
                import msvcrt
                stream.write(b'0')
                stream.flush()
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                yield
            finally:
                if os.name == 'nt':
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)

    def _state(self):
        path = self.state_root / 'state.json'
        return json.loads(path.read_text()) if path.exists() else {'staged': {}, 'failed': {}, 'attempt': None}

    def check(self, version=None):
        with self._locked():
            state = self._state()
            lower, upper = self.clock()
            # Deterministic installation jitter avoids fleet-wide simultaneous checks.
            jitter = int(hashlib.sha256(str(self.prefix).encode()).hexdigest()[:8], 16) % 3600 + 1
            state['next_check_utc'] = upper + 86400 + jitter
            selected = version
            try:
                selected = version or self.discover(self.config.get('channel', 'stable'))
                self._version(selected)
                downloads = self.state_root / 'downloads'
                downloads.mkdir(exist_ok=True)
                directory = downloads / selected
                if directory.exists():
                    verify_release_set(directory, Path(self.config['trusted_key']), target=self.config['target'])
                    # Still check fresh withdrawal metadata for cached immutable assets.
                    self._withdrawal(selected, directory)
                else:
                    self.retrieve(selected, directory)
                state['available'] = {'version': selected, 'directory': str(directory)}
                receipt = self._receipt('available', selected, next_check_utc=state['next_check_utc'])
            except (OSError, URLError) as error:
                state.pop('available', None)
                receipt = self._receipt('check_pending', selected, reason='release_source_unavailable',
                                        detail=type(error).__name__, next_check_utc=state['next_check_utc'])
            except ValueError as error:
                # Never leave an earlier candidate eligible after failed metadata verification.
                state.pop('available', None)
                if str(error) == 'release_withdrawn' and selected is not None:
                    state.setdefault('withdrawn', {})[selected] = True
                receipt = self._receipt('check_rejected', selected, reason=str(error),
                                        next_check_utc=state['next_check_utc'])
            self._persist(state)
            return receipt

    def _withdrawal(self, version, directory):
        signature = directory / ('withdrawal-check-' + uuid4().hex + '.sig')
        try:
            fetch_withdrawal(version, Path(self.config['trusted_key']), signature)
        except HTTPError as error:
            if error.code != 404:
                raise
        else:
            raise ValueError('release_withdrawn')
        finally:
            signature.unlink(missing_ok=True)

    def tick(self, *, startup=False):
        if self.config.get('checks_enabled', True) is False:
            return {'status': 'checks_disabled'}
        lower, upper = self.clock()
        with self._locked():
            state = self._state()
            if state['attempt']:
                return {'status': 'reconciliation_required', 'attempt': state['attempt']['id']}
            due = startup or lower >= state.get('next_check_utc', 0)
            active = state.get('active')
        if active:
            verified = self.verify()
            if verified.get('status') not in ('verified', 'remote_verification_pending'):
                return verified
        checked = self.check() if due else {'status': 'not_due'}
        if checked['status'] in ('available', 'not_due') and self.config.get('automatic_apply', False):
            with self._locked():
                state = self._state()
                available = state.get('available')
            if available:
                if available['version'] not in state['staged']:
                    self.stage(available['version'], Path(available['directory']))
                return self.apply(available['version'])
        return checked

    def status(self):
        with self._locked():
            state = self._state()
            try:
                selected = str(self._current())
            except FileNotFoundError:
                selected = None
            return dict(state, current=selected)

    def _current(self):
        if self.config.get('pointer', 'json' if os.name == 'nt' else 'symlink') == 'json':
            value = json.loads((self.prefix / 'current.json').read_text())
            selected = Path(value['release']).resolve(strict=True)
            if selected != self._version(value['version']):
                raise ValueError('current JSON selection differs from version')
            return selected
        return (self.prefix / 'current').resolve(strict=True)

    def _persist(self, state):
        _save(self.state_root / 'state.json', state)

    def _version(self, version):
        if not isinstance(version, str) or not _VERSION.fullmatch(version):
            raise ValueError('exact release version required')
        return self.prefix / 'releases' / version

    def _receipt(self, status, version, **fields):
        receipt = dict(id=uuid4().hex, status=status, version=version, **fields)
        _save(self.state_root / 'receipts' / (receipt['id'] + '.json'), receipt)
        return receipt

    def stage(self, version, directory):
        destination = self._version(version)
        with self._locked():
            state = self._state()
            if state['attempt']:
                raise ValueError('reconcile interrupted activation before staging')
            verified = verify_release_set(Path(directory), Path(self.config['trusted_key']),
                                          target=self.config['target'])
            if verified['version'] != version:
                raise ValueError('signed release version mismatch')
            destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with tempfile.TemporaryDirectory(prefix='.stage-', dir=destination.parent) as temporary:
                inputs = Path(temporary) / 'input'
                inputs.mkdir()
                for name in ['wake-release.json', 'wake-release.sig', *[item['name'] for item in verified['artifacts']]]:
                    shutil.copyfile(Path(directory) / name, inputs / name)
                # Extraction consumes the same private bytes that were verified.
                verify_release_set(inputs, Path(self.config['trusted_key']), target=self.config['target'])
                package = Path(temporary) / 'package'
                package.mkdir()
                for artifact in verified['artifacts']:
                    output = package if artifact['component'] == 'wake' else package / 'codex'
                    output.mkdir(exist_ok=True)
                    with tarfile.open(inputs / artifact['name'], 'r:gz') as archive:
                        archive.extractall(output, filter='data')
                executables = ('bin/codex-wake.cmd', 'codex/bin/codex.exe') if self.config['target'].startswith('windows-') else ('bin/codex-wake', 'codex/bin/codex')
                for relative in executables:
                    if not (package / relative).is_file():
                        raise ValueError('release lacks complete executable pair')
                metadata = package / 'release-metadata'
                metadata.mkdir()
                for name in ('wake-release.json', 'wake-release.sig'):
                    shutil.copyfile(inputs / name, metadata / name)
                    os.chmod(metadata / name, 0o600)
                inventory = _inventory(package)
                if destination.exists():
                    if _inventory(destination) != inventory:
                        raise ValueError('existing stage differs from verified release')
                else:
                    package.rename(destination)
            state['staged'][version] = inventory
            self._persist(state)
            return self._receipt('staged', version, release=str(destination), artifacts=verified['artifacts'])

    def _held(self, version, reason, **fields):
        return self._receipt('held', version, reason=reason, **fields)

    def _policy(self, version, manual):
        if not manual and not self.config.get('automatic_apply', False):
            return 'automatic_application_disabled'
        pin = self.config.get('fleet_pin')
        if pin and pin != version:
            return 'fleet_version_pin'
        if not manual and 'maintenance_utc' not in self.config:
            return 'maintenance_window_required'
        if not any(window in self.config for window in ('maintenance_utc', 'fleet_window_utc')):
            return None
        lower, upper = self.clock()
        for window in ('maintenance_utc', 'fleet_window_utc'):
            limits = self.config.get(window)
            if limits is None:
                if window == 'maintenance_utc' and not manual:
                    return 'maintenance_window_required'
                continue
            if (not isinstance(limits, list) or len(limits) != 2
                    or not 0 <= limits[0] < limits[1] <= 24):
                raise ValueError('invalid UTC maintenance window')
            start, end = [hour * 3600 for hour in limits]
            if int(lower // 86400) != int(upper // 86400) or not (start <= lower % 86400 and upper % 86400 < end):
                return 'outside_' + window
        return None

    def _select(self, version):
        destination = self._version(version)
        if self.config.get('pointer', 'json' if os.name == 'nt' else 'symlink') == 'json':
            _save(self.prefix / 'current.json', {'version': version, 'release': str(destination)})
            return
        temporary = self.prefix / ('.current-' + uuid4().hex)
        try:
            temporary.symlink_to(destination)
            os.replace(temporary, self.prefix / 'current')
        finally:
            temporary.unlink(missing_ok=True)

    def _verify(self, version):
        result = self.adapter.verify(version)
        if (not isinstance(result, dict) or result.get('local') is not True
                or result.get('state_compatible') is not True
                or result.get('peer') not in ('ready', 'pending')):
            raise ValueError('candidate_local_verification_failed')
        return result

    def _restore(self, state, reason, *, retry_receipt=None):
        attempt = state['attempt']
        if _inventory(self._version(attempt['previous'])) != state['staged'].get(attempt['previous']):
            raise ValueError('rollback baseline changed; reconciliation required')
        failure = state['failed'].get(attempt['previous'])
        if failure and failure != retry_receipt:
            return self._held(attempt['version'], 'rollback_target_failed_release_held',
                              rollback_version=attempt['previous'], failure_receipt=failure, attempt=attempt['id'])
        self.adapter.stop()
        self._select(attempt['previous'])
        self.adapter.start()
        health = self._verify(attempt['previous'])
        receipt = self._receipt('rolled_back', attempt['version'], reason=reason,
                                previous=attempt['previous'], attempt=attempt['id'], health=health)
        state['failed'][attempt['version']] = receipt['id']
        state['failed'].pop(attempt['previous'], None)
        state['active'] = attempt.get('previous_active')
        attempt['terminal_receipt'] = receipt['id']
        self._persist(state)
        self.adapter.resume(attempt['lease'])
        state['attempt'] = None
        self._persist(state)
        return receipt

    def apply(self, version, *, manual=False, retry_receipt=None):
        destination = self._version(version)
        with self._locked():
            state = self._state()
            if state['attempt']:
                return self._held(version, 'reconciliation_required', attempt=state['attempt']['id'])
            reason = self._policy(version, manual)
            if reason:
                return self._held(version, reason)
            if not manual and state.get('withdrawn', {}).get(version):
                return self._held(version, 'release_withdrawn')
            failure = state['failed'].get(version)
            if failure and failure != retry_receipt:
                return self._held(version, 'failed_release_held', failure_receipt=failure)
            if version not in state['staged'] or _inventory(destination) != state['staged'][version]:
                raise ValueError('verified unchanged stage required')
            previous = self._current()
            if previous.parent != self.prefix / 'releases':
                raise ValueError('current selection outside installation')
            if previous == destination:
                return self._receipt('unchanged', version)
            if previous.name not in state['staged'] or _inventory(previous) != state['staged'][previous.name]:
                raise ValueError('verified rollback baseline required')
            preflight = self.adapter.preflight(version)
            if not isinstance(preflight, dict) or any(preflight.get(name) is not True
                    for name in ('compatible', 'rollback_safe', 'settings_complete')):
                return self._held(version, 'candidate_preflight_failed', preflight=preflight)
            identifier = uuid4().hex
            attempt = dict(id=identifier, version=version, previous=previous.name, lease=identifier,
                           phase='quiescing', previous_active=state.get('active'))
            state['attempt'] = attempt
            self._persist(state)
            try:
                with admission(self.prefix, drain=True, clock=self.clock,
                               timeout=self.config.get('drain_timeout_seconds', 30)):
                    pass
            except UpdateHeld:
                state['attempt'] = None
                self._persist(state)
                return self._held(version, 'request_or_delivery_in_flight')
            lease = self.adapter.quiesce(identifier)
            if not isinstance(lease, dict) or lease.get('status') != 'quiescent' or lease.get('lease') != identifier:
                self.adapter.resume(identifier)
                state['attempt'] = None
                self._persist(state)
                return self._held(version, 'session_or_custody_busy')
            attempt['phase'] = 'prepared'
            self._persist(state)
            try:
                # Recheck windows after admission has been closed, before effects.
                reason = self._policy(version, manual)
                if reason:
                    self.adapter.resume(lease['lease'])
                    state['attempt'] = None
                    self._persist(state)
                    return self._held(version, reason)
                self.adapter.stop()
                attempt['phase'] = 'switching'
                self._persist(state)
                self._select(version)
                self.adapter.start()
                health = self._verify(version)
            except Exception as error:
                return self._restore(state, type(error).__name__ + ': ' + str(error))
            receipt = self._receipt('applied' if health['peer'] == 'ready' else 'remote_verification_pending',
                                    version, previous=previous.name, health=health, attempt=attempt['id'])
            state['failed'].pop(version, None)
            state['active'] = {'version': version, 'previous': previous.name, 'receipt': receipt['id'],
                               'previous_active': attempt.get('previous_active')}
            attempt['terminal_receipt'] = receipt['id']
            self._persist(state)
            self.adapter.resume(lease['lease'])
            state['attempt'] = None
            self._persist(state)
            return receipt

    def verify(self):
        with self._locked():
            state = self._state()
            if state['attempt']:
                return {'status': 'reconciliation_required', 'attempt': state['attempt']['id']}
            version = self._current().name
            try:
                if _inventory(self._version(version)) != state['staged'].get(version):
                    raise ValueError('selected package changed')
                health = self._verify(version)
                if hasattr(self.adapter, 'peer_verify'):
                    health['peer'] = self.adapter.peer_verify(version)
                return self._receipt('verified' if health['peer'] == 'ready' else 'remote_verification_pending',
                                     version, health=health)
            except Exception as error:
                active = state.get('active')
                if not active or active['version'] != version:
                    raise ValueError('local verification failed without a qualified rollback predecessor') from error
                identifier = uuid4().hex
                state['attempt'] = dict(id=identifier, version=version, previous=active['previous'],
                                        lease=identifier, phase='health_quiescing',
                                        previous_active=active.get('previous_active'))
                self._persist(state)
                try:
                    with admission(self.prefix, drain=True, clock=self.clock,
                               timeout=self.config.get('drain_timeout_seconds', 30)):
                        pass
                except UpdateHeld:
                    state['attempt'] = None
                    self._persist(state)
                    return self._held(version, 'request_or_delivery_in_flight')
                lease = self.adapter.quiesce(identifier)
                if lease.get('status') != 'quiescent' or lease.get('lease') != identifier:
                    self.adapter.resume(identifier)
                    state['attempt'] = None
                    self._persist(state)
                    return self._held(version, 'session_or_custody_busy')
                state['attempt']['phase'] = 'health_recovery'
                self._persist(state)
                return self._restore(state, 'running_local_verification_failed')

    def reconcile(self, *, retry_receipt=None):
        with self._locked():
            state = self._state()
            attempt = state['attempt']
            if not attempt:
                return {'status': 'clean'}
            if attempt.get('phase') == 'health_quiescing' and not attempt.get('terminal_receipt'):
                try:
                    with admission(self.prefix, drain=True, clock=self.clock,
                                   timeout=self.config.get('drain_timeout_seconds', 30)):
                        pass
                except UpdateHeld:
                    return self._held(attempt['version'], 'request_or_delivery_in_flight', attempt=attempt['id'])
                lease = self.adapter.quiesce(attempt['lease'])
                if lease.get('status') != 'quiescent' or lease.get('lease') != attempt['lease']:
                    self.adapter.resume(attempt['lease'])
                    return self._held(attempt['version'], 'session_or_custody_busy', attempt=attempt['id'])
                attempt['phase'] = 'health_recovery'
                self._persist(state)
            if attempt.get('phase') == 'quiescing' and not attempt.get('terminal_receipt'):
                # No service effect is permitted before the prepared journal.
                # Existing work may still own admission: never stop it merely
                # because the updater died while waiting for that work to drain.
                baseline = self._version(attempt['previous'])
                if (self._current() != baseline
                        or _inventory(baseline) != state['staged'].get(attempt['previous'])):
                    return self._held(attempt['version'], 'pre_activation_baseline_changed', attempt=attempt['id'])
                try:
                    health = self._verify(attempt['previous'])
                except Exception:
                    return self._held(attempt['version'], 'pre_activation_baseline_unverified', attempt=attempt['id'])
                receipt = self._receipt('reconciled', attempt['version'],
                                        reason='interrupted_before_activation', previous=attempt['previous'],
                                        attempt=attempt['id'], health=health)
                attempt['terminal_receipt'] = receipt['id']
                self._persist(state)
            if attempt.get('terminal_receipt'):
                receipt = json.loads((self.state_root / 'receipts' / (attempt['terminal_receipt'] + '.json')).read_text())
                self.adapter.resume(attempt['lease'])
                state['attempt'] = None
                self._persist(state)
                return receipt
            return self._restore(state, 'interrupted_activation', retry_receipt=retry_receipt)


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog='codex-wake lifecycle')
    parser.add_argument('--config', required=True, type=Path)
    commands = parser.add_subparsers(dest='command', required=True)
    check = commands.add_parser('check')
    check.add_argument('--version')
    stage = commands.add_parser('stage')
    stage.add_argument('--version', required=True)
    stage.add_argument('--directory', required=True, type=Path)
    apply = commands.add_parser('apply')
    apply.add_argument('--version', required=True)
    apply.add_argument('--manual', action='store_true')
    apply.add_argument('--retry-receipt')
    rollback = commands.add_parser('rollback')
    rollback.add_argument('--version', required=True)
    tick = commands.add_parser('tick')
    tick.add_argument('--startup', action='store_true')
    commands.add_parser('status')
    commands.add_parser('verify')
    reconcile = commands.add_parser('reconcile')
    reconcile.add_argument('--retry-receipt')
    args = parser.parse_args(argv)
    try:
        config = json.loads(args.config.read_text())
        lifecycle = Lifecycle(config)
        if args.command == 'check': result = lifecycle.check(args.version)
        elif args.command == 'stage': result = lifecycle.stage(args.version, args.directory)
        elif args.command == 'apply': result = lifecycle.apply(args.version, manual=args.manual, retry_receipt=args.retry_receipt)
        elif args.command == 'rollback': result = lifecycle.apply(args.version, manual=True)
        elif args.command == 'tick': result = lifecycle.tick(startup=args.startup)
        elif args.command == 'reconcile': result = lifecycle.reconcile(retry_receipt=args.retry_receipt)
        elif args.command == 'verify': result = lifecycle.verify()
        else: result = lifecycle.status()
        print(json.dumps(result, sort_keys=True))
        return 0 if result.get('status') not in ('held', 'check_rejected', 'check_pending', 'reconciliation_required') else 3
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(json.dumps({'status': 'error', 'reason': str(error)}))
        return 2
