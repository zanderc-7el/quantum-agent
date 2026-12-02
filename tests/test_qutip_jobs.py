"""Keep real Q11 replay, sealing and restart behavior under regression test."""

import csv
from io import StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from backend.common import APIError, ROOT
from backend import qutip_models, qutip_sources
from backend.qutip_jobs import QutipJobs, engine_version, TERMINAL
from backend.qutip_report import export


@unittest.skipUnless(engine_version() and qutip_sources._archive(ROOT).is_dir(),
                     '安装 QuTiP 和 Q11 交付归档后运行实测回放测试')
class DurableQ11Comparison(unittest.TestCase):
    first_id = qutip_sources.PREFIX + 'measure'
    target_id = qutip_sources.PREFIX + 'verify'

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / 'test-qutip.sqlite'
        self.jobs = self._service()

    def _service(self):
        service = QutipJobs(ROOT, store_path=self.db)
        self.addCleanup(self._close, service)
        return service

    @staticmethod
    def _close(service):
        if service.worker.is_alive():
            service.close()
            service.worker.join(5)

    def submit(self, operation, **changes):
        body = dict(operationId=operation, calibrationId=self.first_id, targetId=self.target_id,
                    seed=19, model={})
        return self.jobs.create({**body, **changes})

    def wait(self, job_id, states=TERMINAL, service=None):
        service = service or self.jobs
        end = monotonic() + 20
        while monotonic() < end:
            current = service.get(job_id)
            if current['status'] in states:
                return current
            sleep(.03)
        self.fail(f"{job_id} did not enter {states}. Current status: {current['status']}")

    def test_real_q11_data_exports_and_persists_filters_after_reopen(self):
        first = self.submit('real-q11')
        self.assertEqual(self.submit('real-q11')['id'], first['id'])
        with self.assertRaises(APIError) as collision:
            self.submit('real-q11', seed=20)
        self.assertEqual(collision.exception.code, 'QUTIP_OPERATION_CONFLICT')
        completed = self.wait(first['id'])
        self.assertEqual('completed', completed['status'], completed.get('error'))
        self.assertEqual((completed['completed'], completed['total']), (41, 41))
        entry, = self.jobs.list()['jobs']
        self.assertEqual((entry['mode'], entry['procedureId'], entry['orderedQubits']),
                         ('comparison', 'sq_rabi_amplitude', ['Q11']))
        comp = completed['comparison']
        metrics = comp['metrics']
        self.assertLess(abs(metrics['predictedPeriod'] - .345), .015)
        self.assertLess(abs(metrics['measuredPeriod'] - .338), .015)
        self.assertAlmostEqual(metrics['periodBias'], metrics['measuredPeriod'] - metrics['predictedPeriod'])
        self.assertEqual(metrics['comparableCount'], 0)
        self.assertIsNone(metrics['rmse'])
        self.assertTrue(all(row['residual'] is None for row in comp['rows']))
        self.assertTrue(all(len(row['captures']) == 2 for row in comp['rows']))
        self.assertTrue(all(card['evidence'] and card['nextStep'] for card in comp['diagnostics']))
        self.assertIn('两态标定', comp['reason'])
        updated = self.jobs.action(first['id'], 'mask', {'coordinate': .02, 'reason': '复核采集块'})
        self.assertEqual(updated['comparison']['metrics']['excludedCount'], 1)
        self.assertEqual(updated['comparison']['rows'][0]['exclusionReason'], '复核采集块')
        self.assertEqual(updated['predictionHash'], completed['predictionHash'])

        self._close(self.jobs)
        self.jobs = self._service()
        reopened = self.jobs.get(first['id'])
        self.assertEqual(reopened['mask'], {'0.02': '复核采集块'})
        restored = self.jobs.action(first['id'], 'mask', {'coordinate': .02, 'reason': None})
        self.assertEqual(restored['mask'], {})
        self.assertEqual(restored['comparison'], completed['comparison'])
        html, _, _ = export(restored, ['html'])
        self.assertIn('QuTiP 仿真实测对照', html.decode())
        self.assertIn(restored['predictionHash'], html.decode())
        self.assertIn(restored['targetSource']['operationId'], html.decode())
        csv_bytes, _, _ = export(restored, ['csv'])
        rows = list(csv.DictReader(StringIO(csv_bytes.decode('utf-8-sig'))))
        self.assertEqual(len(rows), 41)
        self.assertEqual(rows[0]['coordinate'], '0.02')
        self.assertEqual(rows[0]['residual'], '')
        data, _, _ = export(restored, ['json'])
        self.assertEqual(json.loads(data)['comparison'], completed['comparison'])

    def test_verification_read_occurs_after_prediction_and_only_changes_period_residual(self):
        real_read = qutip_sources.observations
        reads = []
        jobs = self.jobs
        changed = False

        def record_read(root, source_id, snapshot):
            reads.append(source_id)
            raw = real_read(root, source_id, snapshot)
            if source_id != self.target_id:
                return raw
            lookup = jobs.list()
            operation = next(entry for entry in lookup['jobs'] if entry['status'] == 'running')
            sealed = jobs.get(operation['id'])
            self.assertEqual(len(sealed['predictions']), 41)
            self.assertIsNotNone(sealed['predictionHash'])
            self.assertGreaterEqual(sealed['predictionFrozenAt'], sealed['createdAt'])
            if changed:
                # Change the test copy after loading and checking the official source.
                for point in raw['points']:
                    value = .003 * math.cos(2 * math.pi * point['x'] / .27)
                    point.update(i=value, q=-value)
                    for capture in point['captures']:
                        for block in capture['blocks']:
                            block.update(i=value, q=-value)
            return raw

        with patch.object(qutip_sources, 'observations', side_effect=record_read):
            original = self.wait(self.submit('holdout-original')['id'])
            changed = True
            adjusted = self.wait(self.submit('holdout-test-copy')['id'])
        self.assertEqual(reads, [self.first_id, self.target_id] * 2)
        for key in ('modelHash', 'planHash', 'predictionHash', 'predictions'):
            self.assertEqual(original[key], adjusted[key], key)
        self.assertEqual(adjusted['status'], 'completed', adjusted.get('error'))
        self.assertAlmostEqual(adjusted['comparison']['metrics']['measuredPeriod'], .27, places=4)
        self.assertGreater(abs(adjusted['comparison']['metrics']['periodBias']
                               - original['comparison']['metrics']['periodBias']), .03)

    def test_cancel_and_restart_never_replace_the_frozen_inputs(self):
        real_predict = qutip_models.predict_point
        blocked = Event()
        release = Event()
        blocked_once = False

        def predict(plan, model, coordinate):
            nonlocal blocked_once
            if coordinate == .044 and not blocked_once:
                blocked_once = True
                blocked.set()
                if not release.wait(10):
                    raise TimeoutError('test did not release solver')
            return real_predict(plan, model, coordinate)

        with patch.object(qutip_models, 'predict_point', side_effect=predict):
            try:
                initial = self.submit('cancel-and-retry')
                self.assertTrue(blocked.wait(10))
                cancelled = self.jobs.action(initial['id'], 'cancel')
                self.assertEqual(cancelled['status'], 'cancelled')
                self.assertEqual(cancelled['completed'], 1)
                self.assertEqual(len(cancelled['predictions']), 1)
                with self.assertRaises(APIError):
                    export(cancelled, ['html'])
                requeued = self.jobs.action(initial['id'], 'retry')
                self.assertEqual((requeued['generation'], requeued['completed']), (1, 0))
                self.jobs.close()
                release.set()
                self.jobs.worker.join(5)
                self.assertFalse(self.jobs.worker.is_alive())
                self.jobs = self._service()
                reopened = self.jobs.get(initial['id'])
                self.assertEqual(reopened['status'], 'interrupted')
                self.assertEqual(reopened['completed'], 0)
                self.assertEqual(reopened['planHash'], initial['planHash'])
                self.assertEqual(reopened['targetSource'], initial['targetSource'])
                self.assertEqual(reopened['calibrationSource'], initial['calibrationSource'])
                self.jobs.action(initial['id'], 'retry')
                completed = self.wait(initial['id'])
                self.assertEqual(completed['status'], 'completed', completed.get('error'))
                self.assertEqual((completed['generation'], completed['completed']), (2, 41))
                self.assertEqual(len(self.jobs.list()['jobs']), 1)
            finally:
                release.set()

    def test_failure_of_evidence_digest_retains_registered_prediction(self):
        real_read = qutip_sources.observations

        def damaged(root, source_id, plan):
            if source_id == self.target_id:
                raise APIError('QUTIP_EVIDENCE_CHANGED', '证据摘要改变', 409)
            return real_read(root, source_id, plan)

        with patch.object(qutip_sources, 'observations', side_effect=damaged):
            job = self.wait(self.submit('fail-target-evidence')['id'])
        self.assertEqual(job['status'], 'failed')
        self.assertEqual(job['errorCode'], 'QUTIP_EVIDENCE_CHANGED')
        self.assertEqual(job['completed'], 41)
        self.assertTrue(job['predictionHash'])
        self.assertIsNone(job['comparison'])
        self.jobs.action(job['id'], 'retry')
        recovered = self.wait(job['id'])
        self.assertEqual(recovered['status'], 'completed')
        self.assertEqual(recovered['predictionHash'], job['predictionHash'])


