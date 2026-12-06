"""Explicit, receipt-bound adoption of existing Linux and WSL pilot services.

State and credentials stay at their original paths. Only role configuration
links, selected release and the named user service units change ownership.
"""
from contextlib import contextmanager
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _path(value):
    path = Path(value)
    if not path.is_absolute() or path != path.resolve():
        raise ValueError('canonical absolute paths required')
    return path


def _file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _inventory(path, *, contents=True):
    if not path.exists() or path.is_symlink():
        raise ValueError('preserved paths must exist and cannot be symlinks')
    entries = [path] + (sorted(path.rglob('*')) if path.is_dir() else [])
    result = {}
    for entry in entries:
        stat = entry.lstat()
        if stat.st_uid != os.getuid():
            raise ValueError('preserved state belongs to another service owner')
        key = str(entry.relative_to(path))
        row = dict(mode=stat.st_mode, uid=stat.st_uid, gid=stat.st_gid)
        if entry.is_symlink():
            row['link'] = os.readlink(entry)
        elif entry.is_file() and contents:
            row['sha256'] = _file(entry)
        result[key] = row
    return result


def preview(filename):
    path = _path(str(Path(filename).absolute()))
    layout = json.loads(path.read_text())
    fields = {'schema', 'pilot', 'service_uid', 'prefix', 'version', 'configuration_directory',
              'unit_directory', 'roles', 'preserved'}
    if set(layout) != fields or layout['schema'] != 1 or layout['pilot'] not in ('bastion', 'cooper-wsl'):
        raise ValueError('unsupported pilot layout')
    if layout['service_uid'] != os.getuid():
        raise ValueError('adoption must run as the existing service owner')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.+-]{0,63}', layout['version']):
        raise ValueError('exact release version required')
    prefix, configuration, units = (_path(layout[key]) for key in
                                   ('prefix', 'configuration_directory', 'unit_directory'))
    release = prefix / 'releases' / layout['version']
    if not (release / 'bin/codex-wake').is_file():
        raise ValueError('stage a verified release before adoption')
    roles = layout['roles']
    if len({item.get('legacy_unit') for item in roles.values()}) != len(roles):
        raise ValueError('distinct original services required')
    if not roles or set(roles) - {'hub', 'spoke'}:
        raise ValueError('hub/spoke roles required')
    preserved = layout['preserved']
    if set(preserved) != {'peer_ids', 'journals', 'grants', 'codex_homes', 'credential_references'}:
        raise ValueError('all preservation categories required')
    if any(not isinstance(v, list) or not v for v in preserved.values()):
        raise ValueError('nonempty explicit preservation lists required')
    inventories = {}
    for category in ('journals', 'grants', 'codex_homes', 'credential_references'):
        for value in preserved[category]:
            item = _path(value)
            if any(item == managed or managed in item.parents or item in managed.parents
                   for managed in (prefix, configuration, units)):
                raise ValueError('preserved state must remain outside managed release/configuration paths')
            inventories[value] = _inventory(item, contents=category != 'credential_references')
    configs, services = {}, {}
    for role, item in roles.items():
        if set(item) != {'config', 'legacy_unit'} or not re.fullmatch(r'[A-Za-z0-9_.@-]+\.service', item['legacy_unit']):
            raise ValueError('explicit original role config and service required')
        config = _path(item['config'])
        data = json.loads(config.read_text())
        if role == 'spoke' and data.get('peer_id') not in preserved['peer_ids']:
            raise ValueError('spoke peer identity differs from preservation declaration')
        for name in ('credential_file', 'owner_dsn_file', 'ca_file'):
            if data.get(name) and data[name] not in preserved['credential_references']:
                raise ValueError('undeclared private configuration reference')
        if isinstance(data.get('wake_network'), dict):
            if data['wake_network'].get('dsn_file') not in preserved['credential_references']:
                raise ValueError('undeclared hub database reference')
        for name, category in (('root', 'journals'), ('wake_root', 'journals'), ('home', 'codex_homes')):
            if data.get(name):
                referenced = _path(data[name])
                if not any(referenced == Path(p) or Path(p) in referenced.parents for p in preserved[category]):
                    raise ValueError('undeclared original state reference')
        configs[role] = dict(path=str(config), sha256=_file(config), metadata=_inventory(config))
        legacy = units / item['legacy_unit']
        template = release / ('share/systemd/user/codex-wake-' + role + '.service')
        fragments = [legacy] + sorted((units / (item['legacy_unit'] + '.d')).glob('*.conf'))
        service_fragments = {str(p): _file(p) for p in fragments}
        services[role] = dict(legacy_unit=item['legacy_unit'], fragments=service_fragments, legacy_sha256=_file(legacy),
                              template_sha256=_file(template), unit='codex-wake-' + role + '.service')
    result = dict(status='preview', layout=layout, preserved=preserved, configuration=configs,
                  services=services, preservation_digest=_digest(inventories),
                  release_digest=_digest(_inventory(release)))
    result['preview_digest'] = _digest(result)
    return result


