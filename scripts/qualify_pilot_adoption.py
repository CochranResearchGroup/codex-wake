"""Run only as disposable UID1107 inside the dedicated systemd test container.

Uses the signed test release already staged by the operator's qualification.
Never discovers, reads or copies a live pilot's state or credentials.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import socket
import sys

ROOT = Path.home() / 'pilot810'
PREFIX = Path.home() / '.local/share/codex-wake'
UNITS = Path.home() / '.config/systemd/user'
PYTHON = '/opt/wake810/runtime/python/bin/python3'


def run(*arguments, success=True):
    result = subprocess.run(arguments, capture_output=True, text=True, timeout=90)
    if success and result.returncode:
        raise RuntimeError('command failed: ' + ' '.join(arguments) + '\n' + result.stdout + result.stderr)
    return result


def cli(*arguments):
    return json.loads(run(PYTHON, '-m', 'codex_wake.release_adoption', *map(str, arguments)).stdout)


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text(json.dumps(value))
    path.chmod(0o600)


def main():
    if os.getuid() != 1107 or not Path('/run/systemd/system').exists():
        raise SystemExit('only disposable UID1107 systemd qualification is supported')
    ROOT.mkdir(mode=0o700, exist_ok=True)
    UNITS.mkdir(parents=True, exist_ok=True)
    from codex_wake.release_lifecycle import Lifecycle
    Lifecycle(dict(prefix=str(PREFIX), target='linux-x86_64', trusted_key='/opt/wake810/public.pem')).stage(
        'v809.resume1', Path('/opt/wake810/input'))
    # Use a dedicated synthetic database. No working-host DSN or peer credential.
    credentials = ROOT / 'private'
    credentials.mkdir(mode=0o700, exist_ok=True)
    (credentials / 'peer').write_text('fixture810' * 5)
    (credentials / 'owner.dsn').write_text('dbname=wake810 host=/var/run/postgresql user=wake810')
    for path in credentials.iterdir(): path.chmod(0o600)
    results = []
    for pilot in ('bastion', 'cooper-wsl'):
        base = ROOT / pilot
        for directory in ('journal', 'grants', 'codex', 'hub-state'):
            (base / directory).mkdir(parents=True, mode=0o700, exist_ok=True)
        (base / 'codex/history.jsonl').write_text('synthetic-history-only\n')
        (base / 'grants/retained.json').write_text('{"synthetic_grant":"retained"}')
        save(base / 'directory.json', dict(revision=1, recipients=[]))
        save(base / 'spoke.json', dict(root=str(base / 'journal'), peer_id=pilot,
            origin='https://127.0.0.1:18419', credential_file=str(credentials / 'peer'),
            owner_dsn_file=str(credentials / 'owner.dsn'), bindings={}, directory=str(base / 'directory.json')))
        save(base / 'hub.json', dict(issuer='https://wake810.example', owner='synthetic', host=socket.gethostname(),
            environment=os.name, targets=[dict(host=socket.gethostname(), environment=os.name)],
            scopes=['observe'], redirect_uris=['https://client.example/callback'], grant_seconds=3600,
            authelia_url='http://127.0.0.1:18418/api/authz/forward-auth',
            wake_root=str(base / 'hub-state'), port=18419,
            wake_network=dict(dsn_file=str(credentials / 'owner.dsn'), stale_seconds=30)))
        roles = ('hub', 'spoke') if pilot == 'bastion' else ('spoke',)
        configuration = base / 'adopted-config'
        for role in ('hub', 'spoke'):
            existing = configuration / (role + '.json')
            original = base / (role + '.json')
            if existing.exists() and not existing.is_symlink() and existing.samefile(original):
                existing.unlink()
        for role in roles:
            # The original shape includes service dependencies and an explicit
            # role config. Auxiliary pilot services remain outside ownership.
            legacy = 'pilot810-' + role + '.service'
            command = 'connectors serve' if role == 'hub' else 'wake-network-spoke'
            suffix = '' if role == 'hub' else ' run'
            (UNITS / legacy).write_text('[Unit]\nDescription=Synthetic original ' + pilot + '\n'
                '[Service]\nType=simple\nExecStart=/opt/wake810/runtime/bin/codex-wake ' + command +
                ' --config ' + str(base / (role + '.json')) + suffix + '\n[Install]\nWantedBy=default.target\n')
        dropin = UNITS / 'pilot810-spoke.service.d'
        dropin.mkdir(exist_ok=True)
        (dropin / '90-pilot.conf').write_text('[Service]\nEnvironment=PILOT810_PRESERVED=yes\n')
        run('systemctl', '--user', 'daemon-reload')
        for role in roles:
            run('systemctl', '--user', 'enable', 'pilot810-' + role + '.service')
        layout = dict(schema=1, pilot=pilot, service_uid=os.getuid(), prefix=str(PREFIX),
            version='v809.resume1', configuration_directory=str(configuration), unit_directory=str(UNITS),
            roles={role: dict(config=str(base / (role + '.json')), legacy_unit='pilot810-' + role + '.service') for role in roles},
            preserved=dict(peer_ids=[pilot], journals=[str(base / 'journal'), str(base / 'hub-state')],
                grants=[str(base / 'grants')], codex_homes=[str(base / 'codex')],
                credential_references=[str(credentials / 'peer'), str(credentials / 'owner.dsn')]))
        descriptor = base / 'layout.json'
        save(descriptor, layout)
        before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in
                  [base / 'codex/history.jsonl', base / 'grants/retained.json', credentials / 'peer', credentials / 'owner.dsn']}
        recovered = False
        if pilot == 'bastion':
            valid = json.loads((base / 'hub.json').read_text())
            invalid = dict(valid, port=1)
            save(base / 'hub.json', invalid)
            fault_preview = cli('preview', '--layout', descriptor)
            refused = run(PYTHON, '-m', 'codex_wake.release_adoption', 'adopt', '--layout', str(descriptor),
                '--preview-digest', fault_preview['preview_digest'], success=False)
            assert json.loads(refused.stdout)['reason'] == 'adoption_reconciliation_required', refused.stdout
            restored = cli('reconcile', '--prefix', PREFIX)
            assert restored['status'] == 'reconciled', restored
            assert run('systemctl', '--user', 'is-enabled', 'pilot810-hub.service').stdout.strip() == 'enabled'
            assert run('systemctl', '--user', 'is-active', 'pilot810-hub.service', success=False).stdout.strip() in ('inactive', 'failed')
            save(base / 'hub.json', valid)
            recovered = True
        viewed = cli('preview', '--layout', descriptor)
        adopted = cli('adopt', '--layout', descriptor, '--preview-digest', viewed['preview_digest'])
        assert adopted['status'] == 'adopted', adopted
        checked = cli('verify', '--prefix', PREFIX)
        assert checked['status'] == 'adopted', checked
        assert 'Environment=PILOT810_PRESERVED=yes' in (UNITS / 'codex-wake-spoke.service').read_text()
        assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest() == digest for p, digest in before.items())
        for role in roles:
            assert not run('systemctl', '--user', 'is-enabled', 'pilot810-' + role + '.service', success=False).returncode == 0
            run('systemctl', '--user', 'disable', '--now', 'codex-wake-' + role + '.service')
            (UNITS / ('codex-wake-' + role + '.service')).unlink()
            (UNITS / ('pilot810-' + role + '.service')).unlink()
        results.append(dict(pilot=pilot, preview_digest=viewed['preview_digest'], adoption=adopted,
                            verification=checked, retained_synthetic_bytes=True, failed_start_reconciled=recovered))
        (UNITS / 'pilot810-spoke.service.d/90-pilot.conf').unlink()
        (UNITS / 'pilot810-spoke.service.d').rmdir()
        for role in roles:
            (configuration / (role + '.json')).unlink()
        configuration.rmdir()
        (PREFIX / 'current').unlink()
        receipt = PREFIX / 'lifecycle/adoption.json'
        receipt.rename(base / 'adoption-receipt.json')
        run('systemctl', '--user', 'daemon-reload')
    save(ROOT / 'qualification.json', dict(status='passed', uid=os.getuid(), layouts=results,
        source='actual pilot metadata mapped to synthetic disposable state',
        runtime_health='local health and service ownership; no delivery, reboot or peer health claim'))
    print(json.dumps(dict(status='passed', receipt=str(ROOT / 'qualification.json'))))


if __name__ == '__main__':
    main()
