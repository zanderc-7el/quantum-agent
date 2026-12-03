import json
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from backend.common import APIError, ROOT, dumps
from backend.qutip_publication_runs import PublicationRuns
from backend.server import Server


class PublicationRunTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'qutip.sqlite'
        self.runs = PublicationRuns(ROOT, self.path)
        self.addCleanup(self.runs.close)

    def test_observed_steps_retries_and_completed_record_survive_reopen(self):
        solving, release = Event(), Event()

        def compute(root, curve, emit):
            emit('input', '读取输入', {'样点': 12})
            emit('solver', '数值演化', {'对象': '主方程'})
            solving.set()
            if not release.wait(5):
                raise RuntimeError('test release timeout')
            emit('solver', '数值演化', {'完成点数': 12})
            emit('score', '验证', {'留出点数': 3})
            return {'id': curve, 'comparison': {'engine': 'QuTiP'}}

        body = {'operationId': 'button-click-1'}
        with patch('backend.qutip_publications.publication_calculation_options', return_value={'available': True}), \
                patch('backend.qutip_publications.run_calculation', side_effect=compute) as calls:
            run = self.runs.create('curve-a', body)
            try:
                self.assertTrue(solving.wait(5))
                during = self.runs.latest('curve-a')
                self.assertEqual([s['status'] for s in during['steps']], ['completed', 'running'])
                self.assertIsNone(self.runs.latest('curve-b'))
                self.assertEqual(self.runs.create('curve-a', body)['id'], run['id'])
                with self.assertRaises(APIError) as conflict:
                    self.runs.create('curve-b', body)
                self.assertEqual(conflict.exception.status, 409)
                retry = self.runs.create('curve-a', {'operationId': 'button-click-2'})
                self.assertNotEqual(retry['id'], run['id'])
            finally:
                release.set()
            self.runs.close()
        self.assertEqual(calls.call_count, 2)
        reopened = PublicationRuns(ROOT, self.path)
        self.addCleanup(reopened.close)
        completed = reopened.get(run['id'])
        self.assertEqual(reopened.latest('curve-a')['id'], retry['id'])
        self.assertTrue(all(s['status'] == 'completed' and s['elapsedMs'] >= 0 for s in completed['steps']))
        self.assertEqual(completed['steps'][1]['evidence']['完成点数'], 12)
        self.assertEqual(completed['result']['comparison']['engine'], 'QuTiP')

    def test_failure_or_restart_does_not_publish_prediction(self):
        def fail(root, curve, emit):
            emit('fit', '校准', {})
            raise APIError('FIT', '校准未收敛', 422)
        with patch('backend.qutip_publications.publication_calculation_options', return_value={'available': True}), \
                patch('backend.qutip_publications.run_calculation', side_effect=fail), \
                self.assertLogs('backend.qutip_publication_runs', level='ERROR'):
            run = self.runs.create('invalid-calibration', {'operationId': 'bad-fit'})
            self.runs.close()
        failed = self.runs.get(run['id'])
        self.assertEqual((failed['status'], failed['steps'][0]['status'], failed['error']),
                         ('failed', 'failed', '校准未收敛'))
        self.assertNotIn('result', failed)
        running = dict(id='qpr-orphan', curveId='curve-b', status='running',
                       steps=[{'key': 'solve', 'startedAt': failed['createdAt'], 'status': 'running'}])
        with closing(self.runs.connect()) as db, db:
            db.execute('INSERT INTO publication_runs VALUES (?,?,?,?,?)',
                       (running['id'], 'orphan-click', 'curve-b', 'running', dumps(running)))
        reopened = PublicationRuns(ROOT, self.path)
        self.addCleanup(reopened.close)
        orphan = reopened.latest('curve-b')
        self.assertEqual(orphan['steps'][0]['status'], 'failed')
        self.assertNotIn('elapsedMs', orphan['steps'][0])
        self.assertNotIn('result', orphan)

    def test_http_latest_and_model_eligibility_before_scheduling(self):
        server = Server(('127.0.0.1', 0), SimpleNamespace(root=ROOT))
        server.publication_runs = self.runs
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        base = f'http://127.0.0.1:{server.server_port}/api/science/qutip/publications'
        path = base + '/curves/unavailable/calculations'
        with urlopen(path + '/latest', timeout=5) as response:
            self.assertIsNone(json.load(response)['run'])
        request = Request(path, data=b'{"operationId":"http-only"}', method='POST', headers={
            'Content-Type': 'application/json', 'X-Qcal-Token': server.session_token})
        with patch('backend.qutip_publications.publication_calculation_options',
                   return_value={'available': False, 'reason': '缺少同一物理量的模型'}), \
                self.assertRaises(HTTPError) as unavailable:
            urlopen(request, timeout=5)
        self.assertEqual(unavailable.exception.code, 422)
        self.assertIsNone(self.runs.latest('unavailable'))
