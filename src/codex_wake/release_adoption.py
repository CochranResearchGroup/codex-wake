"""Explicit, receipt-bound adoption of existing Linux and WSL pilot services.

State and credentials stay at their original paths. Only role configuration
links, selected release and the named user service units change ownership.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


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
    if not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+(?:[A-Za-z0-9.+-]*)', layout['version']):
        raise ValueError('exact release version required')
    prefix, configuration, units = (_path(layout[key]) for key in
                                   ('prefix', 'configuration_directory', 'unit_directory'))
    release = prefix / 'releases' / layout['version']
    if not (release / 'bin/codex-wake').is_file():
        raise ValueError('stage a verified release before adoption')
    roles = layout['roles']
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
            if item == prefix or prefix in item.parents or item == configuration or configuration in item.parents:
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
        configs[role] = dict(path=str(config), sha256=_file(config))
        legacy = units / item['legacy_unit']
        template = release / ('share/systemd/user/codex-wake-' + role + '.service')
        services[role] = dict(legacy_unit=item['legacy_unit'], legacy_sha256=_file(legacy),
                              template_sha256=_file(template), unit='codex-wake-' + role + '.service')
    result = dict(status='preview', layout=layout, preserved=preserved, configuration=configs,
                  services=services, preservation_digest=_digest(inventories),
                  release_digest=_digest(_inventory(release)))
    result['preview_digest'] = _digest(result)
    return result


def adopt(filename, preview_digest):
    value = preview(filename)
    if value['preview_digest'] != preview_digest:
        return dict(status='held', reason='preview_changed')
    from .release_lifecycle import _inventory as package_inventory
    layout = value['layout']
    prefix = Path(layout['prefix'])
    state_path = prefix / 'lifecycle/state.json'
    if not state_path.is_file():
        return dict(status='held', reason='release_not_verified_staged')
    state = json.loads(state_path.read_text())
    if state.get('attempt'):
        return dict(status='held', reason='lifecycle_reconciliation_required')
    release = prefix / 'releases' / layout['version']
    if state.get('staged', {}).get(layout['version']) != package_inventory(release):
        return dict(status='held', reason='release_not_verified_staged')
    return dict(status='held', reason='native_adoption_not_ready')


def main(argv=None):
    parser = argparse.ArgumentParser(prog='codex-wake adoption')
    commands = parser.add_subparsers(dest='command', required=True)
    command = commands.add_parser('preview')
    command.add_argument('--layout', required=True, type=Path)
    command = commands.add_parser('adopt')
    command.add_argument('--layout', required=True, type=Path)
    command.add_argument('--preview-digest', required=True)
    args = parser.parse_args(argv)
    try:
        result = preview(args.layout) if args.command == 'preview' else adopt(args.layout, args.preview_digest)
        print(json.dumps(result, sort_keys=True))
        return 3 if result['status'] == 'held' else 0
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        # Never echo exception contents: malformed private configuration can
        # include credentials in an exception's text.
        print(json.dumps(dict(status='refused', reason='invalid_or_changed_pilot_layout')))
        return 2


if __name__ == '__main__':
    sys.exit(main())
