import tempfile
from pathlib import Path
import unittest
from backend.common import APIError, dumps
from tests.test_controller import make_fixture


class ScientificConfigurationContracts(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.c,_=make_fixture(Path(self.temp.name));self.addCleanup(self.c.close)
        self.chips=self.c.workspace.chips

    def test_topology_rejects_unknown_endpoints_and_requires_sources(self):
        base={'operationId':'bad','name':'chip','qubits':[{'id':'Q11'}],
              'topology':{'nodes':[{'resourceId':'Q11','x':0,'y':0}],
                          'edges':[{'id':'e','from':'Q11','to':'Q18','kind':'coupling','confirmation':'confirmed','source':'p3'}]}}
        with self.assertRaises(APIError):self.chips.save_chip(base)
        base['topology']['edges']=[]
        good=self.chips.save_chip({**base,'operationId':'good'})
        self.assertEqual(good['topology']['edges'],[])

    def coupling_chip(self, *edges):
        ids = ['Q2', 'Q3', 'Q4']
        return {'operationId': 'chip', 'name': 'chip', 'qubits': [{'id': q} for q in ids],
                'topology': {'nodes': [{'resourceId': q, 'x': i, 'y': 0} for i, q in enumerate(ids)],
                             'edges': [{'id': 'edge-' + str(i), 'from': ids[i], 'to': ids[i + 1],
                                        'kind': 'coupling', 'confirmation': 'confirmed',
                                        'source': 'design p3', **e} for i, e in enumerate(edges)]}}

    def test_only_explicit_coupler_identity_survives_save_and_publish(self):
        chip = self.coupling_chip({'couplerId': 'C23'}, {'id': 'C34'})
        draft = self.chips.save_chip(chip)
        version = self.chips.publish_chip(draft['id'], {'operationId': 'publish', 'expectedRevision': 1})
        draft['topology']['edges'][0].update(couplerId='adjusted', confirmation='pending')
        updated = self.chips.save_chip({**draft, 'operationId': 'edit', 'expectedRevision': 1})
        self.assertEqual(updated['topology'], draft['topology'])
        self.assertEqual(self.chips.get_chip(version['id'])['topology'], chip['topology'])
        self.assertNotIn('couplerId', version['topology']['edges'][1])

    def test_coupler_identity_must_be_unambiguous_and_belong_to_a_coupling(self):
        for edge in [{'couplerId': v} for v in (None, '', ' ', 12, [], ' C23', 'C23\nX', 'C'*129, 'Q4', 'C34')] + [
            {'couplerId': 'C23', 'kind': 'readout'}, {'couplerId': 'C23', 'source': ''}]:
            with self.subTest(edge=edge):
                with self.assertRaises(APIError) as result:
                    self.chips.save_chip(self.coupling_chip(edge, {'couplerId': 'C34'}))
                self.assertEqual(result.exception.code, 'SCIENCE_CONFIGURATION_INVALID')

    def test_publication_rechecks_coupler_ids_on_legacy_drafts(self):
        draft = self.chips.save_chip(self.coupling_chip({}))
        draft['topology']['edges'][0].update(kind='flux', couplerId='C23')
        with self.chips.store.transaction() as rt:
            rt.db.execute('UPDATE config_entities SET payload=? WHERE id=?', (dumps(draft), draft['id']))
        with self.assertRaises(APIError):
            self.chips.publish_chip(draft['id'], {'operationId': 'publish', 'expectedRevision': 1})
        self.assertEqual(self.chips.get_chip(draft['id'])['versions'], [])

    def test_signal_path_requires_actual_component_identity_and_finite_units(self):
        path={'id':'xy','label':'XY','direction':'output','confirmation':'pending','source':'operator',
              'components':[{'id':'att','type':'attenuator','label':'attenuator','attenuationDb':1000}]}
        with self.assertRaises(APIError):self.chips.save_deployment({'operationId':'badpath','name':'test','signalPaths':[path]})
        path['components'][0]['attenuationDb']=20
        good=self.chips.save_deployment({'operationId':'path','name':'test','signalPaths':[path]})
        self.assertEqual(good['signalPaths'][0]['components'][0]['attenuationDb'],20)


if __name__=='__main__':unittest.main()
