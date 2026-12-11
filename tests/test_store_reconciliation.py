import json
from pathlib import Path
import tempfile
import tomllib
import unittest

from codex_wake.controller_accounts import ControllerAccounts
from codex_wake.managed_inventory import InventoryError


class StoreReconciliationTests(unittest.TestCase):
    def fixture(self, root):
        root.chmod(0o700)
        home = root / 'stock'
        home.mkdir(mode=0o700)
        (home / 'config.toml').write_text('# preserved\n')
        owner = ControllerAccounts(root / 'controller-accounts.toml', host='test', environment='wsl')
        owner.execute('accounts.init', {})
        store = owner.execute('stores.register', dict(selector='stock', home=str(home)))['store']
        return owner, home, store

    def stale_device(self, owner, home):
        # Fixture models persisted pre-reboot registration, not a resolver mock.
        info = home.stat()
        text = owner.path.read_text().replace(
            json.dumps(f'{info.st_dev}:{info.st_ino}'), json.dumps(f'{info.st_dev+1}:{info.st_ino}'))
        owner.path.write_text(text)

    def test_legacy_reconciliation_preserves_store_and_does_not_modify_home(self):
        with tempfile.TemporaryDirectory() as directory:
            owner, home, original = self.fixture(Path(directory))
            self.stale_device(owner, home)
            # Model a pre-migration registration without persistent identity.
            data = owner.path.read_text()
            data = '\n'.join(line for line in data.splitlines() if line.split('=', 1)[0].strip().strip(chr(34)) != 'home_identity')+'\n'
            owner.path.write_text(data)
            before = owner.path.read_bytes()
            with self.assertRaises(InventoryError):
                owner.execute('stores.resolve', dict(selector='stock'))
            preview = owner.execute('stores.reconcile.preview', dict(selector='stock'))
            self.assertEqual(owner.path.read_bytes(), before)
            result = owner.execute('stores.reconcile.apply', dict(selector='stock', expected_snapshot=preview['snapshot']))
            self.assertEqual(result['store']['store_id'], original['store_id'])
            self.assertEqual(owner.execute('stores.resolve', dict(selector='stock'))['store']['store_id'], original['store_id'])
            self.assertEqual((home/'config.toml').read_text(), '# preserved\n')
            self.assertEqual(sorted(p.name for p in home.iterdir()), ['config.toml'])

    def test_registered_store_survives_device_only_change_with_fresh_operation_target(self):
        from unittest.mock import patch
        import os
        with tempfile.TemporaryDirectory() as directory:
            owner, home, original = self.fixture(Path(directory))
            previous = owner.execute('accounts.resolve', dict(selector='stock'))['account']['target']
            actual_stat = Path.stat
            def remounted(path, *args, **kwargs):
                value = actual_stat(path, *args, **kwargs)
                if path == home:
                    fields = list(value); fields[2] = value.st_dev + 1
                    return os.stat_result(fields)
                return value
            with patch.object(Path, 'stat', remounted):
                current = owner.execute('stores.resolve', dict(selector='stock'))['store']
                self.assertEqual(current['store_id'], original['store_id'])
                target = owner.execute('accounts.resolve', dict(selector='stock'))['account']['target']
                self.assertNotEqual(target['home_generation'], previous['home_generation'])
                with self.assertRaises(InventoryError):
                    owner.execute('accounts.resolve', dict(selector='stock', expected_target=previous))

    def test_cli_reconciliation_requires_exact_preview_snapshot(self):
        import contextlib
        import io
        from codex_wake.cli import main
        with tempfile.TemporaryDirectory() as directory:
            owner, home, original = self.fixture(Path(directory))
            def cli(*args):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    code = main(['--wake-root',directory,'stores','reconcile',*args,'--json'])
                self.assertEqual(code,0,output.getvalue())
                return json.loads(output.getvalue())
            preview = cli('preview','stock')['result']
            applied = cli('apply','stock','--expected-snapshot',preview['snapshot'])['result']
            self.assertEqual(applied['store']['store_id'],original['store_id'])

    def test_reconciliation_rejects_changed_registry_and_replacement_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            owner, home, original = self.fixture(Path(directory))
            preview = owner.execute('stores.reconcile.preview', dict(selector='stock'))
            owner.path.write_text(owner.path.read_text()+'\n# concurrent registry change\n')
            with self.assertRaises(InventoryError) as changed:
                owner.execute('stores.reconcile.apply', dict(selector='stock',expected_snapshot=preview['snapshot']))
            self.assertEqual(changed.exception.code,'stale_target')
            preview = owner.execute('stores.reconcile.preview', dict(selector='stock'))
            saved = home.with_name('original'); home.rename(saved);home.mkdir(mode=0o700)
            with self.assertRaises(InventoryError):
                owner.execute('stores.reconcile.apply', dict(selector='stock',expected_snapshot=preview['snapshot']))
            home.rmdir();home.symlink_to(saved,target_is_directory=True)
            with self.assertRaises(InventoryError):
                owner.execute('stores.reconcile.preview', dict(selector='stock'))
            self.assertEqual((saved/'config.toml').read_text(),'# preserved\n')

    def test_other_filesystem_with_same_inode_and_unavailable_identity_stay_held(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        import os
        with tempfile.TemporaryDirectory() as directory:
            owner, home, original = self.fixture(Path(directory))
            with patch.object(os,'statvfs',return_value=SimpleNamespace(f_fsid=1)):
                with self.assertRaises(InventoryError):
                    owner.execute('stores.resolve', dict(selector='stock'))
                with self.assertRaises(InventoryError):
                    owner.execute('stores.reconcile.preview', dict(selector='stock'))
            with patch.object(os,'statvfs',side_effect=OSError('unavailable')):
                with self.assertRaises(InventoryError):
                    owner.execute('stores.resolve', dict(selector='stock'))

    def test_identity_config_preview_recovers_but_old_configuration_plan_stays_stale(self):
        from test_session_identity_config import fixture
        from codex_wake.session_identity_config import IdentityConfiguration
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory);root.chmod(0o700)
            home = fixture(root,'# profile preserved\n')
            stock = root/'stock'; stock.mkdir(mode=0o700);(stock/'config.toml').write_text('# stock preserved\n')
            accounts = ControllerAccounts(root/'controller-accounts.toml',host='test',environment='wsl')
            accounts.execute('stores.register',dict(selector='stock',home=str(stock)))
            accounts.path.write_text('\n'.join(line for line in accounts.path.read_text().splitlines() if line.split('=',1)[0].strip().strip(chr(34))!='home_identity')+'\n')
            config = IdentityConfiguration(root)
            old = config.execute('preview',dict(account='work'))
            self.stale_device(accounts,stock)
            text = '\n'.join(line for line in accounts.path.read_text().splitlines() if line.split('=',1)[0].strip().strip(chr(34))!='home_identity')+'\n'
            accounts.path.write_text(text)
            with self.assertRaises(InventoryError):config.execute('preview',dict(account='work'))
            preview = accounts.execute('stores.reconcile.preview',dict(selector='stock'))
            accounts.execute('stores.reconcile.apply',dict(selector='stock',expected_snapshot=preview['snapshot']))
            new = config.execute('preview',dict(account='work'))
            self.assertEqual(new['status'],'preview')
            with self.assertRaises(InventoryError):
                config.execute('apply',dict(account='work',expected_snapshot=old['snapshot']))
            self.assertEqual((home/'config.toml').read_text(),'# profile preserved\n')

    def test_admin_reconciliation_is_pinned_and_api_mcp_share_preview(self):
        import os
        import socket
        import time
        from types import SimpleNamespace
        from codex_wake.account_management import registry_target
        from codex_wake.controller_auth import Actor, AuthError
        from codex_wake.controller_http import ProtectedOperations
        from codex_wake.controller_operations import ControllerOperations
        from codex_wake.managed_inventory import ManagedInventory
        from codex_wake.mcp_server import CommandRunner
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            owner, home, original = self.fixture(root)
            owner.path.write_text('\n'.join(line for line in owner.path.read_text().splitlines() if line.split('=',1)[0].strip().strip(chr(34))!='home_identity')+'\n')
            host, environment = socket.gethostname(), os.environ.get('WSL_DISTRO_NAME') or os.name
            owner = ControllerAccounts(owner.path,host=host,environment=environment)
            target = dict(registry_target(owner),home=str(home),home_generation=original['home_generation'],store_id=original['store_id'])
            actor = Actor('fixture','service','fixture','grant','fixture','fixture',frozenset({'admin'}),[target],time.time()+600)
            protected = ProtectedOperations(SimpleNamespace(authenticate=lambda token: actor),ControllerOperations(ManagedInventory(root),host=host,environment=environment,accounts=owner))
            args = dict(selector='stock')
            with self.assertRaises(InventoryError):
                protected.execute('token','stores.reconcile.preview',dict(args,home='/caller-selected-home'))
            preview = protected.execute('token','stores.reconcile.preview',args)
            config = dict(version=1,local_caller=dict(subject=actor.subject,client_id=actor.client_id,grant_id=actor.grant_id,issuer=actor.issuer,resource=actor.resource,scopes=sorted(actor.scopes),targets=actor.targets,expires_at=actor.expires_at))
            (root/'controller-messaging.json').write_text(json.dumps(config))
            native, failed = CommandRunner(wake_root=root).call('wake_controller_store_reconcile_preview',args)
            self.assertFalse(failed,native)
            self.assertEqual(native['result'],preview['result'])
            snapshot = preview['result']['snapshot']
            actor = Actor('fixture','service','fixture','grant','fixture','fixture',frozenset({'account.observe','control'}),[target],time.time()+600)
            with self.assertRaises(AuthError):
                protected.execute('token','stores.reconcile.apply',dict(args,expected_snapshot=snapshot))
            actor = Actor('fixture','service','fixture','grant','fixture','fixture',frozenset({'admin'}),[dict(target,store_id='another-store')],time.time()+600)
            with self.assertRaises(AuthError):
                protected.execute('token','stores.reconcile.apply',dict(args,expected_snapshot=snapshot))
            actor = Actor('fixture','service','fixture','grant','fixture','fixture',frozenset({'admin'}),[target],time.time()+600)
            applied = protected.execute('token','stores.reconcile.apply',dict(args,expected_snapshot=snapshot))
            self.assertEqual(applied['result']['store']['store_id'],original['store_id'])
            with self.assertRaises(AuthError):
                protected.execute('token','stores.reconcile.preview',args)

    def test_revoked_admin_cannot_publish_reconciliation(self):
        import time
        from codex_wake.account_management import registry_target
        from codex_wake.controller_auth import Actor, AuthError
        from codex_wake.profile_operations import execute
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);owner, home, original=self.fixture(root)
            owner.path.write_text('\n'.join(line for line in owner.path.read_text().splitlines() if line.split('=',1)[0].strip().strip(chr(34))!='home_identity')+'\n')
            preview=owner.execute('stores.reconcile.preview',dict(selector='stock'))
            target=dict(registry_target(owner),home=str(home),home_generation=original['home_generation'],store_id=original['store_id'])
            actor=Actor('fixture','service','fixture','grant','fixture','fixture',frozenset({'admin'}),[target],time.time()+600)
            before=owner.path.read_bytes();checks=[]
            def authorize():
                checks.append(True)
                return actor if len(checks)<3 else None
            with self.assertRaises(AuthError):
                execute(root,'stores.reconcile.apply',dict(selector='stock',expected_snapshot=preview['snapshot']),accounts=owner,actor=actor,authorize=authorize)
            self.assertEqual(owner.path.read_bytes(),before,'revoked grant must not change registry bytes')

    def test_registry_change_cannot_apply_another_stores_snapshot_under_old_grant(self):
        import time
        from codex_wake.account_management import registry_target
        from codex_wake.controller_auth import Actor, AuthError
        from codex_wake.profile_operations import execute
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);owner, home, original=self.fixture(root)
            owner.path.write_text('\n'.join(line for line in owner.path.read_text().splitlines() if line.split('=',1)[0].strip().strip(chr(34))!='home_identity')+'\n')
            original_bytes=owner.path.read_bytes()
            target=dict(registry_target(owner),home=str(home),home_generation=original['home_generation'],store_id=original['store_id'])
            replacement=original_bytes.replace(original['store_id'].encode(),b'another-store')
            owner.path.write_bytes(replacement)
            other=owner.execute('stores.reconcile.preview',dict(selector='stock'))
            owner.path.write_bytes(original_bytes)
            actor=Actor('fixture','service','fixture','grant','fixture','fixture',frozenset({'admin'}),[target],time.time()+600)
            checks=[]
            def authorize():
                checks.append(True)
                if len(checks)==2:owner.path.write_bytes(replacement)
                return actor
            with self.assertRaises((InventoryError,AuthError)):
                execute(root,'stores.reconcile.apply',dict(selector='stock',expected_snapshot=other['snapshot']),accounts=owner,actor=actor,authorize=authorize)
            self.assertEqual(owner.path.read_bytes(),replacement)
