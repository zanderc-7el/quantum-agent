import math
import unittest

from backend.common import APIError
from backend.qutip_models import calibrate, model_options, predict_point, residual_statistics, result_metrics
from backend.science_comparison import calibration_template, import_calibration


class QutipRabi(unittest.TestCase):
    axis = [n*.025 for n in range(41)]
    controls = {'durationS':330.5e-9, 'shape':'DC', 'bufferS':2e-9, 'repeats':5,
                'pulseStartsS':[n*332.5e-9 for n in range(5)], 'phaseRad':0.,
                'driveHz':4.859e9, 'controlReadoutGapS':300e-9, 'captures':2}
    plan = {'id':'first','planHash':'p1','controls':controls,'operationId':'first-op',
            'axes':[{'name':'drive_amplitude','unit':'a.u.','values':axis}]}

    def observation(self, source_id, period):
        points = []
        for amp in self.axis:
            captures = []
            for cap in (0,1):
                signal = 0.5*(1-math.cos(2*math.pi*amp/period))
                captures.append({'capture':cap,'baseIndex':len(points),'blocks':[
                    {'block':0,'i':signal,'q':-signal,'shots':2000},
                    {'block':1,'i':signal,'q':-signal,'shots':2000},
                ]})
            points.append({'x':amp,'i':signal,'q':-signal,'captures':captures})
        return {'id':source_id,'points':points,'rawSha256':source_id+'-hash'}

    def test_qutip_nominal_rotation(self):
        model = calibrate(self.plan,self.observation('first',.35),{})
        for amp in (0.,.175,.35,.6):
            self.assertAlmostEqual(predict_point(self.plan,model,amp),math.sin(math.pi*amp/.35)**2,places=5)
        self.assertEqual(model['calibrationOperationId'],'first-op')

    def test_holdout_never_changes_prediction_or_fabricates_absolute_iq(self):
        target = {**self.plan,'id':'second','planHash':'p2','operationId':'second-op'}
        model = calibrate(self.plan,self.observation('first',.35),{})
        predictions = [predict_point(target,model,coordinate) for coordinate in self.axis]
        original = result_metrics(target,model,predictions,self.observation('second',.31))
        mutated = result_metrics(target,model,predictions,self.observation('second',.33))
        self.assertEqual(original['metrics']['predictedPeriod'],mutated['metrics']['predictedPeriod'])
        self.assertAlmostEqual(original['metrics']['periodBias'],-.04,places=5)
        self.assertAlmostEqual(mutated['metrics']['periodBias'],-.02,places=5)
        self.assertIsNone(original['metrics']['rmse'])
        self.assertTrue(all(r['residual'] is None for r in original['rows']))

    def test_readout_context_and_mask(self):
        context = {'projection':{'direction':[1.,0.],'origin':[0.,0.]}, 'unit':'a.u.', 'resourceId':'Q11'}
        acquired_at = '2026-11-29T00:00:00+00:00'
        valid = calibration_template(context)
        valid['source'].update(document='reference states',origin='independent measurement',
                               measuredAt='2026-11-28T23:00:00+00:00',validFrom='2026-11-28T00:00:00+00:00',
                               validUntil='2026-11-30T00:00:00+00:00')
        valid['statePreparation']['evidence']='independent reference pulses'
        valid['response'].update(groundResponse=0.,excitedResponse=1.)
        import json
        inputs = {'fileName':'readout.json','documentText':json.dumps(valid)}
        qualified = {'input':inputs,'result':import_calibration(inputs,context,acquired_at)}
        target = {**self.plan,'id':'second','readoutCalibrationContext':context,'acquiredAt':acquired_at}
        model = calibrate(self.plan,self.observation('first',.35),{})
        values = [math.sin(math.pi*amp/.35)**2 for amp in self.axis]
        comparison = result_metrics(target,model,values,self.observation('second',.35),readout=qualified,mask={0.:'fixture mask'})
        self.assertEqual(comparison['metrics']['comparableCount'],40)
        self.assertAlmostEqual(comparison['metrics']['rmse'],0.)
        self.assertIsNone(comparison['rows'][0]['residual'])
        changed = {**target,'acquiredAt':'2026-12-01T00:00:00+00:00'}
        failed_gate = result_metrics(changed,model,values,self.observation('second',.35),readout=qualified)
        self.assertIsNone(failed_gate['metrics']['rmse'])
        self.assertIn('有效时间',failed_gate['reason'])

    def test_residual_and_model_bounds(self):
        self.assertEqual(residual_statistics([0,2]),(1.,math.sqrt(2)))
        self.assertEqual(residual_statistics([]),(None,None))
        with self.assertRaises(APIError):
            model_options({'levels':3})
        with self.assertRaises(APIError):
            model_options({'rtol':None})
