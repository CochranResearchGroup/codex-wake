"""Run unit tests with a private synthetic clock shared by subprocesses."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.stable_time_fixture import stable_time_fixture


if __name__ == '__main__':
    arguments = sys.argv[1:] or ['discover', '-s', 'tests', '-p', 'test_*.py']
    with tempfile.TemporaryDirectory(prefix='cw-unit-') as directory, stable_time_fixture() as configuration:
        root = Path(directory)
        with patch.dict(os.environ, CODEX_WAKE_STABLE_TIME_CONFIG=str(configuration),
                        XDG_CONFIG_HOME=str(root / 'config'), XDG_STATE_HOME=str(root / 'state')):
            unittest.main(module=None, argv=[sys.argv[0], *arguments])
