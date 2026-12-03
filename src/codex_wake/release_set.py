"""Verify an immutable Wake release set against operator-pinned trust."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import stat


MANIFEST = 'wake-release.json'
SIGNATURE = 'wake-release.sig'
_METADATA_LIMIT = 64 * 1024
_ASSET_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')
_VERSION = re.compile(r'[A-Za-z0-9][A-Za-z0-9.+-]{0,63}')
_TARGET = re.compile(r'(linux|windows)-(x86_64|aarch64)')
_COMPONENTS = {'wake', 'codex-modded'}


def _metadata(path, limit):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError('release metadata must be a regular file')
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError('release metadata exceeds its size limit')
    return data


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate manifest field')
    return result


def read_manifest(root: Path, trusted_key: Path):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.hazmat.primitives.serialization import load_pem_public_key

    payload = _metadata(root / MANIFEST, _METADATA_LIMIT)
    signature = _metadata(root / SIGNATURE, 64)
    key = load_pem_public_key(_metadata(trusted_key, 4096))
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Wake release trust requires an Ed25519 public key')
    try:
        key.verify(signature, payload)
    except InvalidSignature:
        raise ValueError('invalid Wake release signature') from None
    manifest = json.loads(payload, object_pairs_hook=_object)
    if (not isinstance(manifest, dict)
            or set(manifest) != {'schema_version', 'version', 'artifacts'}
            or type(manifest['schema_version']) is not int or manifest['schema_version'] != 1
            or not isinstance(manifest['version'], str) or not _VERSION.fullmatch(manifest['version'])
            or not isinstance(manifest['artifacts'], list) or not 2 <= len(manifest['artifacts']) <= 8):
        raise ValueError('invalid Wake release manifest')
    targets = {}
    filenames = set()
    for item in manifest['artifacts']:
        if (not isinstance(item, dict)
                or set(item) != {'target', 'component', 'name', 'size', 'sha256', 'revision'}
                or not all(isinstance(item[field], str) for field in item if field != 'size')
                or not _TARGET.fullmatch(item['target'])
                or item['component'] not in _COMPONENTS
                or not _ASSET_NAME.fullmatch(item['name'])
                or item['name'].lower() in filenames | {MANIFEST, SIGNATURE}
                or type(item['size']) is not int or item['size'] < 1
                or not re.fullmatch(r'[0-9a-f]{64}', item['sha256'])
                or not re.fullmatch(r'[0-9a-f]{40}', item['revision'])):
            raise ValueError('invalid release artifact entry')
        components = targets.setdefault(item['target'], set())
        if item['component'] in components:
            raise ValueError('duplicate release target component')
        components.add(item['component'])
        filenames.add(item['name'].lower())
    if any(components != _COMPONENTS for components in targets.values()):
        raise ValueError('release target lacks its matching package')
    return manifest


def verify_release_set(root: Path, trusted_key: Path, *, target: str | None = None):
    manifest = read_manifest(root, trusted_key)
    selected = [item for item in manifest['artifacts'] if target is None or item['target'] == target]
    if not selected:
        raise ValueError('release does not contain the requested target')
    for item in selected:
        path = root / item['name']
        details = path.lstat()
        if not stat.S_ISREG(details.st_mode) or details.st_size != item['size']:
            raise ValueError(f"release artifact size or type mismatch: {item['name']}")
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if digest != item['sha256']:
            raise ValueError(f"release artifact digest mismatch: {item['name']}")
    return {'version': manifest['version'], 'artifacts': selected}


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(prog='codex-wake release-set')
    commands = parser.add_subparsers(dest='command', required=True)
    verify = commands.add_parser('verify', help='verify a signed local release set')
    verify.add_argument('--directory', required=True, type=Path)
    verify.add_argument('--trusted-key', required=True, type=Path)
    verify.add_argument('--target')
    args = parser.parse_args(argv)
    try:
        result = verify_release_set(args.directory, args.trusted_key, target=args.target)
    except (OSError, ValueError) as error:
        print(json.dumps({'status': 'refused', 'reason': str(error)}))
        return 2
    except ImportError:
        print(json.dumps({'status': 'refused', 'reason': 'Wake release verification dependencies unavailable'}))
        return 2
    print(json.dumps({'status': 'verified', **result}))
    return 0
