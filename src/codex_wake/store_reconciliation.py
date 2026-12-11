"""Explicit, registry-pinned recovery of an existing store after a remount."""
import hashlib
import json
import os
from pathlib import Path
import tomllib

from .managed_inventory import InventoryError


def _preview(owner, selector):
    from codex_profiles.config import load_settings
    from .controller_accounts import _safe_name
    from .profile_stores import _generation, _home_identity
    _safe_name(selector)
    raw = owner.path.read_bytes()
    data = tomllib.loads(raw.decode())
    name = selector if selector in data.get('stores', {}) else load_settings(owner.path).resolve_profile_name(selector)
    record = data.get('stores', {}).get(name)
    if not record:
        raise InventoryError('unknown_target', 'reconciliation requires an existing registered store')
    home = Path(record['home'])
    if not home.is_absolute() or home.is_symlink() or home != home.resolve() or not home.is_dir():
        raise InventoryError('stale_target', 'registered home must remain a canonical existing directory')
    info = home.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise InventoryError('unauthorized_target', 'store home must be user-owned without group or world writes')
    if record['home_generation'].split(':')[-1] != str(info.st_ino):
        raise InventoryError('stale_target', 'registered home inode changed; replacement requires separate adoption')
    identity = _home_identity(home)
    if record.get('home_identity') and record['home_identity'] != identity:
        raise InventoryError('stale_target', 'registered filesystem identity changed; replacement requires separate adoption')
    current = dict(home_generation=_generation(home), home_identity=identity, uid=info.st_uid, mode=info.st_mode)
    pin = dict(registry_sha256=hashlib.sha256(raw).hexdigest(), selector=name, previous=record, current=current)
    snapshot = hashlib.sha256(json.dumps(pin, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return dict(owner='codex-wake', status='preview', snapshot=snapshot, **pin)


def execute(owner, operation, arguments, *, guard=None, authorized_snapshot=None):
    from .controller_accounts import _registry_lock
    from .profile_stores import _record, _resolve
    allowed = {'stores.reconcile.preview': {'selector'},
               'stores.reconcile.apply': {'selector', 'expected_snapshot'}}
    if not isinstance(arguments, dict) or operation not in allowed or set(arguments) - allowed[operation]:
        raise InventoryError('invalid_argument', 'unsupported store reconciliation arguments')
    selector = arguments.get('selector')
    if operation == 'stores.reconcile.preview':
        preview = _preview(owner, selector)
        if authorized_snapshot is not None and preview['snapshot'] != authorized_snapshot:
            raise InventoryError('stale_target', 'registry or home changed after authorization')
        return preview
    expected = arguments.get('expected_snapshot')
    if not isinstance(expected, str) or len(expected) != 64:
        raise InventoryError('invalid_argument', 'apply requires the exact reconciliation preview snapshot')
    with _registry_lock(owner.path):
        if guard is not None:
            guard()
        preview = _preview(owner, selector)
        if authorized_snapshot is not None and preview['snapshot'] != authorized_snapshot:
            raise InventoryError('stale_target', 'registry or home changed after authorization')
        if preview['snapshot'] != expected:
            raise InventoryError('stale_target', 'registry or home changed after preview; preview again')
        record = dict(preview['previous'], home_generation=preview['current']['home_generation'],
                      home_identity=preview['current']['home_identity'])
        _record(owner.path, preview['selector'], record)
        return dict(owner='codex-wake', status='reconciled', store=_resolve(owner, preview['selector']),
                    stock_modified=False, clients_restarted=False)
