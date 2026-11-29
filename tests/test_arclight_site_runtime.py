"""Admission and rejection checks use a relocated copy; no instrument worker is started."""
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from adapters.arclight_analysis_v3.execute_worker import digest
from adapters.arclight_site_v3 import profile as site
from adapters.arclight_site_v3.worker import admit
from backend.arclight_versions import fingerprint
from backend.controller import configured_adapter


ROOT = Path(__file__).resolve().parents[1]


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def relocate(root, python):
    files = json.loads((ROOT / site.MANIFEST).read_text())
    for name in [row['path'] for row in files] + [site.MANIFEST]:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    lockdir = root.parent / ('locks-' + root.name)
    lockdir.mkdir(exist_ok=True)
    locks = [str(lockdir / 'arclight_chassis_10_100_16_105.lock'), str(lockdir / 'ADC_Agent.lock')]
    config = root / 'config'
    config.mkdir()
    write_json(config / 'runtime.local.json', {'adapter': 'arclight-native-cy8-site'})
    write_json(root / site.SITE_SETTINGS, {'instrumentEndpoint': '10.100.16.105:7110',
                  'python': str(python), 'hardwareLocks': locks, 'sharedLocksConfirmed': True})
    adapter = configured_adapter(root)
    request = {'operationId': 'offline-site-admission', 'resourceId': 'Q11',
               'procedureId': 'ro_resonator_survey', 'parameters': {'points': 9},
               'adapterId': adapter.profile['id'], 'adapterProfileHash': fingerprint(root, adapter.profile)}
    folder = root / 'data/runs/arclight_operations' / hashlib.sha256(request['operationId'].encode()).hexdigest()
    folder.mkdir(parents=True)
    intent = {'operationId': request['operationId'], 'request': request, 'requestHash': digest(request),
              'profileHash': digest(adapter.with_execution_enabled().profile)}
    plan = adapter.build_plan(request)
    write_json(folder / 'adapter_intent.json', intent)
    write_json(folder / 'plan.json', plan)
    return adapter, request, folder, plan


class SiteAdmission(unittest.TestCase):
    def test_relocation_accepts_exact_request_without_creating_locks(self):
        with tempfile.TemporaryDirectory() as dirname:
            root = Path(dirname) / 'station'
            adapter, request, folder, plan = relocate(root, sys.executable)
            self.assertEqual(admit(root, folder, plan), request)
            self.assertEqual(plan['hardwareLocks'], adapter.profile['hardwareLocks'])
            self.assertFalse(any(Path(p).exists() for p in plan['hardwareLocks']))
            altered = {**plan, 'hardwareLocks': list(reversed(plan['hardwareLocks']))}
            with self.assertRaisesRegex(ValueError, 'plan differs'):
                admit(root, folder, altered)
            intent = json.loads((folder / 'adapter_intent.json').read_text())
            write_json(folder / 'adapter_intent.json', {**intent, 'profileHash': 'other-machine'})
            with self.assertRaisesRegex(ValueError, 'binding differs'):
                admit(root, folder, plan)
            write_json(folder / 'adapter_intent.json', intent)
            (root / 'adapters/arclight.py').write_text('changed')
            with self.assertRaisesRegex(ValueError, 'source changed'):
                admit(root, folder, plan)
