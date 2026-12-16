"""Loopback-only contract for the offline topology launcher."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend.common import APIError
from backend.human_reports import html_report
from backend.local_simulation import SimulationController
from backend.topology_runs import resolve_run, simulation_couplers


class TopologyRuns(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        # Keep queued state deterministic. Advance the same replay runner explicitly.
        with patch.object(SimulationController, '_loop', return_value=None):
            self.sim = SimulationController(demo_db=Path(temporary.name) / 'db.sqlite', seed=False)
        self.addCleanup(self.sim.close)
        self.chip, self.wire = self.sim.catalog.chip, self.sim.catalog.wiring
        self.request = {
            'operationId': 'topology-action-1',
            'protocol': 'cz_full',
            'resourceIds': ['Q12', 'Q11'],
            'edgeId': 'Q11-Q12',
            'chipVersionId': self.chip['id'],
            'deploymentVersionId': self.wire['id'],
        }
        self.launch = self.sim.workspace.launch_topology

    def test_atomic_start_receipt_and_simulated_results(self):
        with ThreadPoolExecutor(max_workers=2) as executor:
            receipts = list(executor.map(self.launch, [self.request, self.request]))
        self.assertEqual(receipts[0], receipts[1])
        (wid,) = receipts[0]['workflowIds']
        (wf,) = self.sim.list()
        self.assertEqual(
            (wf['id'], wf['mode'], wf['status'], len(wf['nodes'])), (wid, 'replay', 'queued', 23)
        )
        self.assertEqual(wf['topologyRun']['edgeId'], 'Q11-Q12')
        self.assertEqual(wf['resourceIds'], ['Q12', 'Q11'])
        self.assertFalse(wf['hardwareConfirmed'])
        self.assertNotIn('configurationBinding', wf)
        with self.assertRaises(APIError) as conflict:
            self.launch(dict(self.request, protocol='tq_xeb'))
        self.assertEqual(conflict.exception.code, 'IDEMPOTENCY_CONFLICT')
        with self.assertRaises(APIError) as busy:
            self.launch(
                dict(self.request, operationId='busy', resourceIds=['Q10', 'Q11'], edgeId='Q10-Q11')
            )
        self.assertEqual(busy.exception.code, 'TOPOLOGY_BUSY')
        self.sim._replay(wid, example=True)
        (done,) = self.sim.list()
        self.assertEqual(done['status'], 'completed')
        self.assertEqual(done['resultSummary']['verifiedNodes'], 0)
        self.assertTrue(all(n['result']['dataKind'] == 'simulated' for n in done['nodes']))
        self.assertEqual(self.launch(self.request), receipts[0])

    def test_completed_cz_report_shows_metrics_without_opening_raw_json(self):
        (wid,) = self.launch(dict(self.request, start=True, couplerId='C11'))['workflowIds']
        self.sim._replay(wid, example=True)
        nodes = self.sim.get(wid)['nodes']
        page = html_report(self.sim, self.sim.report(wid)).decode()
        summary = page.split('</table>', 1)[0]
        self.assertIn('23 项模拟结果', summary)
        self.assertNotIn('等待结果', summary)
        self.assertEqual(summary.count('<tr><td>'), 23)
        for index, key in [(21, '衰减系数'), (22, '最优值')]:
            result = nodes[index]['result']
            expected = f"{key} {result['metrics'][key]:.7g} {result['units'][key]}".strip()
            self.assertIn(expected, summary)
        self.assertNotIn('独立复测通过', summary)

    def test_named_draft_binds_the_pair_without_starting_or_reserving_it(self):
        req = dict(
            self.request, name='  复测 C11  ', start=False, couplerId='C11', protocol='tq_exchange_off'
        )
        receipt = self.launch(req)
        (wid,) = receipt['workflowIds']
        self.assertEqual(self.launch(req), receipt)
        with self.assertRaises(APIError) as conflict:
            self.launch(dict(req, start=True))
        self.assertEqual(conflict.exception.code, 'IDEMPOTENCY_CONFLICT')
        (draft,) = self.sim.list()
        self.assertEqual((draft['id'], draft['name'], draft['status']), (wid, '复测 C11', 'draft'))
        self.assertEqual(draft['resourceIds'], ['Q12', 'Q11'])
        self.assertEqual(draft['topologyRun']['couplerLine'], 'SIM-Z-C11')
        (node,) = draft['nodes']
        self.assertFalse(node.get('result'))
        start = {'operationId': 'start-draft', 'action': 'start', 'expectedRevision': draft['revision']}
        (other,) = self.launch(dict(self.request, operationId='other', start=True))['workflowIds']
        with self.assertRaises(APIError) as busy:
            self.sim.action(wid, start)
        self.assertEqual(busy.exception.code, 'TOPOLOGY_BUSY')
        self.assertEqual(self.sim.get(wid)['status'], 'draft')
        self.sim._replay(other, example=True)
        self.sim.action(wid, start)
        self.sim.action(wid, start)
        self.sim._replay(wid, example=True)
        completed = self.sim.get(wid)
        self.assertEqual(completed['status'], 'completed')
        (measured,) = completed['nodes']
        self.assertEqual(measured['procedureId'], 'tq_exchange_off')
        self.assertIn('闲置点', measured['result']['metrics'])

    def test_pair_draft_can_be_saved_while_busy_but_must_match_current_wiring_on_start(self):
        (other,) = self.launch(self.request)['workflowIds']
        (wid,) = self.launch(dict(self.request, operationId='save', start=False, couplerId='C11'))[
            'workflowIds'
        ]
        draft = self.sim.get(wid)
        self.assertEqual(draft['status'], 'draft')
        self.assertIn('C11', draft['name'])
        self.sim._replay(other, example=True)
        start = {'operationId': 'stale-start', 'action': 'start', 'expectedRevision': draft['revision']}
        with patch.dict(self.wire, {'id': 'new-version'}), self.assertRaises(APIError) as stale:
            self.sim.action(wid, start)
        self.assertEqual(stale.exception.code, 'TOPOLOGY_VERSION')
        self.assertEqual(self.sim.get(wid)['status'], 'draft')

    def test_manual_pair_drafts_require_explicit_start_and_keep_one_selected_step(self):
        for procedure in ('tq_xeb', 'tq_cz_chevron', 'tq_exchange_off'):
            request = dict(
                self.request, operationId=procedure, protocol=procedure, manual=True,
                start=False, couplerId='C11',
            )
            (wid,) = self.launch(request)['workflowIds']
            self.assertEqual(self.launch(request)['workflowIds'], [wid])
            wf = self.sim.get(wid)
            self.assertTrue(wf['simulationManual'])
            self.assertEqual(wf['status'], 'draft')
            (step,) = wf['nodes']
            self.assertEqual(step['procedureId'], procedure)
            self.assertFalse(step.get('result'))
            self.sim.action(wid, dict(operationId='run-' + procedure, action='start', expectedRevision=wf['revision']))
            self.sim._replay(wid, example=True)
            done = self.sim.get(wid)
            self.assertEqual(done['status'], 'completed')
            self.assertTrue(done['simulationManual'])
            self.assertEqual(done['topologyRun']['couplerId'], 'C11')
            self.assertEqual(done['nodes'][0]['result']['dataKind'], 'simulated')
        (wid,) = self.launch(dict(self.request, protocol='tq_xeb', start=False))['workflowIds']
        self.assertFalse(self.sim.get(wid)['simulationManual'])

    def test_graph_version_identity_and_protocol_checks(self):
        for edge in self.chip['topology']['edges']:
            request = dict(self.request, edgeId=edge['id'], resourceIds=[edge['from'], edge['to']])
            self.assertEqual(resolve_run(request, self.chip, self.wire)[0], 'two')
        for invalid in [
            {'resourceIds': ['Q11', 'Q13']},
            {'resourceIds': ['Q11', 'Q11']},
            {'resourceIds': ['Q11']},
            {'resourceIds': ['Q11', 'SIM-Q12']},
            {'resourceIds': ['Q11', None]},
            {'resourceIds': []},
            {'mode': 'real'},
            {'edgeId': 'Q10-Q11'},
            {'edgeId': None},
            {'protocol': 'unknown'},
            {'protocol': 'batch_full'},
            {'protocol': 'sq_t1'},
            {'name': 'missing start'},
            {'start': 'false'},
            {'start': 1},
            {'manual': True, 'start': False},
            {'manual': True, 'protocol': 'tq_xeb'},
            {'manual': True, 'start': True, 'protocol': 'tq_xeb'},
            {'manual': 'true', 'start': False, 'protocol': 'tq_xeb'},
            {'manual': True, 'start': False, 'protocol': 'tq_exchange_off'},
            {'name': None, 'start': False},
            {'name': 'x' * 121, 'start': True},
            {'protocol': 'sq_t1', 'resourceIds': ['Q11'], 'edgeId': None, 'start': False},
            {'chipVersionId': 'old'},
            {'deploymentVersionId': 'old'},
            {'resourceIds': ['Q11', 'Q13'], 'edgeId': 'Q11-Q13'},
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(APIError):
                self.launch(dict(self.request, **invalid))
        q = next(q for q in self.chip['qubits'] if q['id'] == 'Q11')
        edge = next(e for e in self.chip['topology']['edges'] if e['id'] == 'Q11-Q12')
        for obj, change in [
            (q, {'identityStatus': 'unknown'}),
            (q, {'physicalId': ''}),
            (edge, {'kind': 'bus'}),
            (edge, {'source': ''}),
            (edge, {'confirmation': 'draft'}),
            (self.wire['routes'], {'Q11': {}}),
            (self.chip, {'simulation': False}),
        ]:
            with patch.dict(obj, change), self.assertRaises(APIError):
                self.launch(self.request)
        self.assertEqual(self.sim.list(), [])

    def test_coupler_catalog_is_separate_from_confirmed_links(self):
        inventory = simulation_couplers(self.chip, self.wire)
        self.assertEqual(len({c['id'] for c in inventory}), 20)
        self.assertEqual(len({c['edgeId'] for c in inventory}), 20)
        for c in inventory:
            req = dict(
                self.request,
                protocol='tq_exchange_off',
                resourceIds=c['edgeId'].split('-'),
                couplerId=c['id'],
                edgeId=c['edgeId'],
            )
            self.assertEqual(resolve_run(req, self.chip, self.wire)[3], c)
        for invalid in [
            {'protocol': 'tq_exchange_off'},
            {'protocol': 'tq_exchange_off', 'couplerId': 'C10'},
            {'protocol': 'tq_exchange_off', 'couplerId': 'C11', 'couplerLine': 'override'},
            {
                'protocol': 'tq_exchange_off',
                'couplerId': 'C11',
                'resourceIds': ['Q11', 'Q16'],
                'edgeId': 'Q11-Q16',
            },
            {'protocol': 'sq_t1', 'resourceIds': ['Q11'], 'edgeId': None, 'couplerId': 'C11'},
            {'protocol': 'cz_full', 'couplerId': 'C12'},
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(APIError):
                self.launch(dict(self.request, **invalid))
        with patch.dict(self.wire['routes'], {'Q11': {}}):
            self.assertNotIn('C11', {c['id'] for c in simulation_couplers(self.chip, self.wire)})
        with patch.dict(self.chip, {'source': 'another chip'}):
            self.assertEqual(simulation_couplers(self.chip, self.wire), [])
        self.assertEqual(self.sim.list(), [])
        self.launch(dict(self.request, resourceIds=['Q11', 'Q16'], edgeId='Q11-Q16'))

    def test_coupler_scan_is_one_joint_readout_and_locks_both_endpoints(self):
        offsets = []
        for i, ids in enumerate([['Q11', 'Q12'], ['Q12', 'Q11']]):
            req = dict(
                self.request,
                operationId=f'scan-{i}',
                protocol='tq_exchange_off',
                resourceIds=ids,
                couplerId='C11',
            )
            receipt = self.launch(req)
            self.assertEqual(self.launch(req), receipt)
            (wid,) = receipt['workflowIds']
            for q in ids:
                with self.assertRaises(APIError) as busy:
                    self.launch(dict(self.request, resourceIds=[q], edgeId=None, protocol='sq_t1'))
                self.assertEqual(busy.exception.code, 'TOPOLOGY_BUSY')
            self.sim._replay(wid, example=True)
            wf = self.sim.get(wid)
            self.assertEqual(wf['status'], 'completed')
            self.assertEqual(wf['topologyRun']['couplerId'], 'C11')
            self.assertEqual(wf['topologyRun']['couplerLine'], 'SIM-Z-C11')
            self.assertEqual(wf['resourceIds'], ids)
            (node,) = wf['nodes']
            self.assertEqual((node['procedureId'], node['dependsOn']), ('tq_exchange_off', []))
            data = node['result']
            (trace,) = data['series']
            self.assertIn('SIM-Z-C11', trace['xUnit'])
            self.assertEqual(data['units']['闲置点'], 'Φ₀')
            minimum = min(trace['y'])
            self.assertGreaterEqual(minimum, 0)
            self.assertAlmostEqual(data['metrics']['最小交换强度'], minimum, places=5)
            offsets.append(data['metrics']['闲置点'])
            self.assertAlmostEqual(offsets[-1], trace['x'][trace['y'].index(minimum)], places=5)
        self.assertEqual(*offsets)

    def test_selecting_a_coupler_respects_the_requested_pair_protocol(self):
        for protocol in ['cz_full', 'tq_cz_chevron', 'tq_xeb']:
            request = dict(self.request, operationId='pair-' + protocol, protocol=protocol, couplerId='C11')
            (wid,) = self.launch(request)['workflowIds']
            self.sim._replay(wid, example=True)
            wf = self.sim.get(wid)
            self.assertEqual(wf['status'], 'completed')
            self.assertEqual(wf['topologyRun']['couplerId'], 'C11')
            self.assertEqual(wf['topologyRun']['protocol'], protocol)
            self.assertIn('C11', wf['name'])
            if protocol == 'cz_full':
                self.assertEqual(len(wf['nodes']), 23)
                self.assertNotIn('C11', wf['nodes'][0]['label'])
            else:
                (node,) = wf['nodes']
                self.assertEqual(node['procedureId'], protocol)

    def test_one_off_methods_keep_qubits_and_have_no_dangling_dependencies(self):
        for method in ['tq_xeb', 'tq_cz_chevron', 'sq_t1', 'sq_rabi_amplitude', 'single_full']:
            pair = method.startswith('tq_')
            request = dict(self.request, protocol=method, operationId='test-' + method)
            if not pair:
                request.update(resourceIds=['Q03'], edgeId=None)
            (wid,) = self.launch(request)['workflowIds']
            self.sim._replay(wid, example=True)
            wf = self.sim.get(wid)
            self.assertEqual(wf['status'], 'completed')
            if method == 'single_full':
                self.assertEqual(len(wf['nodes']), 8)
                continue
            (node,) = wf['nodes']
            self.assertEqual(node['procedureId'], method)
            self.assertEqual(node['dependsOn'], [])
            self.assertTrue(node['result']['metrics'])
            if pair:
                self.assertEqual(node['qubits'], 'Q12 / Q11')

    def test_batch_rollback_and_recovery(self):
        request = dict(self.request, protocol='batch_full', resourceIds=['Q00', 'Q15', 'Q19'], edgeId=None)
        action = self.sim.action

        def fail_second(wid, data, **kwargs):
            if self.sim.get(wid, kwargs['_rt'])['resourceIds'] == ['Q15']:
                raise RuntimeError('simulated error')
            return action(wid, data, **kwargs)

        with patch.object(self.sim, 'action', side_effect=fail_second), self.assertRaises(RuntimeError):
            self.launch(request)
        self.assertEqual(self.sim.list(), [])
        self.assertEqual(self.sim.workspace.list_campaigns(), [])
        receipt = self.launch(request)
        self.assertEqual(self.launch(request), receipt)
        (group,) = self.sim.workspace.list_campaigns()
        self.assertEqual(group['id'], receipt['campaignId'])
        self.assertEqual([item['workflowId'] for item in group['children']], receipt['workflowIds'])
        self.assertTrue(all(self.sim.get(wid)['status'] == 'queued' for wid in receipt['workflowIds']))
