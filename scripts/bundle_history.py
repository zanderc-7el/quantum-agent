"""Verify a portable historical replay, or internalize an existing replay once."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
from datetime import datetime

from backend.common import ROOT, checked_path, file_hash


def bundle(root=ROOT, import_from=None):
    root = checked_path(root)
    source = checked_path(import_from) if import_from else None
    catalog = root / 'data/imports/history.json'
    history = json.loads(catalog.read_bytes())
    verified = {}
    copied = 0
    for item in history['artifacts']:
        digest = item['sha256']
        suffix = Path(item['name']).suffix.lower()
        if (not re.fullmatch('[0-9a-f]{64}', digest) or item['id'] != 'history-' + digest[:24]
                or not re.fullmatch(r'\.[a-z0-9]{1,12}', suffix) or item['id'] in verified):
            raise ValueError('Invalid historical artifact identity')
        dst = checked_path(root / 'data/imports/artifacts' / (digest + suffix), parent=root)
        verified[item['id']] = (digest, dst)
        if not dst.exists() and source:
            src = checked_path(item['sourcePath'], parent=source)
            dst.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dst.parent, delete=False) as staged:
                name = Path(staged.name)
                try:
                    with src.open('rb') as stream:
                        shutil.copyfileobj(stream, staged)
                except BaseException:
                    staged.close()
                    name.unlink(missing_ok=True)
                    raise
            try:
                if file_hash(name) != digest:
                    raise ValueError(f'External artifact content changed: {src.name}')
                os.replace(name, dst)
            finally:
                name.unlink(missing_ok=True)
            copied += 1
        if file_hash(dst) != digest:
            raise ValueError(f'Bundled artifact content changed: {dst.name}')

    rows = history['artifacts'] + [a for r in history['records'] for a in r['result']['artifacts']]
    for item in rows:
        digest, path = verified[item['id']]
        local = path.relative_to(root).as_posix()
        if item['sha256'] != digest or (not source and item.get('localPath') != local):
            raise ValueError(f'Invalid catalog binding: {item["id"]}')
        item['localPath'] = local

    if source:
        backups = root / 'data/backups' / ('portable-history-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        backups.mkdir(parents=True)
        shutil.copy2(catalog, backups / catalog.name)
        registry = root / 'data/platform.sqlite'
        if registry.exists():
            with closing(sqlite3.connect(registry, timeout=30)) as db, closing(sqlite3.connect(backups / registry.name)) as saved:
                db.backup(saved)
                with db:
                    for aid, (digest, dst) in verified.items():
                        row = db.execute('SELECT sha256 FROM platform_artifacts WHERE id=?', (aid,)).fetchone()
                        if row and row[0] != digest:
                            raise ValueError(f'Archive registration conflict: {aid}')
                        db.execute('UPDATE platform_artifacts SET path=? WHERE id=? AND sha256=?',
                                   (str(dst), aid, digest))
        # Drop only the machine-specific loading paths. Original signed evidence
        # and sourcePath/sourceManifest remain unchanged for provenance.
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=catalog.parent, delete=False) as tmp:
            json.dump(history, tmp, ensure_ascii=False, indent=2, allow_nan=False)
            tmp.flush()
            os.fsync(tmp.fileno())
            staged = Path(tmp.name)
        try:
            os.replace(staged, catalog)
        finally:
            staged.unlink(missing_ok=True)
    return {'records':len(history['records']), 'files':len(verified), 'copied':copied,
            'bytes':sum(path.stat().st_size for _,path in verified.values())}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--import-from', type=Path, help='Original experiment archive, for upgrading the old index only')
    args = parser.parse_args()
    print(json.dumps(bundle(args.root, args.import_from)))
