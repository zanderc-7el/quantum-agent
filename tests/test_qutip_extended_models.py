import cmath
import math
import unittest

from backend.common import APIError
from backend.qutip_extended_models import calibrate, predict_point, validate_model


def example(method, coordinates, controls=None):
    return {'procedureId':method,'axes':[{'name':'time','unit':'s','values':coordinates}],
            'orderedQubits':['Q11','Q18'] if method.startswith('pair_') else ['Q11'],
            'controls':controls or {'driveHz':5e9}}


class ExtendedModels(unittest.TestCase):
    def test_t1_wait_after_near_ideal_preparation(self):
        lifetime = 20e-6
        coords = [0.,10e-6,20e-6,35e-6]
        plan = example('sq_t1',coords)
        model = validate_model(plan,{'driveGainHzPerAU':100e6,'t1S':lifetime})
        initial = predict_point(plan,model,0.)['p1']
        self.assertGreater(initial,.999)
        for t in coords[1:]:
            actual = predict_point(plan,model,t)['p1']
            self.assertAlmostEqual(actual,initial*math.exp(-t/lifetime),places=6)

    def test_zero_coupling_and_exchange_period(self):
        plan = example('pair_exchange',[0,125e-9,250e-9])
        model = validate_model(plan,{})
        zero = predict_point(plan,model,250e-9)
        self.assertAlmostEqual(zero['p01'],0.)
        self.assertAlmostEqual(zero['p10'],1.)
        coupled = validate_model(plan,{'couplingHz':2e6})
        swapped = predict_point(plan,coupled,125e-9)
        self.assertAlmostEqual(swapped['p01'],1.,places=6)
        self.assertAlmostEqual(swapped['leakage'],0.)

    def test_signed_zz_uses_target_conditional_order(self):
        plan=example('pair_conditional_ramsey',[0.,2e-6])
        for zz in (-42000.,42000.):
            model = validate_model(plan,{'pairDetuningHz':120000.,'zzHz':zz})
            result = predict_point(plan,model,2e-6)
            self.assertAlmostEqual(result['zzHz'],zz,places=5)
            for branch in (0,1):
                expected=.5*(1+math.cos(2*math.pi*(120000.+branch*zz)*2e-6))
                self.assertAlmostEqual(result[f'p1Control{branch}'],expected,delta=2e-6)

    def test_cz_uses_circular_phase_and_leakage(self):
        plan=example('pair_cz',[0.])
        model=validate_model(plan,{'zzHz':1e6,'couplingHz':0})
        result=predict_point(plan,model,[.1,500e-9])
        self.assertAlmostEqual(result['conditionalPhaseErrorRad'],0.,places=5)
        self.assertAlmostEqual(result['leakage'],0.)

    def test_linear_readout_and_spectroscopy(self):
        drive=5e9
        plan=example('ro_resonator_survey',[drive-1e6,drive,drive+1e6])
        model=validate_model(plan,{'linewidthHz':2e6})
        self.assertAlmostEqual(predict_point(plan,model,drive)['responseI'],1.,places=6)
        self.assertAlmostEqual(predict_point(plan,model,drive+1e6)['responseQ'],-.5,places=6)
        spec=example('sq_spectroscopy',[drive-1e6,drive,drive+1e6],{'driveHz':drive,'driveAmplitude':.5,'durationS':1e-6})
        model=validate_model(spec,{'driveGainHzPerAU':1e6})
        line = predict_point(spec,model,drive)
        self.assertAlmostEqual(line['p1'],1.,places=6)
        self.assertAlmostEqual(line['referenceP1'],0.,places=6)

    def test_echo_refocuses_static_detuning_in_weak_detuning_limit(self):
        t = 1e-6
        control={'driveHz':5e9}
        ramsey=example('sq_ramsey',[t],control)
        echo=example('sq_echo',[t],control)
        model=validate_model(ramsey,{'driveGainHzPerAU':100e6,'detuningHz':1e6})
        self.assertGreater(predict_point(ramsey,model,t)['p1'],.997)
        self.assertLess(predict_point(echo,model,t)['p1'],.003)

    def test_complex_cavity_freezes_the_receiver_phase_from_first_only(self):
        center,width = 7e9,1.2e6
        axis = [center-2e6+n*4e6/60 for n in range(61)]
        plan = {**example('ro_resonator_survey',axis),'id':'first','planHash':'frozen'}
        points = []
        for f in axis:
            z = (.03+.04j + (.004-.008j)/(1+2j*(f-center)/width))*cmath.exp(1j*3e-5*(f-axis[0]))
            points.append({'x':f,'i':z.real,'q':z.imag})
        model = calibrate(plan,{'id':'first','points':points,'rawSha256':'first-bytes'}, {})
        self.assertAlmostEqual(model['resonanceHz'],center,delta=5)
        self.assertAlmostEqual(model['linewidthHz'],width,delta=5)
        self.assertAlmostEqual(model['calibrationFit']['receiverPhaseSlopeRadPerHz'],3e-5,places=10)
        prediction = predict_point(plan,model,axis[30])
        self.assertAlmostEqual(prediction['responseI'],points[30]['i'],places=7)
        self.assertAlmostEqual(prediction['responseQ'],points[30]['q'],places=7)

    def test_archive_pair_control_cannot_be_overridden_by_model_fields(self):
        plan=example('pair_exchange',[0,125e-9],{'couplingHz':2e6,'pairDetuningHz':0.})
        model=validate_model(plan,{})
        self.assertEqual(model['couplingHz'],2e6)
        with self.assertRaisesRegex(APIError,'已执行计划锁定'):
            validate_model(plan,{'couplingHz':1e6})

    def test_stiff_cz_point_and_static_dissipation(self):
        from backend.qutip_experiments import grid, methods
        configured = next(m for m in methods() if m['id']=='pair_cz')
        plan = {**configured,'procedureId':'pair_cz'}
        model = validate_model(plan,configured['modelDefaults'])
        value = predict_point(plan,model,grid(plan)[124])
        self.assertTrue(math.isfinite(value['conditionalPhaseErrorRad']))
        self.assertAlmostEqual(sum(value[f'p{i}{j}'] for i in range(3) for j in range(3)),1.)
        decay = example('pair_exchange',[0.,20e-6])
        model = validate_model(decay,{'t1S':20e-6})
        self.assertAlmostEqual(predict_point(decay,model,20e-6)['p10'],math.exp(-1),places=7)
