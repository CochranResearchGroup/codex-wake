"""The monitor-tree sampler attributes RSS to the image supplying its stat record."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


class TrackingSamplerTests(unittest.TestCase):
    def test_unusual_comm_and_disappearing_child(self):
        scripts = Path(__file__).resolve().parents[1] / 'scripts'
        spec = importlib.util.spec_from_file_location('tracking_overhead', scripts / 'tracking_overhead.py')
        benchmark = importlib.util.module_from_spec(spec)
        with patch.object(sys, 'path', [str(scripts), *sys.path]):
            spec.loader.exec_module(benchmark)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proc = root / '91'
            task = proc / 'task' / '91'
            task.mkdir(parents=True)
            (task / 'children').write_text('92')
            fields = ['S', *(['0'] * 21)]
            fields[11:15] = ['1', '2', '3', '4']
            fields[19], fields[21] = '888', '25'
            (proc / 'stat').write_text('91 (shell) (worker)) ' + ' '.join(fields))
            (proc / 'io').write_text('write_bytes: 4096\n')
            identities = {}
            with patch.object(benchmark, 'Path', side_effect=lambda _, pid: root / pid):
                cpu, rss, writes, names = benchmark.sample_tree(91, identities)
            self.assertEqual(cpu, 10 / os.sysconf('SC_CLK_TCK'))
            self.assertEqual(names, {'shell) (worker)': 25 * os.sysconf('SC_PAGE_SIZE')})
            self.assertEqual(sum(names.values()), rss)
            self.assertEqual(writes, 4096)
            self.assertEqual(identities, {91: '888'})