def _systemctl(*arguments):
    return subprocess.run(['systemctl', '--user', *arguments], check=True,
                          capture_output=True, text=True, timeout=40).stdout.strip()


def _service(unit):
    raw = _systemctl('show', unit, '--property=FragmentPath,DropInPaths,User,ActiveState,MainPID,ControlGroup,UnitFileState')
    value = dict(line.split('=', 1) for line in raw.splitlines() if '=' in line)
    if value.get('User') not in ('', str(os.getuid()), __import__('pwd').getpwuid(os.getuid()).pw_name):
        raise ValueError('service identity differs')
    return value


@contextmanager
def _locked(prefix):
    import fcntl
    directory = prefix / 'lifecycle'
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / 'owner.lock').open('a+b') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _record(prefix):
    return prefix / 'lifecycle/adoption.json'


def _write(path, value):
    from .release_lifecycle import _save
    _save(path, value)


def _render(template, layout):
    # These are the two supported native package template placeholders.
    # Spaces and systemd specifiers in installation paths are refused instead
    # of silently changing unit tokenization.
    for key in ('prefix', 'configuration_directory'):
        if any(c.isspace() or c in '%\\"' for c in layout[key]):
            raise ValueError('unsupported service path characters')
    return template.replace('%h/.local/share/codex-wake', layout['prefix']).replace(
        '%h/.config/codex-wake', layout['configuration_directory'])


def _unit_text(value, role):
    layout = value['layout']
    service = value['services'][role]
    release = Path(layout['prefix']) / 'releases' / layout['version']
    template = _render((release / ('share/systemd/user/' + service['unit'])).read_text(), layout)
    starts = [line for line in template.splitlines() if line.startswith('ExecStart=')]
    if len(starts) != 1:
        raise ValueError('unsupported packaged role template')
    # Preserve original ordering, dependencies, environment and settings,
    # including effective drop-ins. Only the owned role executable changes.
    # Reset ExecStart at the end, as native systemd drop-ins do.
    original = '\n'.join(Path(p).read_text() for p in service['fragments'])
    lines = []
    for line in original.splitlines():
        if line.partition('=')[0] in ('Requires', 'Wants', 'After', 'Before', 'BindsTo', 'PartOf'):
            for owned in value['services'].values():
                line = re.sub(r'(?<![A-Za-z0-9_.@-])' + re.escape(owned['legacy_unit']) + r'(?![A-Za-z0-9_.@-])', owned['unit'], line)
        lines.append(line)
    original = '\n'.join(lines)
    return original + '\n[Service]\nExecStart=\n' + starts[0] + '\n'


def _verify(value):
    layout = value['layout']
    release = Path(layout['prefix']) / 'releases' / layout['version']
    if (Path(layout['prefix']) / 'current').resolve(strict=True) != release:
        raise ValueError('selected release changed')
    from .linux_release_services import LinuxServices
    health = LinuxServices(dict(prefix=layout['prefix'], roles=list(layout['roles']),
                                configuration_directory=layout['configuration_directory'])).verify(layout['version'])
    owners = {}
    for role, service in value['services'].items():
        unit = service['unit']
        original_service = _service(service['legacy_unit'])
        if original_service.get('ActiveState') not in ('inactive', 'failed') or original_service.get('UnitFileState') != 'disabled':
            raise ValueError('legacy role ownership is still active')
        observed = _service(unit)
        expected = Path(layout['unit_directory']) / unit
        if observed.get('FragmentPath') != str(expected) or observed.get('DropInPaths'):
            raise ValueError('registered service ownership changed')
        if expected.read_text() != _unit_text(value, role):
            raise ValueError('registered service definition changed')
        config = Path(layout['configuration_directory']) / (role + '.json')
        original = value['configuration'][role]
        if config.is_symlink() or not config.samefile(original['path']) or _file(config) != original['sha256']:
            raise ValueError('original configuration reference changed')
        pid = observed.get('MainPID', '0')
        if observed.get('ActiveState') != 'active' or not pid.isdigit() or pid == '0':
            raise ValueError('adopted service is not active')
        process = Path('/proc') / pid
        if process.stat().st_uid != layout['service_uid'] or (process / 'exe').resolve() != (release / 'python/bin/python3').resolve():
            raise ValueError('running executable ownership changed')
        arguments = (process / 'cmdline').read_bytes().split(b'\0')
        if b'codex_wake.entrypoint' not in arguments or (b'connectors' if role == 'hub' else b'wake-network-spoke') not in arguments:
            raise ValueError('running role identity changed')
        owners[role] = dict(unit=unit, uid=layout['service_uid'], pid=int(pid),
                            fragment=str(expected), executable=str((process / 'exe').resolve()))
    return dict(status='adopted', version=layout['version'], service_ownership=owners,
                peer=health['peer'], runtime_health='local_verified', local=health['local'])


