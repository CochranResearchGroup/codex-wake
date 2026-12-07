"""Verify an immutable Wake release set against operator-pinned trust."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener


MANIFEST = 'wake-release.json'
SIGNATURE = 'wake-release.sig'
_METADATA_LIMIT = 64 * 1024
_ASSET_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')
_WINDOWS_DEVICE = re.compile(r'(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])', re.IGNORECASE)
_VERSION = re.compile(r'[A-Za-z0-9][A-Za-z0-9.+-]{0,63}')
_TARGET = re.compile(r'(linux|windows)-(x86_64|aarch64)')
_COMPONENTS = {'wake', 'codex-modded'}
_RELEASE_BASE = 'https://github.com/CochranResearchGroup/codex-wake/releases/download/'
_RELEASE_HOSTS = {'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'}


class ReleaseRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if url.scheme != 'https' or url.netloc not in _RELEASE_HOSTS:
            raise ValueError('untrusted Wake release redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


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


def _public_key(payload):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.hazmat.primitives.serialization import load_pem_public_key

    key = load_pem_public_key(payload)
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Wake release trust requires an Ed25519 public key')
    return key


def _verify_signature(key, signature, payload, description):
    from cryptography.exceptions import InvalidSignature

    try:
        key.verify(signature, payload)
    except InvalidSignature:
        raise ValueError(f'invalid Wake {description} signature') from None


def read_manifest(root: Path, trusted_key: Path):
    payload = _metadata(root / MANIFEST, _METADATA_LIMIT)
    signature = _metadata(root / SIGNATURE, 64)
    key = _public_key(_metadata(trusted_key, 4096))
    _verify_signature(key, signature, payload, 'release')
    return _parse_manifest(payload)


def _parse_manifest(payload):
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
                or item['name'].endswith('.')
                or _WINDOWS_DEVICE.fullmatch(item['name'].split('.')[0])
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
    return _verify_artifacts(root, read_manifest(root, trusted_key), target)


def _verify_artifacts(root, manifest, target):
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


def _write_new_metadata(root, name, payload):
    with tempfile.TemporaryDirectory(prefix='.wake-metadata-', dir=root) as temporary:
        staged = Path(temporary) / name
        staged.write_bytes(payload)
        destination = root / name
        if os.name == 'nt':
            # Windows rename refuses existing destinations and works on shares
            # that do not support hard links, including WSL's UNC view.
            staged.rename(destination)
        else:
            os.link(staged, destination)


def prepare_release_set(root: Path, version: str, inventory):
    artifacts = [
        dict(target=target, component=component, name=name, revision=revision,
             size=1, sha256='0' * 64)
        for target, component, name, revision in sorted(inventory)
    ]
    manifest = dict(schema_version=1, version=version, artifacts=artifacts)
    # Validate inventory paths and package pairing before opening any files.
    _parse_manifest(json.dumps(manifest))
    for item in artifacts:
        path = root / item['name']
        details = path.lstat()
        if not stat.S_ISREG(details.st_mode) or details.st_size < 1:
            raise ValueError(f"release artifact must be a nonempty regular file: {item['name']}")
        with path.open('rb') as stream:
            item['sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
        item['size'] = details.st_size
    payload = (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode()
    _write_new_metadata(root, MANIFEST, payload)
    return {'version': version, 'artifacts': artifacts}


def _signer(signing_key, pinned):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    signer = load_pem_private_key(_metadata(signing_key, 4096), password=None)
    if not isinstance(signer, Ed25519PrivateKey):
        raise ValueError('Wake release signing requires an Ed25519 private key')
    if signer.public_key() != pinned:
        raise ValueError('signing key does not match the pinned release key')
    return signer


def sign_release_set(root: Path, signing_key: Path, trusted_key: Path):
    """Sign existing manifest bytes after checking all packages and signer identity."""
    payload = _metadata(root / MANIFEST, _METADATA_LIMIT)
    result = _verify_artifacts(root, _parse_manifest(payload), None)
    pinned = _public_key(_metadata(trusted_key, 4096))
    _write_new_metadata(root, SIGNATURE, _signer(signing_key, pinned).sign(payload))
    return result


def _key_transition(trusted_key, successor_key):
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    pinned = _public_key(_metadata(trusted_key, 4096))
    successor = _public_key(_metadata(successor_key, 4096))
    if successor == pinned:
        raise ValueError('successor key must differ from the pinned release key')
    successor_raw = successor.public_bytes(Encoding.Raw, PublicFormat.Raw)
    payload = b'Codex Wake release signing key transition v1\x00' + successor_raw
    return pinned, successor, payload, hashlib.sha256(successor_raw).hexdigest()


def sign_key_transition(trusted_key, successor_key, signature_file, signing_key):
    pinned, _, payload, fingerprint = _key_transition(trusted_key, successor_key)
    signature = _signer(signing_key, pinned).sign(payload)
    _write_new_metadata(signature_file.parent, signature_file.name, signature)
    return {'successor_sha256': fingerprint}


def verify_key_transition(trusted_key, successor_key, signature_file, output_key):
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    pinned, successor, payload, fingerprint = _key_transition(trusted_key, successor_key)
    _verify_signature(pinned, _metadata(signature_file, 64), payload, 'key transition')
    successor_pem = successor.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    _write_new_metadata(output_key.parent, output_key.name, successor_pem)
    return {'successor_sha256': fingerprint}


def fetch_key_transition(trusted_key: Path, output_key: Path, *, open_url=None):
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    current_pem = _metadata(trusted_key, 4096)
    current = _public_key(current_pem)
    current_raw = current.public_bytes(Encoding.Raw, PublicFormat.Raw)
    current_fingerprint = hashlib.sha256(current_raw).hexdigest()
    base = _RELEASE_BASE + 'key-transition-' + current_fingerprint + '/'
    open_url = open_url or build_opener(ReleaseRedirect()).open
    with tempfile.TemporaryDirectory(prefix='.wake-transition-', dir=output_key.parent) as temporary:
        root = Path(temporary)
        (root / 'current.pem').write_bytes(current_pem)
        for name, limit in (('wake-successor.pem', 4096), ('wake-key-transition.sig', 64)):
            with open_url(base + name, timeout=30) as source:
                data = source.read(limit + 1)
            if len(data) > limit:
                raise ValueError(f'release transition metadata exceeds its size limit: {name}')
            (root / name).write_bytes(data)
        return verify_key_transition(root / 'current.pem', root / 'wake-successor.pem',
                                     root / 'wake-key-transition.sig', output_key)


def _withdrawal_payload(version):
    if not _VERSION.fullmatch(version):
        raise ValueError('an exact version is required for release withdrawal')
    return b'Codex Wake release withdrawal v1\x00' + version.encode('ascii')


def sign_withdrawal(version: str, trusted_key: Path, signing_key: Path, signature_file: Path):
    payload = _withdrawal_payload(version)
    pinned = _public_key(_metadata(trusted_key, 4096))
    signature = _signer(signing_key, pinned).sign(payload)
    _write_new_metadata(signature_file.parent, signature_file.name, signature)
    return {'version': version}


def verify_withdrawal(version: str, trusted_key: Path, signature_file: Path):
    payload = _withdrawal_payload(version)
    pinned = _public_key(_metadata(trusted_key, 4096))
    _verify_signature(pinned, _metadata(signature_file, 64), payload, 'withdrawal')
    return {'version': version}


def fetch_withdrawal(version: str, trusted_key: Path, signature_file: Path, *, open_url=None):
    payload = _withdrawal_payload(version)
    pinned = _public_key(_metadata(trusted_key, 4096))
    open_url = open_url or build_opener(ReleaseRedirect()).open
    tag = quote('withdrawal-' + version, safe='')
    with open_url(_RELEASE_BASE + tag + '/wake-withdrawal.sig', timeout=30) as source:
        signature = source.read(65)
    if len(signature) != 64:
        raise ValueError('invalid Wake withdrawal signature size')
    _verify_signature(pinned, signature, payload, 'withdrawal')
    _write_new_metadata(signature_file.parent, signature_file.name, signature)
    return {'version': version}


def verify_published_assets(version: str, root: Path, trusted_key: Path, *, open_url=None):
    """Read every published package back before uploading release metadata."""
    manifest = read_manifest(root, trusted_key)
    if manifest['version'] != version:
        raise ValueError('signed release version does not match the requested tag')
    open_url = open_url or build_opener(ReleaseRedirect()).open
    base = _RELEASE_BASE + quote(version, safe='') + '/'
    for item in manifest['artifacts']:
        name = item['name']
        digest = hashlib.sha256()
        remaining = item['size']
        with open_url(base + quote(name, safe=''), timeout=30) as source:
            while chunk := source.read(min(1024 * 1024, remaining + 1)):
                remaining -= len(chunk)
                if remaining < 0:
                    raise ValueError(f'published release asset exceeds its declared size: {name}')
                digest.update(chunk)
        if remaining or digest.hexdigest() != item['sha256']:
            raise ValueError(f'published release asset does not match its manifest: {name}')
    return {'version': version, 'artifacts': manifest['artifacts']}


def fetch_release_set(version: str, destination: Path, trusted_key: Path, *, target: str, open_url=None):
    if not _VERSION.fullmatch(version) or not _TARGET.fullmatch(target):
        raise ValueError('an exact release version and supported target are required')
    open_url = open_url or build_opener(ReleaseRedirect()).open
    base = _RELEASE_BASE + quote(version, safe='') + '/'
    destination = Path(os.path.abspath(destination))
    lock = destination.with_name('.' + destination.name + '.release-lock')
    with lock.open('x'):
        pass
    try:
        if os.path.lexists(destination):
            raise ValueError('release destination already exists')
        with tempfile.TemporaryDirectory(prefix='.wake-release-', dir=destination.parent) as temporary:
            staging = Path(temporary) / 'verified'
            staging.mkdir(mode=0o700)

            def download(name, limit):
                remaining = limit
                with open_url(base + quote(name, safe=''), timeout=30) as source:
                    with (staging / name).open('xb') as output:
                        while chunk := source.read(min(1024 * 1024, remaining + 1)):
                            if len(chunk) > remaining:
                                raise ValueError(f'release download exceeds its declared size: {name}')
                            output.write(chunk)
                            remaining -= len(chunk)

            download(MANIFEST, _METADATA_LIMIT)
            download(SIGNATURE, 64)
            manifest = read_manifest(staging, trusted_key)
            if manifest['version'] != version:
                raise ValueError('signed release version does not match the requested tag')
            for item in manifest['artifacts']:
                if item['target'] == target:
                    download(item['name'], item['size'])
            result = verify_release_set(staging, trusted_key, target=target)
            if os.path.lexists(destination):
                raise ValueError('release destination already exists')
            staging.rename(destination)
            return result
    finally:
        lock.unlink()


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(prog='codex-wake release-set')
    commands = parser.add_subparsers(dest='command', required=True)
    verify = commands.add_parser('verify', help='verify a signed local release set')
    verify.add_argument('--directory', required=True, type=Path)
    verify.add_argument('--trusted-key', required=True, type=Path)
    verify.add_argument('--target')
    fetch = commands.add_parser('fetch', help='download a pinned GitHub release set')
    fetch.add_argument('--version', required=True)
    fetch.add_argument('--directory', required=True, type=Path)
    fetch.add_argument('--trusted-key', required=True, type=Path)
    fetch.add_argument('--target', required=True)
    sign = commands.add_parser('sign', help='sign a verified local release set')
    sign.add_argument('--directory', required=True, type=Path)
    sign.add_argument('--trusted-key', required=True, type=Path)
    sign.add_argument('--signing-key', required=True, type=Path)
    prepare = commands.add_parser('prepare', help='build a manifest from staged packages')
    prepare.add_argument('--directory', required=True, type=Path)
    prepare.add_argument('--version', required=True)
    prepare.add_argument('--artifact', required=True, action='append', nargs=4,
                         metavar=('TARGET', 'COMPONENT', 'FILENAME', 'REVISION'))
    sign_transition = commands.add_parser('sign-transition', help='authorize a successor release key')
    verify_transition = commands.add_parser('verify-transition', help='verify and export a successor release key')
    for transition in (sign_transition, verify_transition):
        transition.add_argument('--trusted-key', required=True, type=Path)
        transition.add_argument('--successor-key', required=True, type=Path)
        transition.add_argument('--signature', required=True, type=Path)
    sign_transition.add_argument('--signing-key', required=True, type=Path)
    verify_transition.add_argument('--output-key', required=True, type=Path)
    fetch_transition = commands.add_parser('fetch-transition', help='fetch and verify a successor release key')
    fetch_transition.add_argument('--trusted-key', required=True, type=Path)
    fetch_transition.add_argument('--output-key', required=True, type=Path)
    sign_hold = commands.add_parser('sign-withdrawal', help='authorize withdrawal of an exact release')
    verify_hold = commands.add_parser('verify-withdrawal', help='verify withdrawal of an exact release')
    fetch_hold = commands.add_parser('fetch-withdrawal', help='fetch and verify a signed GitHub withdrawal')
    for withdrawal in (sign_hold, verify_hold, fetch_hold):
        withdrawal.add_argument('--version', required=True)
        withdrawal.add_argument('--trusted-key', required=True, type=Path)
        withdrawal.add_argument('--signature', required=True, type=Path)
    sign_hold.add_argument('--signing-key', required=True, type=Path)
    readback = commands.add_parser('verify-published-assets', help='verify every package at the exact GitHub tag')
    readback.add_argument('--version', required=True)
    readback.add_argument('--directory', required=True, type=Path)
    readback.add_argument('--trusted-key', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'fetch':
            result = fetch_release_set(args.version, args.directory, args.trusted_key, target=args.target)
        elif args.command == 'sign':
            result = sign_release_set(args.directory, args.signing_key, args.trusted_key)
        elif args.command == 'prepare':
            result = prepare_release_set(args.directory, args.version, args.artifact)
        elif args.command == 'sign-transition':
            result = sign_key_transition(args.trusted_key, args.successor_key, args.signature, args.signing_key)
        elif args.command == 'verify-transition':
            result = verify_key_transition(args.trusted_key, args.successor_key, args.signature, args.output_key)
        elif args.command == 'fetch-transition':
            result = fetch_key_transition(args.trusted_key, args.output_key)
        elif args.command == 'sign-withdrawal':
            result = sign_withdrawal(args.version, args.trusted_key, args.signing_key, args.signature)
        elif args.command == 'verify-withdrawal':
            result = verify_withdrawal(args.version, args.trusted_key, args.signature)
        elif args.command == 'fetch-withdrawal':
            result = fetch_withdrawal(args.version, args.trusted_key, args.signature)
        elif args.command == 'verify-published-assets':
            result = verify_published_assets(args.version, args.directory, args.trusted_key)
        else:
            result = verify_release_set(args.directory, args.trusted_key, target=args.target)
    except (OSError, TypeError, ValueError) as error:
        print(json.dumps({'status': 'refused', 'reason': str(error)}))
        return 2
    except ImportError:
        print(json.dumps({'status': 'refused', 'reason': 'Wake release verification dependencies unavailable'}))
        return 2
    status = {
        'prepare': 'prepared',
        'sign': 'signed',
        'sign-transition': 'signed',
        'sign-withdrawal': 'signed',
        'verify-withdrawal': 'withdrawn',
        'fetch-withdrawal': 'withdrawn',
    }.get(args.command, 'verified')
    print(json.dumps({'status': status, **result}))
    return 0
