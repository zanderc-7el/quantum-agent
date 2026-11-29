"""Verify relocated station identity and admission before loading the v3 instrument worker."""
import hashlib
import os
from pathlib import Path
import sys


def admit(root, folder, plan):
    from adapters.arclight import ArcLightAdapter
    from adapters.arclight_analysis_v3 import execute_worker as frozen
    from adapters.arclight_site_v3 import profile as site

    root = Path(root).resolve()
    folder = Path(folder).resolve()
    if not folder.is_relative_to(root / 'data/runs/arclight_operations'):
        raise ValueError('Operation is outside the controller archive')
    frozen_files = frozen.verify_sources(root)
    extra = {site.RUNNER, site.PROFILE_SOURCE, site.BASE_MANIFEST}
    manifest = frozen.read(root / site.MANIFEST)
    expected = set(frozen_files) | extra
    if len(manifest) != len(expected) or {row['path'] for row in manifest} != expected:
        raise ValueError('Relocated worker source closure differs')
    for row in manifest:
        path = (root / row['path']).resolve()
        if not path.is_relative_to(root) or frozen.sha(path) != row['sha256']:
            raise ValueError('Relocated worker source changed: ' + row['path'])
    profile = site.site_profile(root)
    if Path(sys.executable).resolve() != Path(profile['python']).resolve():
        raise ValueError('Worker interpreter differs from the station configuration')
    intent = frozen.read(folder / 'adapter_intent.json')
    request = intent['request']
    expected_profile_hash = frozen.digest({'profile': {k: v for k, v in profile.items()
                    if k not in ('enabled', 'connectionConfirmedAt')},
                    'sourceManifestSha256': frozen.sha(root / site.MANIFEST)}, compact=True)
    if (intent.get('operationId') != request.get('operationId')
            or intent.get('requestHash') != frozen.digest(request)
            or intent.get('profileHash') != frozen.digest({**profile, 'enabled': True})
            or request.get('adapterId') != profile['id']
            or request.get('adapterProfileHash') != expected_profile_hash
            or folder.name != hashlib.sha256(request['operationId'].encode()).hexdigest()):
        raise ValueError('Relocated worker intent/profile binding differs')
    rebuilt = ArcLightAdapter(root, profile).build_plan(request)
    if frozen.digest(plan, compact=True) != frozen.digest(rebuilt, compact=True):
        raise ValueError('Worker plan differs from frozen request')
    return request


def main():
    root = Path(__file__).resolve().parents[2]
    if len(sys.argv) != 2:
        raise ValueError('Only a controller plan is supported')
    path = Path(sys.argv[1]).resolve()
    if path.name != 'plan.json' or Path(os.environ.get('QCAL_ARCLIGHT_RUN_DIR', '')).resolve() != path.parent:
        raise ValueError('Worker operation directory differs')
    sys.path.insert(0, str(root))
    from adapters.arclight_analysis_v3 import execute_worker as frozen
    admit(root, path.parent, frozen.read(path))
    native_dir = root / 'adapters/arclight_runtime'
    sys.path.insert(0, str(native_dir))
    analysis = frozen._module('platform_analysis', root / 'adapters/arclight_analysis_v3/platform_analysis.py')
    worker = frozen._module('_qcal_versioned_native_worker', native_dir / 'platform_worker.py')
    if sys.modules.get('platform_analysis') is not analysis:
        raise ValueError('Analysis module binding changed')
    worker.main()


if __name__ == '__main__':
    main()
