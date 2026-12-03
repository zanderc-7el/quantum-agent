import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from backend.common import APIError
from backend.qutip_experiments import compare, exploratory_plan
from backend.qutip_pair_sources import observations, plan


class PairArchiveTest(unittest.TestCase):
    def setUp(self):
        self.workspace = TemporaryDirectory()
        self.addCleanup(self.workspace.cleanup)
        self.root = Path(self.workspace.name)
        self.directory = self.root/'data/qutip-pair-archives/test-verify'
        self.directory.mkdir(parents=True)
        self.source = {
            'schema':'qcal-qutip-pair-plan/1', 'procedureId':'pair_exchange','orderedQubits':['A','B'],
            'stage':'verify','chipId':'synthetic','chipVersionId':'v1','workflowId':'wf-demo',
            'attemptId':'a-demo','operationId':'verify-demo','acquiredAt':'2026-12-01T00:00:00+00:00',
            'routeId':'fixture','readoutContext':{'readoutFrequencyHz':7e9,'route':'fixture'},
            'controls':{'couplingHz':1e6,'pairDetuningHz':0},
            'axes':[{'name':'time','unit':'s','values':[0,1e-6,2e-6]}],
        }
        self.calibration = {
            'schema':'qcal-qutip-joint-readout/1','evidence':'synthetic unit test','operationId':'calibration-demo',
            'chipVersionId':'v1','orderedQubits':['A','B'], 'readoutContext':self.source['readoutContext'],
            'validFrom':'2026-11-01T00:00:00Z','validUntil':'2027-01-01T00:00:00Z',
            'stateLabels':['00','01','10','11'],'confusionMatrix':np.eye(4).tolist(),
        }
        self.raw = {'operationId':'verify-demo','points':[
            {'coordinate':0,'captures':[{'capture':0,'counts':[0,10,90,0]},{'capture':1,'counts':[0,30,70,0]}]},
            {'coordinate':2e-6,'captures':[{'capture':0,'counts':[0,90,10,0]}]},
        ]}
        self.save()

    def _write(self, name, body):
        payload = json.dumps(body).encode('utf-8')
        (self.directory/name).write_bytes(payload)
        return hashlib.sha256(payload).hexdigest()

    def save(self):
        self.source['rawSha256'] = self._write('raw.json',self.raw)
        self.source['readoutSha256'] = self._write('joint-readout.json',self.calibration)
        self._write('plan.json',self.source)

    def test_matched_joint_readout_keeps_capture_identity_and_missing_coordinates(self):
        controls = plan(self.root,'pair-archive-test-verify')
        read = observations(self.root,controls)
        comparison = compare(controls,{},[{'p01':.1},{'p01':.9},{'p01':.8}],read)
        self.assertEqual(comparison['metrics']['comparableCount'],2)
        self.assertEqual(comparison['metrics']['missingCount'],1)
        self.assertAlmostEqual(comparison['metrics']['meanBias'],.1)
        self.assertEqual(len(comparison['rows'][0]['captures']),2)
        self.assertIsNone(comparison['rows'][1]['residual'])

    def test_pair_order_and_file_mutation_fail(self):
        self.calibration['orderedQubits'].reverse()
        self.save()
        controls = plan(self.root,'pair-archive-test-verify')
        with self.assertRaisesRegex(APIError,'有序比特'):
            observations(self.root,controls)
        self.calibration['orderedQubits'].reverse()
        self.save()
        controls = plan(self.root,'pair-archive-test-verify')
        self._write('raw.json',{})
        with self.assertRaisesRegex(APIError,'摘要改变'):
            observations(self.root,controls)

    def test_cz_residual_is_wrapped_on_the_exact_2d_coordinate(self):
        controls = exploratory_plan({'procedureId':'pair_cz','orderedQubits':['A','B'],
            'axes':[{'name':'amplitude','unit':'a.u.','values':[0,.2]},
                    {'name':'time','unit':'s','values':[0,1e-8]}]})
        observation = {'points':[{'x':[.2,1e-8],'value':-3.1,'quantity':'conditionalPhaseRad','unit':'rad'}],
                       'quantity':'conditionalPhaseRad','unit':'rad'}
        rows = compare(controls,{},[{'conditionalPhaseRad':3.1}]*4,observation)['rows']
        self.assertEqual(rows[-1]['coordinate'],[.2,1e-8])
        self.assertAlmostEqual(rows[-1]['residual'],2*np.pi-6.2)
        self.assertTrue(all(row['missing'] for row in rows[:3]))
