import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scripts.bundle_history import bundle


class HistoryBundle(unittest.TestCase):
    def test_import_verify_and_detect_changed_bytes_after_move(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            root, source = base / 'project', base / 'lab'
            source.mkdir()
            original = source / 'q11.qdat'
            original.write_bytes(b'recorded capture')
            sha = hashlib.sha256(original.read_bytes()).hexdigest()
            item = {'id': 'history-' + sha[:24], 'sha256': sha,
                    'name': original.name, 'sourcePath': str(original)}
            catalog = root / 'data/imports/history.json'
            catalog.parent.mkdir(parents=True)
            catalog.write_text(json.dumps({'artifacts':[item], 'records':[{'result':{'artifacts':[item]}}]}), encoding='utf8')
            self.assertEqual(bundle(root, source)['copied'], 1)
            saved = json.loads(catalog.read_bytes())
            record = saved['records'][0]['result']['artifacts'][0]
            self.assertEqual(saved['artifacts'][0], record)
            self.assertEqual(record['sourcePath'], str(original))
            self.assertFalse(Path(record['localPath']).is_absolute())
            # Make the original unavailable. Verification uses only the copied path.
            original.unlink()
            self.assertEqual(bundle(root)['files'], 1)
            (root / record['localPath']).write_bytes(b'damaged')
            with self.assertRaisesRegex(ValueError, 'content changed'):
                bundle(root)
