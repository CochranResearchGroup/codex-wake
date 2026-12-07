from pathlib import Path
import tempfile
import unittest
import io
import tarfile


class ReleaseLifecycleTests(unittest.TestCase):
    def test_unattended_activation_requires_opt_in(self):
        from codex_wake.release_lifecycle import Lifecycle
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = {'prefix': str(root), 'target': 'linux-x86_64',
                      'trusted_key': str(root / 'trust.pem'), 'channel': 'prerelease'}
            result = Lifecycle(config, clock=lambda: (1000, 1001)).apply('v1.0.0')
            self.assertEqual(result['status'], 'held')
            self.assertEqual(result['reason'], 'automatic_application_disabled')
            self.assertFalse((root / 'current').exists())

    def test_fleet_pin_and_maintenance_window_hold_before_service_effects(self):
        from codex_wake.release_lifecycle import Lifecycle
        with tempfile.TemporaryDirectory() as temporary:
            config = {'prefix': temporary, 'target': 'linux-x86_64',
                      'trusted_key': str(Path(temporary) / 'trust.pem'),
                      'automatic_apply': True, 'maintenance_utc': [2, 3],
                      'fleet_pin': 'v1.0.0'}
            service = Lifecycle(config, clock=lambda: (1000, 1001))
            self.assertEqual(service.apply('v1.1.0')['reason'], 'fleet_version_pin')
            self.assertEqual(service.apply('v1.0.0')['reason'], 'outside_maintenance_utc')
            # Manual selection still honors the operator's configured Fleet pin.
            self.assertEqual(service.apply('v1.1.0', manual=True)['reason'], 'fleet_version_pin')

    def test_failed_candidate_rolls_back_and_holds_exact_version(self):
        from codex_wake.release_lifecycle import Lifecycle
        from codex_wake.release_set import prepare_release_set, sign_release_set
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            key = Ed25519PrivateKey.generate()
            trust, private = root / 'trust.pem', root / 'private.pem'
            trust.write_bytes(key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
            private.write_bytes(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
            config = {'prefix': str(root / 'installation'), 'target': 'linux-x86_64',
                      'trusted_key': str(trust), 'channel': 'stable', 'automatic_apply': True,
                      'maintenance_utc': [0, 24], 'drain_timeout_seconds': 0}
            class Services:
                crash = False
                healthy_candidate = False
                failed_version = 'v1.1.0'
                def preflight(self, version): return {'compatible': True, 'rollback_safe': True, 'settings_complete': True}
                def quiesce(self, lease): return {'status': 'quiescent', 'lease': lease}
                stops = 0
                def stop(self): self.stops += 1
                def start(self):
                    if self.crash:
                        self.crash = False
                        raise KeyboardInterrupt('updater interrupted')
                def resume(self, lease): pass
                def verify(self, version):
                    return {'local': version != self.failed_version or self.healthy_candidate, 'peer': 'ready', 'state_compatible': True}
            service = Lifecycle(config, clock=lambda: (1000, 1001), adapter=Services())
            for version in ('v1.0.0', 'v1.1.0', 'v1.2.0'):
                source = root / version
                source.mkdir()
                inventory = []
                for component, filename in [('wake', 'bin/codex-wake'), ('codex-modded', 'bin/codex')]:
                    name = component + '.tar.gz'
                    with tarfile.open(source / name, 'w:gz') as archive:
                        member = tarfile.TarInfo(filename)
                        member.size, member.mode = 4, 0o755
                        archive.addfile(member, io.BytesIO(b'test'))
                    inventory.append(('linux-x86_64', component, name, 'a' * 40))
                prepare_release_set(source, version, inventory)
                sign_release_set(source, private, trust)
                service.stage(version, source)
            # The explicit installation selection is the accepted baseline.
            (service.prefix / 'current').symlink_to(service.prefix / 'releases/v1.0.0')
            from codex_wake.release_admission import admission
            import json
            def interrupted_drain_clock():
                if json.loads((service.state_root / 'state.json').read_text()).get('attempt'):
                    raise KeyboardInterrupt('updater interrupted while draining')
                return 1000, 1001
            service.config['drain_timeout_seconds'] = 5
            service.clock = interrupted_drain_clock
            with admission(service.prefix):
                with self.assertRaises(KeyboardInterrupt):
                    service.apply('v1.1.0')
                service.clock = lambda: (1000, 1001)
                recovered_drain = service.reconcile()
                self.assertEqual(recovered_drain['status'], 'reconciled')
                self.assertEqual(recovered_drain['reason'], 'interrupted_before_activation')
                self.assertEqual(service.adapter.stops, 0, 'recovery interrupted work that had not drained')
                self.assertIsNone(service.status()['attempt'])
            service.config['drain_timeout_seconds'] = 0
            with admission(service.prefix):
                self.assertEqual(service.apply('v1.1.0')['reason'], 'request_or_delivery_in_flight')
            # Existing work may finish after admission closes; new work must
            # be refused throughout that drain, before any service effects.
            from concurrent.futures import ThreadPoolExecutor
            from threading import Event
            import json
            service.config['drain_timeout_seconds'] = 5
            service.clock = lambda: (1000, 1000.01)
            with ThreadPoolExecutor(max_workers=1) as pool:
                with admission(service.prefix):
                    applying = pool.submit(service.apply, 'v1.1.0')
                    for _ in range(200):
                        if json.loads((service.state_root / 'state.json').read_text()).get('attempt'):
                            break
                        Event().wait(0.01)
                    else:
                        self.fail('activation never closed admission')
                    from codex_wake.release_admission import UpdateHeld
                    with self.assertRaises(UpdateHeld):
                        with admission(service.prefix):
                            self.fail('new work admitted while draining')
                    self.assertFalse(applying.done(), 'finite work was bounced instead of drained')
                result = applying.result(timeout=5)
            self.assertEqual(result['status'], 'rolled_back')
            self.assertEqual((service.prefix / 'current').resolve().name, 'v1.0.0')
            held = service.apply('v1.1.0')
            self.assertEqual(held['reason'], 'failed_release_held')
            self.assertEqual(held['failure_receipt'], result['id'])
            service.adapter.crash = True
            with self.assertRaises(KeyboardInterrupt):
                service.apply('v1.1.0', retry_receipt=result['id'])
            self.assertEqual(service.apply('v1.1.0')['reason'], 'reconciliation_required')
            restarted = Lifecycle(config, clock=lambda: (1000, 1001), adapter=Services())
            recovered = restarted.reconcile()
            self.assertEqual(recovered['status'], 'rolled_back')
            self.assertEqual(recovered['reason'], 'interrupted_activation')
            self.assertEqual(restarted.status()['current'], str(service.prefix / 'releases/v1.0.0'))
            self.assertIsNone(restarted.status()['attempt'])
            restarted.adapter.healthy_candidate = True
            applied = restarted.apply('v1.1.0', retry_receipt=recovered['id'])
            self.assertEqual(applied['status'], 'applied')
            self.assertNotIn('v1.1.0', restarted.status()['failed'])
            restarted.adapter.healthy_candidate = False
            restarted.adapter.failed_version = 'v1.2.0'
            self.assertEqual(restarted.apply('v1.2.0')['status'], 'rolled_back')
            self.assertEqual(restarted.status()['active']['previous'], 'v1.0.0')
            restarted.adapter.failed_version = 'v1.1.0'
            # A health rollback interrupted during draining must still respect
            # the admitted work when a new updater reconciles its journal.
            restarted.config['drain_timeout_seconds'] = 5
            restarted.clock = interrupted_drain_clock
            with admission(restarted.prefix):
                with self.assertRaises(KeyboardInterrupt):
                    restarted.verify()
                restarted.clock = lambda: (1000, 1001)
                restarted.config['drain_timeout_seconds'] = 0
                self.assertEqual(restarted.reconcile()['reason'], 'request_or_delivery_in_flight')
                self.assertEqual(Path(restarted.status()['current']).name, 'v1.1.0')
            self.assertEqual(restarted.reconcile()['status'], 'rolled_back')
            self.assertEqual(restarted.status()['current'], str(service.prefix / 'releases/v1.0.0'))
            restarted.adapter.healthy_candidate = True
            restarted.apply('v1.1.0', retry_receipt=restarted.status()['failed']['v1.1.0'])
            restarted.apply('v1.0.0', manual=True)
            restarted.adapter.healthy_candidate = False
            restarted.adapter.failed_version = 'v1.0.0'
            self.assertEqual(restarted.verify()['status'], 'rolled_back')
            held_baseline = restarted.status()['failed']['v1.0.0']
            restarted.adapter.failed_version = 'v1.1.0'
            self.assertEqual(restarted.verify()['reason'], 'rollback_target_failed_release_held')
            self.assertIsNotNone(restarted.status()['attempt'])
            self.assertEqual(restarted.reconcile(retry_receipt=held_baseline)['status'], 'rolled_back')

    def test_drain_holds_when_qualified_time_reaches_its_limit(self):
        from codex_wake.release_admission import admission, UpdateHeld
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'lifecycle').mkdir()
            with admission(root):
                with self.assertRaises(UpdateHeld):
                    with admission(root, drain=True, clock=lambda: (1000, 1001), timeout=0.5):
                        self.fail('in-flight work was not held')

    def test_daily_checks_default_on_and_preserve_current_during_outage(self):
        from codex_wake.release_lifecycle import Lifecycle
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = {'prefix': str(root), 'target': 'linux-x86_64',
                      'trusted_key': str(root / 'trust.pem'), 'channel': 'stable'}
            def unavailable(version, directory): raise OSError('offline')
            service = Lifecycle(config, clock=lambda: (1000, 1001), discover=lambda channel: 'v1.0.0',
                                retrieve=unavailable)
            result = service.check()
            self.assertEqual(result['status'], 'check_pending')
            self.assertEqual(result['reason'], 'release_source_unavailable')
            self.assertEqual(result['version'], 'v1.0.0')
            self.assertGreater(result['next_check_utc'], 87400)
            self.assertEqual(service.tick()['status'], 'not_due')
