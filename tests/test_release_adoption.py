"""Public adoption CLI protects pilot identity and byte-preserving handover."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ReleaseAdoptionTests(unittest.TestCase):
    def fixture(self, root, pilot='bastion'):
        for name in ('state', 'codex-home', 'grants', 'private', 'units', 'config'):
            (root / name).mkdir()
        for name, content in {'state/work.sqlite': 'synthetic-journal',
                              'codex-home/history.jsonl': 'synthetic-history',
                              'grants/oauth.sqlite': 'synthetic-grant',
                              'private/peer': 'synthetic-secret'}.items():
            (root / name).write_text(content)
        release = root / 'prefix/releases/v1.0.0'
        (release / 'bin').mkdir(parents=True)
        (release / 'bin/codex-wake').write_text('#!/bin/sh\nexit 0\n')
        (release / 'bin/codex-wake').chmod(0o700)
        (release / 'python/bin').mkdir(parents=True)
        (release / 'python/bin/python3').write_text('synthetic-runtime')
        (release / 'share/systemd/user').mkdir(parents=True)
        roles = ['hub', 'spoke'] if pilot == 'bastion' else ['spoke']
        for role in roles:
            (root / ('config/' + role + '.json')).write_text(json.dumps(dict(
                peer_id=pilot, root=str(root / 'state'), home=str(root / 'codex-home'),
                credential_file=str(root / 'private/peer'))))
            (root / ('units/pilot-' + role + '.service')).write_text('[Service]\nExecStart=/old/wake\n')
            (release / ('share/systemd/user/codex-wake-' + role + '.service')).write_text(
                '[Service]\nExecStart=%h/.local/share/codex-wake/current/bin/codex-wake\n')
        layout = dict(schema=1, pilot=pilot, service_uid=os.getuid(),
                      prefix=str(root / 'prefix'), version='v1.0.0',
                      configuration_directory=str(root / 'adopted-config'),
                      unit_directory=str(root / 'units'),
                      roles={role: dict(config=str(root / ('config/' + role + '.json')),
                                        legacy_unit='pilot-' + role + '.service') for role in roles},
                      preserved=dict(peer_ids=[pilot], journals=[str(root / 'state')],
                                     grants=[str(root / 'grants')], codex_homes=[str(root / 'codex-home')],
                                     credential_references=[str(root / 'private/peer')]))
        path = root / 'layout.json'
        path.write_text(json.dumps(layout))
        return path

    def cli(self, *args):
        return subprocess.run([sys.executable, '-m', 'codex_wake.release_adoption', *map(str, args)],
                              capture_output=True, text=True)

    def test_preview_both_pilot_layouts_is_read_only_and_does_not_disclose_credentials(self):
        for pilot in ('bastion', 'cooper-wsl'):
            with self.subTest(pilot=pilot), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                layout = self.fixture(root, pilot)
                before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file()}
                result = self.cli('preview', '--layout', layout)
                self.assertEqual(result.returncode, 0, result.stderr)
                value = json.loads(result.stdout)
                self.assertEqual(value['status'], 'preview')
                self.assertEqual(value['preserved']['peer_ids'], [pilot])
                self.assertNotIn('synthetic-secret', result.stdout)
                self.assertEqual(len(value['preview_digest']), 64)
                after = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file()}
                self.assertEqual(before, after)

    def test_adoption_requires_unchanged_explicit_preview_before_any_effect(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            layout = self.fixture(root)
            value = json.loads(self.cli('preview', '--layout', layout).stdout)
            (root / 'state/work.sqlite').write_text('later-journal-record')
            result = self.cli('adopt', '--layout', layout,
                              '--preview-digest', value['preview_digest'])
            self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)['reason'], 'preview_changed')
            self.assertFalse((root / 'prefix/current').exists())
            self.assertFalse((root / 'adopted-config').exists())

    def test_unverified_release_is_refused_before_service_handover(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            layout = self.fixture(root)
            value = json.loads(self.cli('preview', '--layout', layout).stdout)
            result = self.cli('adopt', '--layout', layout,
                              '--preview-digest', value['preview_digest'])
            self.assertEqual(json.loads(result.stdout)['reason'], 'release_not_verified_staged')
            self.assertFalse((root / 'adopted-config').exists())

    def test_preview_refuses_undeclared_private_reference(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            layout = self.fixture(root)
            value = json.loads(layout.read_text())
            value['preserved']['credential_references'] = [str(root / 'config/hub.json')]
            layout.write_text(json.dumps(value))
            result = self.cli('preview', '--layout', layout)
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertEqual(json.loads(result.stdout)['status'], 'refused')

if __name__ == '__main__':
    unittest.main()