def adopt(filename, preview_digest):
    value = preview(filename)
    if value['preview_digest'] != preview_digest:
        return dict(status='held', reason='preview_changed')
    layout = value['layout']
    prefix = Path(layout['prefix'])
    with _locked(prefix):
        return _adopt_locked(filename, value)


def _adopt_locked(filename, value):
    from .release_lifecycle import _inventory as package_inventory
    layout = value['layout']
    prefix = Path(layout['prefix'])
    record = _record(prefix)
    if record.exists():
        return dict(status='held', reason='adoption_reconciliation_required')
    state_path = prefix / 'lifecycle/state.json'
    if not state_path.is_file():
        return dict(status='held', reason='release_not_verified_staged')
    state = json.loads(state_path.read_text())
    if state.get('attempt'):
        return dict(status='held', reason='lifecycle_reconciliation_required')
    release = prefix / 'releases' / layout['version']
    if state.get('staged', {}).get(layout['version']) != package_inventory(release):
        return dict(status='held', reason='release_not_verified_staged')
    # Each destination must be absent: adoption never overwrites another owner.
    destinations = [prefix / 'current']
    originals = {}
    for role, service in value['services'].items():
        unit = service['unit']
        destinations += [Path(layout['unit_directory']) / unit,
                         Path(layout['configuration_directory']) / (role + '.json')]
        observed = _service(service['legacy_unit'])
        if observed.get('FragmentPath') != str(Path(layout['unit_directory']) / service['legacy_unit']):
            return dict(status='held', reason='legacy_service_owner_changed')
        if observed.get('ActiveState') not in ('inactive', 'failed') or observed.get('MainPID') != '0' or observed.get('ControlGroup'):
            return dict(status='held', reason='stop_and_drain_legacy_roles_before_adoption')
        if observed.get('UnitFileState') not in ('enabled', 'disabled'):
            return dict(status='held', reason='legacy_enablement_unqualified')
        if set(observed.get('DropInPaths', '').split()) != set(service['fragments']) - {str(Path(layout['unit_directory']) / service['legacy_unit'])}:
            return dict(status='held', reason='legacy_service_dropins_unqualified')
        originals[role] = observed
        _render((release / ('share/systemd/user/' + unit)).read_text(), layout)
        # Existing aliases/drop-ins for a successor would override its template.
        if (Path(layout['unit_directory']) / (unit + '.d')).exists():
            return dict(status='held', reason='successor_service_override_exists')
    if any(path.exists() or path.is_symlink() for path in destinations):
        return dict(status='held', reason='adoption_destination_exists')
    # Recheck every preservation and executable byte after native observation.
    if preview(filename)['preview_digest'] != value['preview_digest']:
        return dict(status='held', reason='preview_changed')
    value.update(status='prepared', original_services=originals, installed_paths=[],
                 layout_file=str(Path(filename).resolve()))
    _write(record, value)
    try:
        for role, service in value['services'].items():
            _systemctl('disable', service['legacy_unit'])
        configuration = Path(layout['configuration_directory'])
        configuration.mkdir(parents=True, exist_ok=True, mode=0o700)
        (prefix / 'current').symlink_to(release)
        value['installed_paths'].append(str(prefix / 'current'))
        _write(record, value)
        for role, service in value['services'].items():
            config = configuration / (role + '.json')
            os.link(value['configuration'][role]['path'], config)
            value['installed_paths'].append(str(config))
            _write(record, value)
            target = Path(layout['unit_directory']) / service['unit']
            with target.open('x') as stream:
                stream.write(_unit_text(value, role))
            value['installed_paths'].append(str(target))
            _write(record, value)
        _systemctl('daemon-reload')
        value['status'] = 'registered'
        _write(record, value)
        # Ownership transfer changes no existing journal/configuration content.
        if preview(filename)['preservation_digest'] != value['preservation_digest']:
            raise ValueError('preserved state changed before activation')
        value['preserved_before_start'] = True
        for service in value['services'].values():
            _systemctl('enable', '--now', service['unit'])
        result = _verify(value)
        value.update(status='adopted', verification=result)
        _write(record, value)
        return dict(result, receipt=str(record), preserved_before_start=True)
    except (ValueError, OSError, subprocess.SubprocessError):
        value['status'] = 'reconciliation_required'
        _write(record, value)
        return dict(status='held', reason='adoption_reconciliation_required', receipt=str(record))


