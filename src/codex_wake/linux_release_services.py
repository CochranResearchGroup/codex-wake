"""Native service adapter for standalone Linux hub/spoke installations."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import time
from urllib.request import Request, urlopen


class LinuxServices:
    def __init__(self, config):
        self.prefix = Path(config['prefix']).resolve()
        self.roles = config['roles']
        if not self.roles or any(role not in ('hub', 'spoke') for role in self.roles) or len(set(self.roles)) != len(self.roles):
            raise ValueError('unique installed hub/spoke roles required')
        self.configuration = Path(config.get('configuration_directory', Path.home() / '.config/codex-wake'))

    def _systemctl(self, action, role, *arguments):
        return subprocess.check_output(['systemctl', '--user', action, 'codex-wake-' + role + '.service',
                                        *arguments], text=True, stderr=subprocess.DEVNULL, timeout=40).strip()

    def _package(self, version):
        return self.prefix / 'releases' / version

    @staticmethod
    def _contract(package):
        value = json.loads((package / 'share/wake-lifecycle.json').read_text())
        if set(value) != {'state_schema', 'peer_protocol', 'rollback_readable'}:
            raise ValueError('unsupported lifecycle compatibility metadata')
        return value

    def preflight(self, version):
        candidate = self._package(version)
        previous = (self.prefix / 'current').resolve(strict=True)
        try:
            before, after = self._contract(previous), self._contract(candidate)
            compatible = before['peer_protocol'] == after['peer_protocol'] == 1
            safe = (before['state_schema'] == after['state_schema'] == 1
                    and 1 in before['rollback_readable'] and 1 in after['rollback_readable'])
            # Candidate configuration parsing performs no migrations or service effects.
            for role in self.roles:
                script = ('from codex_wake.external_connector import load_config;load_config(__import__("sys").argv[1])'
                          if role == 'hub' else
                          'import json,sys;from codex_wake.wake_network_spoke import PeerHTTPS;'
                          'v=json.load(open(sys.argv[1]));PeerHTTPS(v["origin"],v["peer_id"],v["credential_file"],ca_file=v.get("ca_file"));'
                          'assert isinstance(v["bindings"],dict)')
                subprocess.run([str(candidate / 'python/bin/python3'), '-I', '-B', '-c', script,
                                str(self.configuration / (role + '.json'))], check=True,
                               capture_output=True, timeout=30)
            return {'compatible': compatible, 'rollback_safe': safe, 'settings_complete': True}
        except (ValueError, OSError, subprocess.SubprocessError):
            return {'compatible': False, 'rollback_safe': False, 'settings_complete': False,
                    'reason': 'candidate_or_baseline_contract_unqualified'}

    def quiesce(self, lease):
        # The lifecycle owner has already closed admission and drained all requests
        # and spoke ticks. Additional cgroup processes could own a harness turn.
        for role in self.roles:
            active = self._systemctl('show', role, '--property=ActiveState', '--value')
            main = self._systemctl('show', role, '--property=MainPID', '--value')
            group = self._systemctl('show', role, '--property=ControlGroup', '--value')
            if active in ('inactive', 'failed') and main == '0' and not group:
                continue
            if active != 'active' or not main.isdigit() or main == '0':
                return {'status': 'busy', 'reason': 'service_state_unobserved'}
            directory = Path('/sys/fs/cgroup') / group.lstrip('/')
            files = list(directory.rglob('cgroup.procs'))
            processes = {pid for path in files for pid in path.read_text().split()}
            if not files or processes != {main}:
                return {'status': 'busy', 'reason': 'owned_work_active_or_unobserved'}
        return {'status': 'quiescent', 'lease': lease}

    def stop(self):
        for role in self.roles:
            self._systemctl('stop', role)

    def start(self):
        for role in self.roles:
            self._systemctl('start', role)

    def resume(self, lease):
        # The lifecycle journal owns the durable admission gate. The caller clears
        # it only after this idempotent release hook returns.
        pass

    def _local(self, version):
        package = self._package(version)
        for role in self.roles:
            if self._systemctl('is-active', role) != 'active':
                raise ValueError('role is not running')
            pid = self._systemctl('show', role, '--property=MainPID', '--value')
            process = Path('/proc') / pid
            if (process / 'exe').resolve() != (package / 'python/bin/python3').resolve():
                raise ValueError('running runtime differs from selected package')
            arguments = (process / 'cmdline').read_bytes().split(b'\0')
            if b'codex_wake.entrypoint' not in arguments or (b'connectors' if role == 'hub' else b'wake-network-spoke') not in arguments:
                raise ValueError('running role identity differs')
            config = json.loads((self.configuration / (role + '.json')).read_text())
            import psycopg
            dsn_file = config['wake_network']['dsn_file'] if role == 'hub' else config['owner_dsn_file']
            with psycopg.connect(Path(dsn_file).read_text().strip(), connect_timeout=5) as connection:
                if connection.execute('SELECT 1').fetchone() != (1,):
                    raise ValueError('role database unavailable')
            if role == 'hub':
                from urllib.parse import urlsplit
                request = Request('http://127.0.0.1:' + str(config['port']) + '/.well-known/oauth-protected-resource/mcp',
                                  headers={'Host': urlsplit(config['issuer']).netloc})
                with urlopen(request, timeout=5) as response:
                    if json.load(response)['resource'] != config['issuer'].rstrip('/') + '/mcp':
                        raise ValueError('hub resource mismatch')
            else:
                journal = Path(config['root']) / 'work.sqlite'
                if journal.exists():
                    with sqlite3.connect('file:' + str(journal) + '?mode=ro', uri=True) as connection:
                        if connection.execute('PRAGMA quick_check').fetchone() != ('ok',):
                            raise ValueError('spoke journal failed integrity check')
        return {'local': True, 'state_compatible': True, 'peer': 'pending', 'version': version}

    def verify(self, version):
        for attempt in range(20):
            try:
                return self._local(version)
            except (ValueError, OSError, subprocess.SubprocessError):
                if attempt == 19:
                    raise
                time.sleep(.25)

    def peer_verify(self, version):
        if 'spoke' not in self.roles:
            return 'pending'
        try:
            result = subprocess.run([str(self._package(version) / 'bin/codex-wake'),
                'wake-network-spoke', '--config', str(self.configuration / 'spoke.json'), 'tick'],
                check=True, capture_output=True, text=True, timeout=40)
            value = json.loads(result.stdout)
            return 'ready' if value.get('status') == 'ready' and value.get('failures') == {} else 'pending'
        except (ValueError, OSError, subprocess.SubprocessError):
            return 'pending'
