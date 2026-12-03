import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from backend.common import APIError
from backend.qutip_publications import (catalog, detail, measured_detail, measured_grid, _within_trace,
                                       publication_calculation_options, run_calculation)


class PublicationsTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        data = self.root / 'data/published/test'
        data.mkdir(parents=True)
        curve = {'id':'test-data', 'label':'test', 'experiment':'population', 'x_unit':'μs', 'y_unit':'1',
                 'x':[0,1,2,3], 'y':[.1,.3,.8,.9], 'author_simulation':{
                     'x':[1,1.5,2.5], 'y':[.25,.4,.8], 'model':'archive'}}
        data.joinpath('manifest.json').write_text(json.dumps({'sources':[{
            'id':'study','title':'Study','year':2025,'curves':[curve, {**curve, 'id':'only',
             'author_simulation':None}]}]}))

    def test_catalog_is_lightweight(self):
        result = catalog(self.root)
        self.assertEqual(result['counts'], {'sources':1,'numericSources':1,'curves':2,'points':8})
        self.assertNotIn('x',result['sources'][0]['curves'][0])

    def test_author_model_interpolation_preserves_measurements_and_domain(self):
        curve = detail(self.root, 'test-data')
        result = curve['comparison']
        self.assertEqual(curve['x'],[0,1,2,3])
        self.assertEqual(result['simulation'][0],None)
        self.assertEqual(result['residual'][-1],None)
        self.assertAlmostEqual(result['residual'][2],.2)
        self.assertEqual(result['metrics']['count'],2)
        self.assertEqual(result['role'],['published']*4)
        self.assertEqual(result['engine'],'author')
        self.assertNotIn('authorComparison',curve)
        self.assertAlmostEqual(result['metrics']['rmse'],np.sqrt((.05**2+.2**2)/2))

    def test_measurement_only_and_missing(self):
        only = detail(self.root,'only')['comparison']
        self.assertFalse(only['available'])
        self.assertIsNone(only['engine'])
        with self.assertRaises(APIError):
            detail(self.root,'unknown')

    def test_calibration_is_blind_to_holdout_observations(self):
        x = np.linspace(2,22,81)
        for kind, y in (
            ('decay', .17+.8*np.exp(-(x-2)/7)),
            ('damped_cosine', .1+.7*np.cos(1.8*(x-2)-.3)*np.exp(-(x-2)/12)),
            ('rb_decay', .5+.48*.97**x)
        ):
            with self.subTest(kind):
                first = _within_trace(x,y,kind)
                self.assertTrue(first['available'],first.get('reason'))
                self.assertLess(first['metrics']['rmse'],1e-4)
                held = np.array(first['role'])=='holdout'
                second = _within_trace(x, y+held*.1,kind)
                np.testing.assert_array_equal(first['simulation'],second['simulation'])
                self.assertAlmostEqual(second['metrics']['rmse'],.1,places=4)
                self.assertEqual(second['metrics']['count'],int(held.sum()))

    def test_unidentifiable_measurements(self):
        self.assertFalse(_within_trace(np.arange(16),np.ones(16),'decay')['available'])
        self.assertFalse(_within_trace(np.zeros(16),np.arange(16),'decay')['available'])

    def test_acquisition_replay_does_not_read_target_during_fit(self):
        x = np.linspace(0., 4., 41)
        first = .2 + .75*np.exp(-x)
        test = _within_trace(x, first+.02,'decay',first)
        changed = _within_trace(x,first-.09,'decay',first)
        np.testing.assert_array_equal(test['simulation'],changed['simulation'])
        self.assertEqual(set(test['role']),{'repeat'})
        self.assertEqual(test['metrics']['count'],len(x))
        self.assertAlmostEqual(changed['metrics']['meanBias'],-.09,places=5)

    def test_power_duration_grid_has_exact_native_samples(self):
        root = Path(__file__).resolve().parents[1]
        grid = measured_grid(root,'liu26-rabi-power')
        self.assertEqual((len(grid['rows']),len(grid['x'])),(25,116))
        np.testing.assert_allclose([r['coordinate'] for r in grid['rows']], np.arange(7,19.01,.5),
                                   rtol=0, atol=1e-12)
        for row in (grid['rows'][0],grid['rows'][-1]):
            trace = detail(root,row['id'])
            self.assertEqual(trace['x'],grid['x'])
            self.assertEqual(trace['y'],row['y'])
        with self.assertRaises(APIError):
            measured_grid(root, 'missing')

    def test_published_and_local_models_are_independent(self):
        import qutip
        project = Path(__file__).resolve().parents[1]
        source = json.loads((project/'data/published/optical/manifest.json').read_bytes())['sources'][0]
        curve = next(v for v in source['curves'] if v['id']=='arnold-converted-ramsey-mean')
        # Distort only the author's archived fit. The local model must be
        # recomputed from the calibration subset of measured observations.
        curve['author_simulation']['y'] = [0]*len(curve['author_simulation']['y'])
        (self.root/'data/published/test/manifest.json').write_text(
            json.dumps({'sources':[{**source,'curves':[curve]}]}),encoding='utf-8')
        with patch.object(qutip,'mesolve',wraps=qutip.mesolve) as solver:
            changed = detail(self.root,curve['id'])
        solver.assert_called_once()
        original = detail(project,curve['id'])
        local = changed['comparison']
        author = changed['authorComparison']
        self.assertEqual(local['engine'],'QuTiP')
        self.assertEqual(local['simulation'],original['comparison']['simulation'])
        self.assertEqual(author['engine'],'author')
        self.assertNotEqual(author['simulation'],original['authorComparison']['simulation'])
        self.assertEqual(author['metrics']['count'],len(curve['x']))
        self.assertEqual(local['metrics']['count'],local['role'].count('holdout'))
        self.assertEqual(changed['observableKey'],'detected_excited_probability')
        np.testing.assert_allclose(np.array(curve['y'])-local['simulation'],local['residual'])
        np.testing.assert_allclose(np.array(curve['y'])-author['simulation'],author['residual'])

    def test_offline_author_comparison_survives_missing_local_solver(self):
        project = Path(__file__).resolve().parents[1]
        source = json.loads((project/'data/published/optical/manifest.json').read_bytes())['sources'][0]
        (self.root/'data/published/test/manifest.json').write_text(json.dumps({'sources':[source]}))
        with patch('backend.qutip_publications._within_trace',side_effect=ModuleNotFoundError):
            result = detail(self.root,'arnold-mw-t1-mean')
        self.assertTrue(result['comparison']['available'])
        self.assertEqual(result['comparison']['engine'],'author')
        self.assertTrue(result['localModelIssue'])
        self.assertNotIn('authorComparison',result)

    def test_analytic_rb_is_not_labelled_as_qutip(self):
        project = Path(__file__).resolve().parents[1]
        rb = detail(project,'xiong-rb-241023083034-0')
        self.assertEqual(rb['comparison']['engine'],'RB model')
        self.assertIsNone(rb['observableKey'])

    def test_explicit_ramsey_run_solves_again_after_loading_cached_graph(self):
        import qutip
        project = Path(__file__).resolve().parents[1]
        curve_id = 'gunyho-bolometer-characterization-timetrace-74-0'
        cached = detail(project,curve_id)
        self.assertEqual((cached['experiment'],cached['y_unit']),('ramsey','V'))
        steps = {}
        def capture(key, label, evidence):
            steps.setdefault(key, {}).update(evidence)
        with patch.object(qutip, 'mesolve', wraps=qutip.mesolve) as solver:
            self.assertTrue(publication_calculation_options(project, curve_id)['available'])
            solver.assert_not_called()
            fresh = run_calculation(project, curve_id, capture)
            solver.assert_called_once()
            rerun = run_calculation(project, curve_id, capture)
            self.assertEqual(solver.call_count,2)
        self.assertEqual(list(steps), ['input','calibration','model','solve','score'])
        self.assertIn('⟨σx⟩',steps['model']['观测量映射'])
        self.assertEqual(steps['solve']['返回坐标数'],100)
        self.assertIn('V',steps['score']['RMSE'])
        summary = fresh['calculationSummary']
        self.assertEqual((summary['calibrationCount'],summary['validationCount']),(75,25))
        self.assertEqual(summary['version'],qutip.__version__)
        evolution = summary['evolution']
        self.assertEqual(evolution['x'],cached['x'])
        sx,sy = evolution['series']
        self.assertAlmostEqual(sx['y'][0],1)
        self.assertAlmostEqual(sy['y'][0],0)
        self.assertEqual(len(sx['y']),len(evolution['x']))
        self.assertEqual(summary['solver'],'qutip.mesolve')
        self.assertGreater(summary['elapsedMs'],0)
        self.assertEqual(rerun['comparison'],cached['comparison'])
        self.assertEqual(fresh['comparison'],cached['comparison'])

    def test_longitudinal_trajectory_preserves_both_ends_of_original_coordinates(self):
        x = np.linspace(3.,12.,411)
        y = .2 + .7*np.exp(-(x-3)/2.5)
        response = _within_trace(x,y,'decay',emit=lambda *_:None,axis_label='延迟',axis_unit='µs',readout_unit='V')
        trajectory = response['solverRun']['evolution']
        self.assertTrue(trajectory['sampled'])
        self.assertEqual(trajectory['fullPointCount'],411)
        self.assertEqual(len(trajectory['x']),200)
        self.assertEqual([trajectory['x'][0],trajectory['x'][-1]], [3.,12.])
        self.assertEqual(trajectory['series'][0]['label'],'P₁')
        np.testing.assert_allclose(trajectory['series'][0]['y'],np.exp(-(np.array(trajectory['x'])-3)/2.5),atol=1e-6)
        self.assertEqual(len(response['simulation']),411)

    def test_viewing_has_no_calculation_and_device_scope_uses_matching_archive(self):
        project = Path(__file__).resolve().parents[1]
        with patch('backend.qutip_publications._within_trace',side_effect=AssertionError('unexpected solve')), \
             patch('backend.qutip_publications._score',side_effect=AssertionError('unexpected author interpolation')):
            row = measured_detail(project,'arnold-converted-ramsey-mean')
            self.assertEqual(row['phase'],'measured')
            self.assertEqual(row['comparison']['simulation'],[])
            self.assertNotIn('authorComparison',row)
            self.assertNotIn('author_simulation',row)
            self.assertEqual(row['calculation']['device']['scope'],'same_method')
            self.assertEqual([s['id'] for s in row['calculation']['device']['sources']], ['q11-ramsey-measure','q11-ramsey-verify'])
            curve_id = 'singh-20240921-021711-742-85c5bd-y0'
            row = measured_detail(project,curve_id)
            self.assertEqual(len(row['x']),101)
            self.assertEqual(row['calculation']['device']['scope'],'reference_only')
            self.assertIn('TMON6',row['calculation']['reason'])
            with self.assertRaises(APIError):
                run_calculation(project,curve_id,lambda *_:None)

    def test_repeat_and_inapplicable_paper_do_not_claim_a_solver_result(self):
        import qutip
        project = Path(__file__).resolve().parents[1]
        actual = run_calculation(project, 'arnold-converted-ramsey-w2', lambda *_: None)
        summary = actual['calculationSummary']
        self.assertEqual(summary['calibrationCurveId'],actual['calibration_curve_id'])
        self.assertEqual(summary['validationCount'],len(actual['x']))
        with patch.object(qutip,'mesolve',side_effect=AssertionError('unexpected solve')):
            for root, curve_id in [(self.root,'test-data'),(self.root,'only'),(project,'xiong-rb-241023083034-0')]:
                options = publication_calculation_options(root, curve_id)
                self.assertFalse(options['available'])
                with self.assertRaises(APIError) as err:
                    run_calculation(root,curve_id,lambda *_: self.fail('unexpected stage'))
                self.assertEqual(err.exception.status,422)
            with self.assertRaises(APIError) as err:
                publication_calculation_options(project,'nonexistent')
            self.assertEqual(err.exception.status,404)

    def test_run_error_never_passes_off_author_fit_as_fresh_prediction(self):
        import qutip
        project = Path(__file__).resolve().parents[1]
        with patch.object(qutip,'mesolve',side_effect=RuntimeError('solver failed')):
            steps = []
            with self.assertRaisesRegex(RuntimeError,'solver failed'):
                run_calculation(project,'arnold-converted-ramsey-mean',lambda key,*args:steps.append(key))
        self.assertEqual(steps[-1],'solve')
        self.assertNotIn('score',steps)
