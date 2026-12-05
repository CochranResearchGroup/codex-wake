"""Shared SSH requests retain one destination census across phase boundaries."""
import importlib.util
from pathlib import Path
import unittest


class TrackingLifecycleTests(unittest.TestCase):
    def test_crossing_phase_preserves_one_to_one_and_zero_per_tab_reads(self):
        path = Path(__file__).resolve().parents[1] / 'scripts/tracking_overhead_report.py'
        spec = importlib.util.spec_from_file_location('tracking_overhead_report', path)
        report = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(report)
        arm = dict(phases=dict(
            idle=dict(inventories=2, request_ids=['1', '2'], remote_native_methods={'thread/loaded/list': 1}),
            changes=dict(inventories=1, request_ids=['3'], remote_native_methods={'thread/loaded/list': 2}),
            outage=dict(inventories=1, request_ids=['4'], remote_native_methods={})))
        self.assertFalse(report.idle_remote_probes(arm, 0))  # Original replay.
        peers = {str(i+10): {'thread/loaded/list': 1} for i in range(1, 4)}
        lifecycle = dict(attempts=['1', '2', '3', '4'], receivers=[['1','11'],['2','12'],['3','13']],
                         native_methods=peers)
        arm['remote_request_lifecycle'] = lifecycle
        # The first bind reads four UUIDs before the measurement starts.
        lifecycle['attempts'].insert(0, 'bootstrap')
        lifecycle['receivers'].append(['bootstrap', '9'])
        peers['9'] = {'thread/loaded/list': 1, 'thread/read': 4}
        self.assertTrue(report.idle_remote_probes(arm, 0))
        peers['12']['thread/read'] = 1
        self.assertFalse(report.idle_remote_probes(arm, 0))
        peers['12'] = {'thread/loaded/list': 2}
        self.assertFalse(report.idle_remote_probes(arm, 0))
        peers['12'] = {}
        self.assertFalse(report.idle_remote_probes(arm, 0))
        del peers['12']
        lifecycle['receivers'].remove(['2', '12'])
        self.assertFalse(report.idle_remote_probes(arm, 0))
