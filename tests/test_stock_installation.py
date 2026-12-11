import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from codex_wake.controller_accounts import ControllerAccounts
from codex_wake.controller_builds import ControllerBuilds


class StockInstallationTests(unittest.TestCase):
    def package(self, root, version):
        package=root/'releases'/(version+'-x86_64-unknown-linux-musl')
        (package/'bin').mkdir(parents=True)
        native=package/'bin/codex';native.write_text('#!/bin/sh\necho "codex-cli '+version+'"\n');native.chmod(0o700)
        (package/'codex-resources').mkdir();(package/'codex-path').mkdir()
        server=package/'bin/codex-exec-server';server.write_bytes(b'fixture');server.chmod(0o700)
        (package/'codex-package.json').write_text(json.dumps(dict(layoutVersion=1,version=version,target='x86_64-unknown-linux-musl',variant='codex',entrypoint='bin/codex',execServer='bin/codex-exec-server',resourcesDir='codex-resources',pathDir='codex-path')))
        return native

    def test_global_stock_follows_installer_selection_without_version_enrollment(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);installation=root/'standalone';new=self.package(installation,'0.177.1')
            current=installation/'current';current.symlink_to(new.parent.parent)
            accounts=ControllerAccounts(root/'controller-accounts.toml',host='fixture',environment='test')
            accounts.execute('accounts.init',{})
            stock=root/'stock';stock.mkdir(mode=0o700);accounts.execute('stores.register',dict(selector='stock',home=str(stock)))
            manifest=root/'builds.json';manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=dict(executable=str(installation/'releases/0.167.0-x86_64-unknown-linux-musl/bin/codex'),sha256='0'*64,upstream_version='0.167.0',revision='old',source='https://github.com/openai/codex/releases/download/rust-v0.167.0/test')))))
            owner=ControllerBuilds(manifest,accounts)
            selected=owner.execute('builds.list',dict(account='stock'))['builds'][0]
            self.assertNotEqual(selected.get('status'),'held',selected)
            self.assertEqual(selected['upstream_version'],'0.177.1')
            self.assertEqual(selected['target']['executable'],str(new))
            later=self.package(installation,'0.178.0');current.unlink();current.symlink_to(later.parent.parent)
            selected=owner.execute('builds.list',dict(account='stock'))['builds'][0]
            self.assertEqual(selected['upstream_version'],'0.178.0')
            self.assertEqual(selected['target']['build_sha256'],hashlib.sha256(later.read_bytes()).hexdigest())

    def test_explicit_account_and_global_pins_do_not_follow_current(self):
        from codex_profiles.build_channels import load_build
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);installation=root/'standalone';old=self.package(installation,'0.175.0');new=self.package(installation,'0.177.1')
            (installation/'current').symlink_to(new.parent.parent)
            row=dict(executable=str(old),sha256=hashlib.sha256(old.read_bytes()).hexdigest(),upstream_version='0.175.0',revision='pinned',source='https://github.com/openai/codex/releases/download/rust-v0.175.0/test')
            manifest=root/'builds.json';home=root/'account';home.mkdir()
            manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=row),tenants={str(home):dict(builds=dict(stock=row))})))
            self.assertEqual(load_build(manifest,'stock',home).executable,old)
            row['selection']='pinned';manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=row))))
            self.assertEqual(load_build(manifest,'stock').executable,old)

    def test_changed_package_and_escaped_selection_are_held(self):
        from codex_profiles.build_channels import load_build,BuildError
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);installation=root/'standalone';native=self.package(installation,'0.177.1');current=installation/'current';current.symlink_to(native.parent.parent)
            manifest=root/'builds.json';manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=dict(executable=str(installation/'releases/missing/bin/codex'),sha256='0'*64,upstream_version='0.167.0',revision='old',source='https://github.com/openai/codex/releases/download/rust-v0.167.0/test')))))
            first=load_build(manifest,'stock');native.write_bytes(native.read_bytes()+b'# new bytes\n')
            second=load_build(manifest,'stock');self.assertNotEqual(first.sha256,second.sha256)
            package=native.parent.parent/'codex-package.json';data=json.loads(package.read_text());data['entrypoint']='../../outside';package.write_text(json.dumps(data))
            with self.assertRaises(BuildError):load_build(manifest,'stock')
            outside=root/'outside';outside.mkdir();current.unlink();current.symlink_to(outside)
            with self.assertRaises(BuildError):load_build(manifest,'stock')

    def test_installer_update_invalidates_identity_configuration_preview(self):
        from test_session_identity_config import fixture
        from codex_wake.session_identity_config import IdentityConfiguration
        from codex_wake.managed_inventory import InventoryError
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);root.chmod(0o700)
            source=root/'native-fixture';source.mkdir();fixture(source,version='0.177.1',native_version='0.177.1')
            installation=root/'standalone';first=self.package(installation,'0.177.1');first.write_bytes((source/'codex').read_bytes());current=installation/'current';current.symlink_to(first.parent.parent)
            accounts=ControllerAccounts(root/'controller-accounts.toml',host='fixture',environment='test');accounts.execute('accounts.init',{})
            stock=root/'stock';stock.mkdir(mode=0o700);(stock/'config.toml').write_text('# kept\n');accounts.execute('stores.register',dict(selector='stock',home=str(stock)))
            manifest=root/'builds.json';manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=dict(executable=str(installation/'releases/0.167.0-x86_64-unknown-linux-musl/bin/codex'),sha256='0'*64,upstream_version='0.167.0',revision='old',source='https://github.com/openai/codex/releases/download/rust-v0.167.0/test')))))
            accounts.path.write_text(accounts.path.read_text()+'\n[builds]\nmanifest='+json.dumps(str(manifest))+'\n')
            owner=IdentityConfiguration(root);old=owner.execute('preview',dict(account='stock'));self.assertEqual(old['status'],'preview')
            later=self.package(installation,'0.178.0');later.write_text((source/'codex').read_text().replace('0.177.1','0.178.0'))
            current.unlink();current.symlink_to(later.parent.parent)
            with self.assertRaises(InventoryError):owner.execute('apply',dict(account='stock',expected_snapshot=old['snapshot']))
            fresh=owner.execute('preview',dict(account='stock'));self.assertEqual(fresh['version'],'0.178.0');self.assertEqual(fresh['status'],'preview')
            self.assertEqual((stock/'config.toml').read_text(),'# kept\n')

    def test_explicit_unregistered_account_does_not_inherit_global_stock(self):
        from codex_profiles.build_channels import load_build,BuildError
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);installation=root/'standalone';native=self.package(installation,'0.177.1');(installation/'current').symlink_to(native.parent.parent)
            home=root/'account';home.mkdir();row=dict(executable=str(native),sha256=hashlib.sha256(native.read_bytes()).hexdigest(),upstream_version='0.177.1',revision='stock',source='https://github.com/openai/codex/releases/download/rust-v0.177.1/test')
            manifest=root/'builds.json';manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=row),tenants={str(home):dict(builds=dict(stock=None))})))
            with self.assertRaises(BuildError):load_build(manifest,'stock',home)

    def test_cutover_during_capability_probe_does_not_publish_old_preview(self):
        from test_session_identity_config import fixture
        from codex_wake.session_identity_config import IdentityConfiguration
        from codex_wake.managed_inventory import InventoryError
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);root.chmod(0o700);source=root/'native-fixture';source.mkdir();fixture(source,version='0.177.1',native_version='0.177.1')
            installation=root/'standalone';first=self.package(installation,'0.177.1');later=self.package(installation,'0.178.0');later.write_text((source/'codex').read_text().replace('0.177.1','0.178.0'))
            current=installation/'current';current.symlink_to(first.parent.parent)
            cutover="else:\n    pointer=Path("+repr(str(current))+");pointer.unlink();pointer.symlink_to("+repr(str(later.parent.parent))+")"
            first.write_text((source/'codex').read_text().replace('else:',cutover))
            accounts=ControllerAccounts(root/'controller-accounts.toml',host='fixture',environment='test');accounts.execute('accounts.init',{})
            stock=root/'stock';stock.mkdir(mode=0o700);(stock/'config.toml').write_text('# kept\n');accounts.execute('stores.register',dict(selector='stock',home=str(stock)))
            manifest=root/'builds.json';manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=dict(executable=str(installation/'releases/old/bin/codex'),sha256='0'*64,upstream_version='0.167.0',revision='old',source='https://github.com/openai/codex/releases/download/rust-v0.167.0/test')))))
            accounts.path.write_text(accounts.path.read_text()+'\n[builds]\nmanifest='+json.dumps(str(manifest))+'\n')
            with self.assertRaises(InventoryError) as held:IdentityConfiguration(root).execute('preview',dict(account='stock'))
            self.assertEqual(held.exception.code,'stale_target')
            self.assertEqual((stock/'config.toml').read_text(),'# kept\n')
