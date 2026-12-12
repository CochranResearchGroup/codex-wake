import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from codex_wake.supervisor_recovery_notices import configured_notifier


class RecoveryNotices(unittest.TestCase):
    def test_private_config_delivers_stable_event_on_stdin_without_shell(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); destination=base/'received.json'; config=SimpleNamespace(state_dir=base)
            program=base/'receive.py'
            program.write_text('import sys,json,pathlib\na=json.load(sys.stdin)\npathlib.Path(sys.argv[1]).write_text(json.dumps(a))\nprint(json.dumps({"status":"sent","id":12}))\n')
            path=base/'recovery-notices.json';path.write_text(json.dumps({'argv':[sys.executable,str(program),str(destination)]}));path.chmod(0o600)
            event={'incident_id':'stable-123','reason':'scheduler_progress_missing'}
            result=configured_notifier(config)(event)
            self.assertEqual(json.loads(destination.read_text()),event)
            self.assertEqual(result['status'],'sent')
            path.chmod(0o644)
            with self.assertRaises(ValueError):configured_notifier(config)(event)

    def test_missing_config_keeps_local_incident_and_nonaccepted_is_not_success(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);config=SimpleNamespace(state_dir=base)
            self.assertIsNone(configured_notifier(config))
            path=base/'recovery-notices.json';path.write_text(json.dumps({'argv':[sys.executable,'-c','print("{}")']}));path.chmod(0o600)
            with self.assertRaises(ValueError):configured_notifier(config)({'incident_id':'x'})
