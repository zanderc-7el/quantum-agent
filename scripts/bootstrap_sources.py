"""Import provided source archives into an isolated project; never touch original workspaces."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / 'vendor/source-archives/frontend-v1.3.1.zip'
EXPERIENCE = ROOT / 'vendor/experience'

def copy_archive(source, target):
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        for info in archive.infolist():
            parts = Path(info.filename).parts[1:]
            if not parts or info.is_dir():
                continue
            dest = (target.joinpath(*parts)).resolve()
            if not dest.is_relative_to(target.resolve()):
                raise ValueError('Archive path escapes target')
            if dest.exists():
                raise FileExistsError(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.read(info))

def main(destination):
    destination = destination.resolve()
    if destination.exists() and any(destination.iterdir()):
        raise ValueError('Choose a new or empty directory for the original frontend and experience sources')
    source_info = json.loads((ROOT / 'source_manifest.json').read_bytes())
    if hashlib.sha256(FRONT.read_bytes()).hexdigest() != source_info['frontend']['sha256']:
        raise ValueError('Bundled original frontend archive hash does not match')
    for filename, expected in source_info['experience']['files'].items():
        path = (EXPERIENCE / filename.replace('\\', '/')).resolve()
        if not path.is_relative_to(EXPERIENCE) or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Bundled experience source hash does not match: {filename}')
    copy_archive(FRONT, destination / 'frontend')
    dst = destination / 'vendor' / 'experience'
    for name in ('quantum_agents', 'config', 'knowledge', 'agents', 'docs', 'tests'):
        shutil.copytree(EXPERIENCE / name, dst / name,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for name in ('README.md', 'MANIFEST.json'):
        shutil.copy2(EXPERIENCE / name, dst / name)
    manifest = {
        'frontend': {'source': str(FRONT), 'sha256': hashlib.sha256(FRONT.read_bytes()).hexdigest()},
        'experience': {'source': str(EXPERIENCE), 'files': {
            str(p.relative_to(dst)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in dst.rglob('*') if p.is_file()
        }},
        'protected_workspace': 'D:/qoskit-workspace',
    }
    (destination / 'source_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'project': str(destination), 'experience_files': len(manifest['experience']['files'])}, ensure_ascii=False))

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path, required=True, help='New or empty output directory')
    main(parser.parse_args().destination)
