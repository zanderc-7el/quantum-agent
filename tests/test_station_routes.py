from contextlib import nullcontext
from types import SimpleNamespace
import unittest

from backend.common import APIError
from backend.station_routes import station_routes
from tests import test_manual_http as http_contract


class StationRoutes(unittest.TestCase):
    def query(self, profile, *, mode='real', binder=lambda w: None):
        workflow = dict(id='wf', mode=mode, machine='八号机', resourceIds=['Q11','Q18'])
        controller = SimpleNamespace(store=SimpleNamespace(connect=nullcontext), get=lambda *_:workflow,
            for_workflow=lambda *_:SimpleNamespace(profile=profile, _assert_adapter_binding=binder))
        return station_routes(controller, 'wf')['routes']

    def test_profiles_and_target_binding(self):
        p = dict(resources={'Q11': {}, 'Q18': {}}, instrument={'xyPhysical':[99,2]},
                 routingByResource={'Q18':{'xyPhysical':[6,1],'adcPhysical':[3,2]}},
                 biasRoutes={'Q18':{'board':2,'channel':7}})
        routes = self.query(p)
        self.assertEqual(routes['Q11'], {})
        self.assertEqual(routes['Q18']['drive'], {'physical':True,'pair':[6,1]})
        self.assertEqual(routes['Q18']['bias']['pair'], [2,7])
        self.assertEqual(self.query(dict(resources={'Q11':{}},instrument={'adc':[14,0]})),
                         {'Q11':{'receive':{'physical':False,'pair':[14,0]}}})
        self.assertEqual(self.query(p,mode='replay'), {})
        def mismatched(_):
            raise APIError('ADAPTER_CHANGED','unavailable',409)
        self.assertEqual(self.query(p,binder=mismatched), {})


class StationRouteHTTP(unittest.TestCase):
    setUp = http_contract.ManualHTTPContracts.setUp
    tearDown = http_contract.ManualHTTPContracts.tearDown
    request = http_contract.ManualHTTPContracts.request

    def test_bound_ports_are_read_only_and_no_instrument_is_opened(self):
        self.adapter.profile['instrument']['xyPhysical'] = [2, 3]
        self.controller.adapter_profile_hash = self.controller._adapter_fingerprint()
        status, workflow = self.request('/api/workflows', {
            'name': 'Station diagram', 'mode': 'real', 'policy': 'strict', 'resourceIds': ['Q11']})
        self.assertLess(status, 300, workflow)
        endpoint = '/api/workflows/' + workflow['id']
        first = self.request(endpoint + '/station-routes')
        self.assertEqual(first[0], 200, first)
        self.assertEqual(first[1]['workflowId'], workflow['id'])
        self.assertEqual(first[1]['routes']['Q11']['drive'], {'pair': [2, 3], 'physical': True})
        self.assertEqual(self.request(endpoint + '/station-routes'), first)
        self.assertEqual(self.request(endpoint)[1]['revision'], workflow['revision'])
        self.assertEqual(self.adapter.calls, [])
