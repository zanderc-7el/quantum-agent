import hashlib
import json
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from backend import qutip_archive_overlays as overlays
from backend import qutip_sources
from backend.common import ROOT
from backend.server import Server


class ArchiveOverlaysTest(unittest.TestCase):
    def test_missing_shots_and_raw_i_are_preserved(self):
        plan = {'id': 'sample', 'label': 'sample', 'procedureId': 'sq_t1', 'quantity': 'iq_mean',
                'unit': 'a.u.', 'axes': [{'name': 'delay_s', 'unit': 's', 'label': '等待时长',
                                         'values': [0, 50e-6]}],
                'stage': 'measure', 'planHash': 'plan', 'acquiredAt': 'time', 'source': 'archive',
                'operationId': 'op', 'orderedQubits': ['Q1'], 'chipId': 'chip'}
        data = {'rawSha256': 'raw', 'points': [{'x': 0, 'i': -0.02, 'q': .3},
                                               {'x': 50e-6, 'i': None, 'q': None}]}
        with patch.object(qutip_sources, 'plan', return_value=plan), \
                patch.object(qutip_sources, 'observations', return_value=data):
            item = overlays.detail(ROOT, 'sample')
        self.assertEqual((item['experiment'], item['observableKey']), ('t1', 'adc_i'))
        self.assertEqual(item['y'], [-0.02, None])
        self.assertEqual(item['x'], [0, 50e-6])
        self.assertEqual((item['planHash'], item['rawSha256']), ('plan', 'raw'))

    def test_archive_routes_and_real_readout(self):
        server = Server(('127.0.0.1', 0), SimpleNamespace(root=ROOT))
        self.addCleanup(server.server_close)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        base = f'http://127.0.0.1:{server.server_port}/api/science/qutip/overlays'
        with urlopen(base, timeout=30) as response:
            index = json.load(response)['items']
        with self.assertRaises(HTTPError) as missing:
            urlopen(base + '/missing-archive', timeout=5)
        self.assertEqual(missing.exception.code, 404)
        chosen = next((entry for entry in index if entry['id'] == 'q11-ramsey-verify'), None)
        if not chosen:
            self.skipTest('Q11 Ramsey 复测原始归档未安装')
        self.assertNotIn('y', chosen)
        with urlopen(base + '/' + chosen['id'], timeout=30) as response:
            item = json.load(response)
        self.assertEqual({k: item[k] for k in chosen}, chosen)
        native = qutip_sources.plan(ROOT, chosen['id'])
        measured = qutip_sources.observations(ROOT, chosen['id'], native)
        self.assertEqual(item['y'], [point['i'] for point in measured['points']])
        self.assertEqual(item['x'], native['axes'][0]['values'])
        self.assertEqual(item['rawSha256'], measured['rawSha256'])
        self.assertEqual(len(bytes.fromhex(item['planHash'])), hashlib.sha256().digest_size)
        self.assertEqual((item['experiment'], item['x_unit'], item['y_unit']), ('ramsey', 's', 'a.u.'))
