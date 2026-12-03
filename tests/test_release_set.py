import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(importlib.util.find_spec('cryptography'), 'requires Wake release dependencies')
class ReleaseSetTests(unittest.TestCase):
    def test_signed_release_and_tampering_through_installed_entrypoint(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            key = Ed25519PrivateKey.generate()
            trust = root / 'trusted.pem'
            trust.write_bytes(key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
            files = []
            for part in ('wake', 'codex-modded'):
                name = f'{part}-linux.tar.gz'
                data = part.encode()
                (root / name).write_bytes(data)
                files.append(dict(target='linux-x86_64', component=part, name=name,
                                  size=len(data), sha256=hashlib.sha256(data).hexdigest(), revision='a' * 40))
            manifest = root / 'wake-release.json'
            prepare = [sys.executable, '-m', 'codex_wake.entrypoint', 'release-set', 'prepare',
                       '--directory', directory, '--version', 'v1.0.0']
            for item in files:
                prepare.extend(['--artifact', item['target'], item['component'], item['name'], item['revision']])
            result = subprocess.run(prepare, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = manifest.read_bytes()
            self.assertCountEqual(json.loads(payload)['artifacts'], files)
            self.assertEqual(subprocess.run(prepare, capture_output=True).returncode, 2)
            private = root / 'signing.pem'
            private.write_bytes(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
            sign_command = [sys.executable, '-m', 'codex_wake.entrypoint', 'release-set', 'sign',
                            '--directory', directory, '--trusted-key', str(trust), '--signing-key', str(private)]
            artifact = root / files[0]['name']
            artifact.write_bytes(b'fake')
            result = subprocess.run(sign_command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertFalse((root / 'wake-release.sig').exists())
            artifact.write_bytes(b'wake')
            result = subprocess.run(sign_command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['status'], 'signed')
            self.assertEqual(subprocess.run(sign_command, capture_output=True).returncode, 2)
            command = [sys.executable, '-m', 'codex_wake.entrypoint', 'release-set', 'verify',
                       '--directory', directory, '--trusted-key', str(trust), '--target', 'linux-x86_64']

            def invoke(code):
                result = subprocess.run(command, capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stderr)
                return json.loads(result.stdout)

            self.assertEqual(invoke(0)['status'], 'verified')
            manifest.write_bytes(payload + b' ')
            self.assertIn('signature', invoke(2)['reason'])
            manifest.write_bytes(payload)
            (root / files[0]['name']).write_bytes(b'fake')
            self.assertIn('digest', invoke(2)['reason'])

    def test_fetch_verifies_metadata_before_pulling_selected_artifacts(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        from codex_wake.release_set import fetch_release_set, verify_published_assets

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            key = Ed25519PrivateKey.generate()
            trust = root / 'trusted.pem'
            trust.write_bytes(key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
            downloads = {}
            assets = []
            for target in ('linux-x86_64', 'windows-x86_64'):
                for component in ('wake', 'codex-modded'):
                    name = f'{target}-{component}.zip'
                    data = name.encode()
                    downloads[name] = data
                    assets.append(dict(target=target, component=component, name=name, size=len(data),
                                       sha256=hashlib.sha256(data).hexdigest(), revision='b' * 40))
            payload = json.dumps(dict(schema_version=1, version='v1.0.0', artifacts=assets)).encode()
            downloads.update({'wake-release.json': payload, 'wake-release.sig': key.sign(payload)})
            requested = []

            def open_url(url, *, timeout):
                self.assertTrue(url.startswith('https://github.com/CochranResearchGroup/codex-wake/releases/download/v1.0.0/'))
                name = url.rsplit('/', 1)[-1]
                requested.append(name)
                return io.BytesIO(downloads[name])

            destination = root / 'release'
            downloads['wake-release.json'] = payload + b' '
            with self.assertRaisesRegex(ValueError, 'signature'):
                fetch_release_set('v1.0.0', destination, trust, target='linux-x86_64', open_url=open_url)
            self.assertEqual(requested, ['wake-release.json', 'wake-release.sig'])
            self.assertFalse(destination.exists())

            downloads['wake-release.json'] = payload
            downloads[assets[1]['name']] += b'!'
            with self.assertRaisesRegex(ValueError, 'declared size'):
                fetch_release_set('v1.0.0', destination, trust, target='linux-x86_64', open_url=open_url)
            self.assertFalse(destination.exists())

            requested.clear()
            downloads[assets[1]['name']] = assets[1]['name'].encode()
            result = fetch_release_set('v1.0.0', destination, trust, target='linux-x86_64', open_url=open_url)
            self.assertEqual(result['version'], 'v1.0.0')
            self.assertEqual(requested, ['wake-release.json', 'wake-release.sig', *(item['name'] for item in assets[:2])])
            self.assertEqual(sorted(p.name for p in destination.iterdir()), sorted(requested))

            published_metadata = root / 'manifest'
            published_metadata.mkdir()
            (published_metadata / 'wake-release.json').write_bytes(payload)
            (published_metadata / 'wake-release.sig').write_bytes(downloads['wake-release.sig'])
            requested.clear()
            result = verify_published_assets('v1.0.0', published_metadata, trust, open_url=open_url)
            self.assertEqual(result['artifacts'], assets)
            self.assertEqual(requested, [item['name'] for item in assets])
            last = assets[-1]['name']
            downloads[last] = b'!' * assets[-1]['size']
            with self.assertRaisesRegex(ValueError, 'does not match its manifest'):
                verify_published_assets('v1.0.0', published_metadata, trust, open_url=open_url)

    def test_key_transition_requires_the_current_pin_and_exact_successor(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat
        from codex_wake.release_set import fetch_key_transition, sign_key_transition, verify_key_transition

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def public_file(name, key):
                path = root / name
                path.write_bytes(key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
                return path

            current = Ed25519PrivateKey.generate()
            trusted = public_file('current.pem', current)
            successor = public_file('successor.pem', Ed25519PrivateKey.generate())
            unrelated = public_file('unrelated.pem', Ed25519PrivateKey.generate())
            private = root / 'signing.pem'
            private.write_bytes(current.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
            signature = root / 'transition.sig'
            output = root / 'verified.pem'

            signed = sign_key_transition(trusted, successor, signature, private)
            with self.assertRaisesRegex(ValueError, 'transition signature'):
                verify_key_transition(unrelated, successor, signature, output)
            with self.assertRaisesRegex(ValueError, 'transition signature'):
                verify_key_transition(trusted, unrelated, signature, output)
            self.assertFalse(output.exists())
            self.assertEqual(verify_key_transition(trusted, successor, signature, output), signed)
            self.assertEqual(output.read_bytes(), successor.read_bytes())
            with self.assertRaises(FileExistsError):
                verify_key_transition(trusted, successor, signature, output)

            current_raw = current.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
            fingerprint = hashlib.sha256(current_raw).hexdigest()
            expected_base = ('https://github.com/CochranResearchGroup/codex-wake/releases/download/'
                             f'key-transition-{fingerprint}/')
            downloads = {'wake-successor.pem': successor.read_bytes(),
                         'wake-key-transition.sig': signature.read_bytes()}

            def open_url(url, *, timeout):
                self.assertTrue(url.startswith(expected_base))
                return io.BytesIO(downloads[url.rsplit('/', 1)[-1]])

            downloaded = root / 'downloaded.pem'
            self.assertEqual(fetch_key_transition(trusted, downloaded, open_url=open_url), signed)
            self.assertEqual(downloaded.read_bytes(), successor.read_bytes())
            downloads['wake-successor.pem'] = unrelated.read_bytes()
            refused = root / 'refused.pem'
            with self.assertRaisesRegex(ValueError, 'transition signature'):
                fetch_key_transition(trusted, refused, open_url=open_url)
            self.assertFalse(refused.exists())

    def test_withdrawal_is_bound_to_exact_version_and_pinned_key(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat
        from codex_wake.release_set import fetch_withdrawal, sign_withdrawal, verify_withdrawal

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            key = Ed25519PrivateKey.generate()
            private = root / 'signing.pem'
            private.write_bytes(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
            trust = root / 'trusted.pem'
            trust.write_bytes(key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
            signature = root / 'withdrawal.sig'

            sign_withdrawal('v1.0.0', trust, private, signature)
            self.assertEqual(verify_withdrawal('v1.0.0', trust, signature), {'version': 'v1.0.0'})
            with self.assertRaisesRegex(ValueError, 'withdrawal signature'):
                verify_withdrawal('v1.0.1', trust, signature)
            cached = root / 'cached.sig'

            def open_url(url, *, timeout):
                self.assertEqual(url, 'https://github.com/CochranResearchGroup/codex-wake/releases/download/'
                                      'withdrawal-v1.0.0/wake-withdrawal.sig')
                return io.BytesIO(signature.read_bytes())

            self.assertEqual(fetch_withdrawal('v1.0.0', trust, cached, open_url=open_url), {'version': 'v1.0.0'})
            self.assertEqual(verify_withdrawal('v1.0.0', trust, cached), {'version': 'v1.0.0'})
            unrelated = Ed25519PrivateKey.generate()
            trust.write_bytes(unrelated.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
            with self.assertRaisesRegex(ValueError, 'withdrawal signature'):
                verify_withdrawal('v1.0.0', trust, signature)
            with self.assertRaisesRegex(ValueError, 'withdrawal signature'):
                fetch_withdrawal('v1.0.0', trust, root / 'rejected.sig', open_url=open_url)
            self.assertFalse((root / 'rejected.sig').exists())
