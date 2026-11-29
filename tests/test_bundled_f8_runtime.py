import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from adapters.bundled_f8 import BundledF8Adapter, PROFILE_ID
from adapters.f8 import F8Adapter
from adapters.history import sha256
from adapters.prepare_runtime import prepare
from backend.acquisition_budget import verification_probe
from backend.common import APIError
from backend.controller import Controller


ROOT = Path(__file__).resolve().parents[1]


class BundledF8Contracts(unittest.TestCase):
    def test_packaged_identity_separates_old_bindings_and_keeps_shared_lease(self):
        old = F8Adapter(ROOT, ROOT / 'adapters/f8_profile.json')
        current = BundledF8Adapter(ROOT, ROOT / 'adapters/f8_bundled_profile.json')
        self.assertNotEqual(old.profile['id'], current.profile['id'])
        self.assertEqual(old.profile['hardwareLock'], current.profile['hardwareLock'])
        self.assertEqual(current.profile, BundledF8Adapter(ROOT, old.profile).profile)
        self.assertEqual(Path(current.profile['basePath']), ROOT / 'vendor/f8-native')
        fake = SimpleNamespace(adapter_id=PROFILE_ID, adapter_profile_hash='new',
                               _adapter_fingerprint=lambda: 'new')
        with self.assertRaises(APIError) as error:
            Controller._assert_adapter_binding(fake, {'mode': 'real', 'adapterId': old.profile['id'],
                                                       'adapterProfileHash': 'old'})
        self.assertEqual(error.exception.code, 'ADAPTER_CHANGED')
        Controller._assert_adapter_binding(fake, {'mode': 'real', 'adapterId': PROFILE_ID,
                                                  'adapterProfileHash': 'new'})
        for adapter in (old, current):
            name = type(adapter).__module__ + '.' + type(adapter).__name__
            self.assertEqual(verification_probe(implementation_id=name,
                             profile_id=adapter.profile['id'], procedure_id='ro_resonator_survey',
                             request_parameters={}, selection_plan={})[0], {})
        with self.assertRaises(APIError):
            verification_probe(implementation_id='adapters.f8.F8Adapter', profile_id=PROFILE_ID,
                               procedure_id='ro_resonator_survey', request_parameters={}, selection_plan={})

    def test_frozen_source_manifest_and_routing(self):
        adapter = BundledF8Adapter(ROOT, ROOT / 'adapters/f8_bundled_profile.json')
        for check in adapter.preflight()['checks']:
            if check['name'] not in ('python', 'worker_python_packages', 'visa_library'):
                self.assertTrue(check['ok'], check)
        for qubit in ('Q11', 'Q18'):
            request = {'procedureId': 'ro_resonator_survey', 'resourceId': qubit, 'operationId': 'offline-check'}
            job = adapter.build_plan(request)['jobs'][0]
            self.assertEqual((job['q'], job['readout_hz']), (qubit, adapter.profile['resources'][qubit]['readout_hz']))

    def test_corrupt_native_module_and_alternate_lock_fail_preflight(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(ROOT / 'vendor/f8-native', root / 'vendor/f8-native')
            profile = json.loads((ROOT / 'adapters/f8_bundled_profile.json').read_text())
            profile['hardwareLock'] = str(root / 'private.lock')
            (root / 'vendor/f8-native/MeasModule/Ceyear_OSC.py').write_text('changed')
            result = BundledF8Adapter(root, profile).preflight()
            failures = {check['name'] for check in result['checks'] if not check['ok']}
            self.assertTrue({'native_source_hashes', 'shared_chassis_lock'} <= failures)
            self.assertFalse(result['executionReady'])

    def test_preparation_is_staged_and_reproduces_frozen_worker_bytes(self):
        with self.assertRaises(ValueError):
            prepare(ROOT)
        with tempfile.TemporaryDirectory() as temp:
            template = prepare(temp)
            self.assertEqual(sha256(Path(temp) / template['runner']), sha256(ROOT / template['runner']))
