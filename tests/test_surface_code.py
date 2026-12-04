import json
import threading
import unittest
from http.client import HTTPConnection
from types import SimpleNamespace
from unittest.mock import patch

from backend.common import ROOT
from backend.server import Server
from backend.surface_code import calculate, worker_python


class SurfaceCodeRoutesTest(unittest.TestCase):
    def setUp(self):
        self.server = Server(('127.0.0.1', 0), SimpleNamespace(root=ROOT))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.conn = HTTPConnection(*self.server.server_address, timeout=30)

    def tearDown(self):
        self.conn.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_baseline_is_configuration_only_and_calculations_need_session(self):
        with patch('backend.surface_code.subprocess.run') as spawn:
            self.conn.request('GET', '/api/surface-code/baseline')
            response = self.conn.getresponse()
            self.assertEqual(response.status, 200)
            baseline = json.load(response)
            self.assertEqual(set(baseline), {'config'})
            self.assertEqual(baseline['config']['distance'], 3)
            self.assertEqual(len(baseline['config']['noise']), 6)
            self.conn.request('POST', '/api/surface-code/simulate', '{}', {'Content-Type': 'application/json'})
            response = self.conn.getresponse()
            self.assertEqual(response.status, 401)
            self.assertEqual(json.load(response)['error']['code'], 'INVALID_SESSION')
            spawn.assert_not_called()

    def test_unknown_operation_and_malformed_configuration(self):
        headers = {'Content-Type': 'application/json', 'X-Qcal-Token': self.server.session_token}
        for operation, expected in [('unknown', 404), ('layout', 400)]:
            with self.subTest(operation=operation):
                self.conn.request('POST', '/api/surface-code/' + operation, '{}', headers)
                response = self.conn.getresponse()
                self.assertEqual(response.status, expected)
                self.assertIn('message', json.load(response)['error'])

    @unittest.skipUnless(worker_python(ROOT).exists(), 'requires the surface-code Python environment')
    def test_real_zero_noise_worker(self):
        from backend.surface_code import baseline
        no_noise = dict.fromkeys(baseline(ROOT)['config']['noise'], 0)
        result = calculate(ROOT, 'simulate', {'shots': 100, 'noise': no_noise})
        self.assertEqual(result['rate']['shots'], 100)
        self.assertEqual(result['rate']['count'], 0)
        self.assertEqual(result['budget_method'], 'zero_noise_exact')
