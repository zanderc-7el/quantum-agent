"""Offline platform integration checks using a disposable database."""

import math
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.common import APIError
from backend.human_reports import html_report
from backend.local_simulation import IDS, PARAMS, SimulationController
from backend.synthetic_signals import response


class LocalSimulation(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / 'demo.sqlite'

    def controller(self, seed=False):
        instance = SimulationController(demo_db=self.database, seed=seed)
        self.addCleanup(instance.close)
        return instance

    def test_qubits_and_methods(self):
        sim = self.controller()
        self.assertEqual([r['id'] for r in sim.history['resources']], IDS)
        self.assertEqual(len(sim.catalog.chip['topology']['edges']), 31)
        self.assertEqual(len(sim.catalog.methods), 24)
        for i, method in enumerate(sim.catalog.methods):
            q = IDS[i % len(IDS)]
            with self.subTest(method=method, qubit=q):
                wf = sim.create(
                    {
                        'name': method,
                        'mode': 'replay',
                        'resourceIds': [q],
                        'simulationMethod': method,
                        'simulationParameters': {'points': 51, 'shots': 1000},
                    }
                )
                (node,) = wf['nodes']
                params = sim.detail(wf['id'], node['id'])['parameters']
                self.assertEqual(params['drive_hz'], PARAMS[q]['drive_hz'])
                self.assertEqual(params['points'], 51)
                result = response(wf, node)
                self.assertTrue(result['series'])
                self.assertEqual(result['quality']['status'], 'unverified')
                self.assertEqual(result['dataKind'], 'simulated')
                self.assertEqual(response(wf, node)['series'], result['series'])
                for trace in result['series']:
                    self.assertGreater(len(trace['x']), 1)
                    self.assertEqual(len(trace['x']), len(trace['y']))
                    self.assertTrue(all(math.isfinite(x) for x in trace['x'] + trace['y']))

    def test_reject_device_operations_and_invalid_selections(self):
        sim = self.controller()
        self.assertFalse(sim.adapter.capabilities()['physicalHardware'])
        self.assertFalse(sim.adapter.preflight()['hardwareConnected'])
        with self.assertRaises(APIError):
            sim.adapter.execute()
        for overrides in [
            {'mode': 'real'},
            {'resourceIds': ['Q20']},
            {'experiment': 'two', 'resourceIds': ['Q03', 'Q03']},
            {'experiment': 'two', 'resourceIds': ['Q03', 'Q05']},
            {'simulationMethod': 'sq_t1', 'simulationParameters': {'points': 10.5}},
            {'simulationMethod': 'sq_t1', 'simulationParameters': {'start_s': 8e-6, 'stop_s': 2e-6}},
        ]:
            with self.assertRaises(APIError):
                sim.create(
                    {'name': 'Invalid target', 'mode': 'replay', 'resourceIds': ['Q11'], **overrides}
                )

    def test_examples_are_persistent_and_unverified(self):
        sim = SimulationController(demo_db=self.database)
        try:
            original_ids = {wf['id'] for wf in sim.list()}
            self.assertEqual(len(original_ids), 9)
        finally:
            sim.close()
        sim = self.controller(seed=True)
        self.assertEqual(original_ids, {wf['id'] for wf in sim.list()})
        (batch,) = sim.workspace.list_campaigns()
        self.assertEqual([c['simulationCount'] for c in batch['children']], [8, 8, 8])
        (pair,) = [wf for wf in sim.list() if wf['experiment'] == 'two']
        self.assertEqual(len(pair['nodes']), 23)
        self.assertEqual(pair['status'], 'completed')
        self.assertFalse(pair['workflowComplete'])
        self.assertTrue(all(node['engineState'] == 'simulated' for node in pair['nodes']))
        html = html_report(sim, sim.report(pair['id'])).decode()
        self.assertIn('模拟报告', html)
        self.assertGreaterEqual(html.count('<svg'), 23)

    def test_manual_queue_respects_scan(self):
        sim = self.controller()
        wf = sim.create(
            {
                'name': 'Q15 Rabi',
                'mode': 'replay',
                'resourceIds': ['Q15'],
                'simulationMethod': 'sq_rabi_amplitude',
                'simulationParameters': {'amp_start': 0.1, 'amp_stop': 0.8, 'points': 50},
            }
        )
        sim.action(
            wf['id'],
            {'action': 'start', 'expectedRevision': wf['revision'], 'operationId': 'sim-test-start'},
        )
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            wf = sim.get(wf['id'])
            if wf['status'] == 'completed':
                break
            time.sleep(0.05)
        self.assertEqual(wf['status'], 'completed')
        x = wf['nodes'][0]['result']['series'][0]['x']
        self.assertEqual((len(x), x[0], x[-1]), (50, 0.1, 0.8))
        self.assertEqual(wf['resultSummary']['verifiedNodes'], 0)
