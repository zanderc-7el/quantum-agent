"""Bind a relocated fixed-Q11 v3 worker to explicit, shared machine paths."""
from pathlib import Path

from adapters.f8 import AdapterError, _load
from adapters.history import sha256


BASE_PROFILE = 'adapters/arclight_profile_v3.json'
BASE_MANIFEST = 'adapters/arclight_analysis_v3/source_manifest.json'
BASE_MANIFEST_HASH = '96b3cf7cb560120f7a5f5babe01a637a99c680ac8b528a2ce26c43f3d2d83cfc'
SITE_SETTINGS = 'config/arclight-site.local.json'
PROFILE_ID = 'arclight-private-f8-q11-site-v3'
RUNNER = 'adapters/arclight_site_v3/worker.py'
MANIFEST = 'adapters/arclight_site_v3/source_manifest.json'
PROFILE_SOURCE = 'adapters/arclight_site_v3/profile.py'


def site_profile(root):
    root = Path(root).resolve()
    settings = _load(root / SITE_SETTINGS)
    base = _load(root / BASE_PROFILE)
    if (set(settings) != {'instrumentEndpoint', 'python', 'hardwareLocks', 'sharedLocksConfirmed'}
            or settings['sharedLocksConfirmed'] is not True
            or settings['instrumentEndpoint'] != f"{base['instrument']['host']}:{base['instrument']['port']}"):
        raise AdapterError('INVALID_ADAPTER_PROFILE', '请确认机箱地址、测量 Python 及各测控程序共用的两把锁')
    locks = settings['hardwareLocks']
    if (not isinstance(locks, list) or len(locks) != 2
            or not all(isinstance(value, str) and Path(value).is_absolute() for value in locks)
            or Path(locks[0]).resolve() == Path(locks[1]).resolve()
            or not isinstance(settings['python'], str) or not Path(settings['python']).is_absolute()):
        raise AdapterError('INVALID_ADAPTER_PROFILE', '测量 Python 和两个独立机箱锁须为绝对路径')
    if not all(Path(value).parent.is_dir() for value in locks):
        raise AdapterError('INVALID_ADAPTER_PROFILE', '机箱共享锁目录尚未建立')
    # A still-present lock in the previous deployment is evidence of a possible
    # existing owner. Changing directories must not hide an outstanding lease.
    for old, new in zip(base['hardwareLocks'], locks):
        if Path(old).resolve() != Path(new).resolve() and Path(old).exists():
            raise AdapterError('CHASSIS_OWNERSHIP_UNKNOWN', '原机箱共享锁仍在，请先核对连接归属')
    if sha256(root / BASE_MANIFEST) != BASE_MANIFEST_HASH:
        raise AdapterError('SOURCE_CHANGED', 'ArcLight v3 冻结源码清单指纹不匹配')
    files = {entry['path']: entry['sha256'] for entry in _load(root / MANIFEST)}
    return {**base, 'id': PROFILE_ID, 'runner': RUNNER, 'runnerSha256': files[RUNNER],
            'sourceManifest': MANIFEST, 'python': str(Path(settings['python']).resolve()),
            'hardwareLock': str(Path(locks[0]).resolve()), 'hardwareLocks': [str(Path(x).resolve()) for x in locks]}
