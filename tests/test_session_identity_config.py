"""Public configuration operations preserve native source and running clients."""
import hashlib
import json
from pathlib import Path
import tempfile
import tomllib
import unittest


def fixture(root, content='', *, version='0.174.0'):
    homes=root/'homes';home=homes/'codex-work';home.mkdir(parents=True)
    if content is not None:(home/'config.toml').write_text(content)
    native=root/'codex';native.write_text('#!/bin/sh\necho "codex-cli 0.174.0"\n');native.chmod(0o700)
    manifest=root/'builds.json';manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=dict(
        executable=str(native),sha256=hashlib.sha256(native.read_bytes()).hexdigest(),upstream_version=version,
        revision='test-stock',source='https://github.com/openai/codex/releases/download/rust-v0.174.0/test')))))
    (root/'controller-accounts.toml').write_text('[profiles]\nstate_root='+json.dumps(str(homes))+'\nknown_profiles=["work"]\nshared_links=[]\n[builds]\nmanifest='+json.dumps(str(manifest))+'\n')
    return home


class IdentityConfigTests(unittest.TestCase):
    def test_preview_apply_and_rollback_preserve_order(self):
        from codex_wake.session_identity_config import IdentityConfiguration
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);original='# user preferences\nmodel="example"\n[tui]\nterminal_title=["thread-name", "project-name"]\nstatus_line=["model-name"]\n'
            home=fixture(root,original);owner=IdentityConfiguration(root)
            preview=owner.execute('preview',dict(account='work'))
            self.assertEqual(preview['title_items'],['thread-name','project-name'])
            self.assertEqual(preview['proposed_title_items'],['thread-name','project-name','session-id'])
            self.assertEqual((home/'config.toml').read_text(),original)
            applied=owner.execute('apply',dict(account='work',expected_snapshot=preview['snapshot']))
            saved=tomllib.loads((home/'config.toml').read_text())
            self.assertEqual(saved['tui']['terminal_title'],['thread-name','project-name','session-id'])
            self.assertEqual(saved['tui']['status_line'],['model-name'])
            self.assertEqual(saved['model'],'example')
            self.assertEqual(applied['activation'],'next_normal_launch')
            self.assertTrue(applied['pending_activation'])
            self.assertFalse(applied['running_clients_restarted'])
            repeated=owner.execute('apply',dict(account='work',expected_snapshot=preview['snapshot']))
            self.assertEqual(repeated['receipt_id'],applied['receipt_id'])
            owner.execute('rollback',dict(account='work',receipt_id=applied['receipt_id']))
            self.assertEqual((home/'config.toml').read_text(),original)

    def test_defaults_missing_file_and_concurrent_edit_are_guarded(self):
        from codex_wake.session_identity_config import IdentityConfiguration
        from codex_wake.managed_inventory import InventoryError
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);home=fixture(root,None);owner=IdentityConfiguration(root)
            preview=owner.execute('preview',dict(account='work'))
            self.assertEqual(preview['title_items'],['activity','thread-name','project-name'])
            self.assertFalse((home/'config.toml').exists())
            applied=owner.execute('apply',dict(account='work',expected_snapshot=preview['snapshot']))
            self.assertEqual(tomllib.loads((home/'config.toml').read_text())['tui']['terminal_title'],['activity','thread-name','project-name','session-id'])
            (home/'config.toml').write_text((home/'config.toml').read_text()+'\n# concurrent operator edit\n')
            with self.assertRaises(InventoryError):owner.execute('rollback',dict(account='work',receipt_id=applied['receipt_id']))
            second=owner.execute('preview',dict(account='work'))
            self.assertFalse(second['change_required'])
            (home/'config.toml').write_text('model="changed after preview"\n')
            with self.assertRaises(InventoryError):owner.execute('apply',dict(account='work',expected_snapshot=second['snapshot']))
            self.assertEqual((home/'config.toml').read_text(),'model="changed after preview"\n')

    def test_unregistered_account_and_unqualified_version_do_not_change_config(self):
        from codex_wake.session_identity_config import IdentityConfiguration
        from codex_wake.managed_inventory import InventoryError
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);home=fixture(root,'# preserved\n',version='0.173.0');owner=IdentityConfiguration(root)
            result=owner.execute('preview',dict(account='work'))
            self.assertEqual(result['reason'],'unsupported_native_version')
            self.assertFalse(result['supported'])
            with self.assertRaises(InventoryError):owner.execute('preview',dict(account='other'))
            self.assertEqual((home/'config.toml').read_text(),'# preserved\n')

    def test_existing_identity_is_not_duplicated_and_rollback_restores_absence(self):
        from codex_wake.session_identity_config import IdentityConfiguration
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);home=fixture(root,None);owner=IdentityConfiguration(root)
            first=owner.execute('preview',dict(account='work'))
            applied=owner.execute('apply',dict(account='work',expected_snapshot=first['snapshot']))
            again=owner.execute('preview',dict(account='work'))
            self.assertFalse(again['change_required'])
            self.assertEqual(again['proposed_title_items'].count('session-id'),1)
            owner.execute('rollback',dict(account='work',receipt_id=applied['receipt_id']))
            self.assertFalse((home/'config.toml').exists())
            owner.execute('rollback',dict(account='work',receipt_id=applied['receipt_id']))
            self.assertFalse((home/'config.toml').exists())

    def test_shared_registered_config_authorizes_all_homes_and_revocation_prevents_write(self):
        from codex_wake.session_identity_config import IdentityConfiguration
        from codex_wake.managed_inventory import InventoryError
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);home=fixture(root,None)
            shared=home.parent/'shared';shared.mkdir();original='# shared settings\n';(shared/'config.toml').write_text(original)
            peer=home.parent/'codex-other';peer.mkdir()
            for item in (home,peer):(item/'config.toml').symlink_to(shared/'config.toml')
            registry=root/'controller-accounts.toml';registry.write_text(registry.read_text().replace('known_profiles=["work"]','known_profiles=["work","other"]'))
            owner=IdentityConfiguration(root)
            self.assertEqual({t['home'] for t in owner.authorization_targets('work')},{str(home),str(peer)})
            preview=owner.execute('preview',dict(account='work'))
            self.assertEqual(preview['affected_accounts'],['codex-other','codex-work'])
            calls=[]
            def authorize(targets):
                calls.append(targets)
                self.assertEqual({t['home'] for t in targets},{str(home),str(peer)})
                if len(calls)>1:raise InventoryError('authorization_revoked','test revocation before effect')
            with self.assertRaises(InventoryError) as denied:
                IdentityConfiguration(root,authorize=authorize).execute('apply',dict(account='work',expected_snapshot=preview['snapshot']))
            self.assertEqual(denied.exception.code,'authorization_revoked')
            self.assertEqual((shared/'config.toml').read_text(),original)
            # An attributable interrupted-before-write receipt can reconcile safely.
            applied=owner.execute('apply',dict(account='work',expected_snapshot=preview['snapshot']))
            self.assertIn('session-id',(shared/'config.toml').read_text())
            owner.execute('rollback',dict(account='work',receipt_id=applied['receipt_id']))
            self.assertEqual((shared/'config.toml').read_text(),original)
            self.assertTrue((home/'config.toml').is_symlink())
            self.assertTrue((peer/'config.toml').is_symlink())


    def test_registered_version_probe_timeout_is_a_held_build_not_a_settings_write(self):
        from codex_wake.session_identity_config import IdentityConfiguration
        from codex_wake.managed_inventory import InventoryError
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);home=fixture(root,'# unchanged\n')
            native=root/'codex';native.write_text('#!/bin/sh\nexec sleep 10\n');native.chmod(0o700)
            manifest=root/'builds.json';data=json.loads(manifest.read_text())
            data['builds']['stock']['sha256']=hashlib.sha256(native.read_bytes()).hexdigest();manifest.write_text(json.dumps(data))
            with self.assertRaises(InventoryError) as held:IdentityConfiguration(root).execute('preview',dict(account='work'))
            self.assertEqual(held.exception.code,'selected_build_unavailable')
            self.assertIn('TimeoutExpired',str(held.exception))
            self.assertEqual((home/'config.toml').read_text(),'# unchanged\n')
