import hashlib
import importlib.util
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
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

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
            payload = json.dumps(dict(schema_version=1, version='v1.0.0', artifacts=files)).encode()
            manifest.write_bytes(payload)
            (root / 'wake-release.sig').write_bytes(key.sign(payload))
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
