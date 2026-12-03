import unittest
from unittest.mock import patch

from backend.common import ROOT
from backend import qutip_extended_sources as extended, qutip_sources as sources


@unittest.skipUnless((ROOT.parent / sources.DELIVERY).exists(), 'Q11 交付归档未安装')
class ArchivedSingleQubitPlans(unittest.TestCase):
    def test_cavity_uses_the_actual_readout_axis_and_locks_controls_before_observation(self):
        key = 'q11-cavity-verify'
        with patch.object(extended, '_read', wraps=extended._read) as read:
            plan = sources.plan(ROOT, key)
        self.assertEqual([call.args[2] for call in read.call_args_list], ['plan.json', 'compiled_plan.json'])
        self.assertEqual(plan['procedureId'], 'ro_resonator_survey')
        axis, = plan['axes']
        self.assertEqual(axis['unit'], 'Hz')
        self.assertEqual(len(axis['values']), 61)
        for value, segments in zip(axis['values'], plan['controls']['segmentsByPoint'], strict=True):
            self.assertTrue(all(s['frequencyHz'] == value for s in segments if s['channel'] == 'Read in'))
        measured = sources.observations(ROOT, key, plan)
        self.assertEqual([r['x'] for r in measured['points']], axis['values'])
        self.assertEqual(measured['unit'], 'a.u.')

    def test_spectroscopy_keeps_off_and_on_at_each_original_frequency(self):
        key = 'q11-spectroscopy-verify'
        plan = sources.plan(ROOT, key)
        controls = plan['controls']
        self.assertEqual(len(controls['nativeCoordinates']), 82)
        observed = sources.observations(ROOT, key, plan)
        for i, point in enumerate(observed['points']):
            primary, reference = point, point['reference']
            value = plan['axes'][0]['values'][i]
            self.assertEqual(primary['x'], value)
            self.assertEqual(reference['x'], value)
            self.assertNotEqual(primary['captures'][0]['archiveRow'], reference['captures'][0]['archiveRow'])
            on = [s for s in controls['segmentsByPoint'][i] if s['channel'] == 'XY']
            off = [s for s in controls['referenceSegmentsByPoint'][i] if s['channel'] == 'XY']
            self.assertGreater(on[0]['amplitude'], 0)
            self.assertEqual(off[0]['amplitude'], 0)
            self.assertEqual(on[0]['frequencyHz'], value)


@unittest.skipUnless((ROOT.parent / 'quantum-control-platform/data/runs/arclight_operations').exists(),
                     '八号机本地时间域归档未安装')
class ArchivedTimeDomainPlans(unittest.TestCase):
    def test_replay_preserves_real_pulse_widths_waits_and_analysis_phase(self):
        labels = [('rabi-time',61),('t1',61),('ramsey',41),('echo',41)]
        for name, count in labels:
            with self.subTest(name=name):
                source_id = 'q11-'+name
                measure = sources.plan(ROOT, source_id+'-measure')
                plan = sources.plan(ROOT, source_id+'-verify')
                sources.validate_pair(measure, plan)
                obs = sources.observations(ROOT, plan['id'], plan)
                x = plan['axes'][0]['values']
                self.assertEqual(len(x), count)
                self.assertEqual([point['x'] for point in obs['points']], x)
                self.assertEqual(plan['axes'][0]['unit'], 's')
                for time, sequence in zip(x, plan['controls']['segmentsByPoint'], strict=True):
                    waits = [v['durationS'] for v in sequence if v['channel'] == 'Wait']
                    pulses = [v for v in sequence if v['channel'] == 'XY']
                    if name == 'rabi-time':
                        self.assertEqual(pulses[0]['envelopeDurationS'], time)
                    else:
                        self.assertAlmostEqual(sum(waits), time)
                    if name in ('ramsey', 'echo') and time > 0:
                        self.assertNotEqual(pulses[-1]['phaseRad'], pulses[0]['phaseRad'])