def verify(prefix):
    prefix = _path(str(Path(prefix).absolute()))
    with _locked(prefix):
        value = json.loads(_record(prefix).read_text())
        if value.get('status') != 'adopted':
            return dict(status='held', reason='adoption_reconciliation_required')
        return dict(_verify(value), receipt=str(_record(prefix)))


def reconcile(prefix):
    """Explicitly restore pre-adoption registration after interrupted effects.

    Original services were stopped before adoption; reconciliation restores their
    enablement without starting work or changing their retained definitions.
    """
    prefix = _path(str(Path(prefix).absolute()))
    with _locked(prefix):
        record = _record(prefix)
        value = json.loads(record.read_text())
        if value['status'] == 'adopted':
            return dict(status='held', reason='adoption_already_completed')
        layout = value['layout']
        release = prefix / 'releases' / layout['version']
        for role, service in value['services'].items():
            target = Path(layout['unit_directory']) / service['unit']
            if target.exists():
                expected = _unit_text(value, role)
                if target.read_text() != expected:
                    return dict(status='held', reason='successor_definition_changed')
                _systemctl('disable', '--now', service['unit'])
                target.unlink()
            config = Path(layout['configuration_directory']) / (role + '.json')
            if config.exists() and not config.is_symlink() and config.samefile(value['configuration'][role]['path']):
                config.unlink()
            elif config.exists() or config.is_symlink():
                return dict(status='held', reason='configuration_ownership_changed')
        current = prefix / 'current'
        if current.is_symlink() and os.readlink(current) == str(release):
            current.unlink()
        elif current.exists() or current.is_symlink():
            return dict(status='held', reason='release_ownership_changed')
        _systemctl('daemon-reload')
        for role, service in value['services'].items():
            if value['original_services'][role]['UnitFileState'] == 'enabled':
                _systemctl('enable', service['legacy_unit'])
        value['status'] = 'reconciled'
        _write(record, value)
        # Keep the original attributable receipt, but allow a fresh preview.
        archive = record.with_name('adoption-' + uuid4().hex + '.json')
        os.replace(record, archive)
        return dict(status='reconciled', receipt=str(archive), original_services_started=False)


def main(argv=None):
    if os.name == 'nt':
        print(json.dumps(dict(status='refused', reason='linux_or_wsl_pilot_required')))
        return 2
    parser = argparse.ArgumentParser(prog='codex-wake adoption')
    commands = parser.add_subparsers(dest='command', required=True)
    command = commands.add_parser('preview')
    command.add_argument('--layout', required=True, type=Path)
    command = commands.add_parser('adopt')
    command.add_argument('--layout', required=True, type=Path)
    command.add_argument('--preview-digest', required=True)
    for operation in ('verify', 'reconcile'):
        command = commands.add_parser(operation)
        command.add_argument('--prefix', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'preview': result = preview(args.layout)
        elif args.command == 'adopt': result = adopt(args.layout, args.preview_digest)
        elif args.command == 'verify': result = verify(args.prefix)
        else: result = reconcile(args.prefix)
        print(json.dumps(result, sort_keys=True))
        return 3 if result['status'] == 'held' else 0
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        # Never echo exception contents: malformed private configuration can
        # include credentials in an exception's text.
        print(json.dumps(dict(status='refused', reason='invalid_or_changed_pilot_layout')))
        return 2


if __name__ == '__main__':
    sys.exit(main())
