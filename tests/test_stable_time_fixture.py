import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from codex_wake import measurements, native_clock
from tests.stable_time_fixture import stable_time_fixture


class StableTimeFixtureTests(unittest.TestCase):
    def test_parent_and_child_observe_one_authenticated_counter_epoch(self):
        with stable_time_fixture() as configuration, patch.dict(
                os.environ, CODEX_WAKE_STABLE_TIME_CONFIG=str(configuration)):
            before = native_clock.snapshot()
            child = json.loads(subprocess.check_output([
                sys.executable, '-c',
                'import json; from codex_wake.native_clock import snapshot; print(json.dumps(snapshot()))',
            ], text=True))
            self.assertEqual(before['reason'], 'authenticated_utc')
            self.assertEqual(child['reason'], 'authenticated_utc')
            self.assertEqual(before['counter']['epoch'], child['counter']['epoch'])
            self.assertLessEqual(before['counter']['counter'], child['counter']['counter'])

    def test_wrong_token_is_refused_by_the_service(self):
        with stable_time_fixture() as configuration:
            value = json.loads(configuration.read_text())
            token = Path(value['token_file'])
            token.write_text('0' * 64)
            with patch.dict(os.environ, CODEX_WAKE_STABLE_TIME_CONFIG=str(configuration)):
                result = native_clock.snapshot()
            self.assertEqual(result['reason'], 'stable_time_client_transport_failed')
            self.assertIsNone(result['utc'])
            self.assertIsNone(result['counter'])

    def test_explicitly_disabling_configuration_still_holds(self):
        with stable_time_fixture(), patch.dict(os.environ, CODEX_WAKE_STABLE_TIME_CONFIG=''):
            with self.assertRaises(measurements.TimeUnavailable):
                measurements.snapshot()