class ComparisonArithmetic(unittest.TestCase):
    def test_prd_fixture_residual_sign_denominator_and_rmse(self):
        residuals = [actual - predicted for actual, predicted in zip([1, 3], [1, 1], strict=True)]
        self.assertEqual(residuals, [0, 2])
        self.assertEqual(qutip_models.residual_statistics(residuals), (1., math.sqrt(2)))


@unittest.skipUnless(engine_version() and (ROOT.parent / qutip_sources.DELIVERY).is_dir()
                     and (ROOT.parent / 'quantum-control-platform/data/runs/arclight_operations').is_dir(),
                     '安装 QuTiP、交付归档及八号机本地归档后运行六种单比特回放')
class DurableSingleQubitComparisons(unittest.TestCase):
    def test_each_real_archive_pairs_a_sealed_calibration_and_holdout(self):
        # Each metric is a comparable feature in shared physical units. The raw
        # readout lacks a matching held-out calibration for pointwise scoring.
        protocols = [
            ('cavity', 61, 'predictedResonanceHz', 'measuredResonanceHz'),
            ('spectroscopy', 41, 'predictedResonanceHz', 'measuredResonanceHz'),
            ('rabi-time', 61, 'predictedPeriodS', 'measuredPeriodS'),
            ('t1', 61, 'predictedT1S', 'measuredT1S'),
            ('ramsey', 41, 'predictedT2S', 'measuredT2S'),
            ('echo', 41, 'predictedT2S', 'measuredT2S'),
        ]
        with TemporaryDirectory() as directory:
            service = QutipJobs(ROOT, store_path=Path(directory) / 'test-qutip.sqlite')
            try:
                for key, count, predicted, measured in protocols:
                    with self.subTest(protocol=key):
                        job = service.create(dict(operationId=key, model={}, seed=1,
                                                  calibrationId=f'q11-{key}-measure', targetId=f'q11-{key}-verify'))
                        end = monotonic() + 20
                        while job['status'] not in TERMINAL and monotonic() < end:
                            sleep(.05)
                            job = service.get(job['id'])
                        self.assertEqual(job['status'], 'completed', job.get('error'))
                        self.assertEqual(job['completed'], count)
                        self.assertTrue(job['predictionHash'])
                        self.assertNotEqual(job['calibrationSource']['operationId'], job['targetSource']['operationId'])
                        metrics = job['comparison']['metrics']
                        self.assertGreater(metrics[predicted], 0)
                        self.assertGreater(metrics[measured], 0)
                        self.assertEqual(metrics['plannedCount'], count)
                        self.assertEqual(metrics['comparableCount'], 0)
                        self.assertIsNone(metrics['rmse'])
            finally:
                service.close()
                service.worker.join(5)
