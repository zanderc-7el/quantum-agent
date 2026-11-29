"""A second move must preserve evidence from each earlier installation."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from backend.common import APIError
from backend.evidence_paths import evidence_path
from backend.store import Store


class EvidenceMounts(unittest.TestCase):
    def test_registry_and_frozen_source_survive_two_moves(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            first, second, third = (base / name for name in ('甲', '乙', '丙'))
            store = Store(first / 'data/platform.sqlite', root=first)
            rel = Path('data/runs/session/measurement.bin')
            original = first / rel
            original.parent.mkdir(parents=True)
            original.write_bytes(b'measurement')
            sha = hashlib.sha256(original.read_bytes()).hexdigest()
            metadata = json.dumps({'sourcePath': str(original)})
            with store.transaction() as rt:
                rt.db.execute('INSERT INTO platform_artifacts VALUES(?,?,?,?)', ('shot',str(original),sha,metadata))
            for previous, destination in ((first, second), (second, third)):
                self.assertEqual(previous.parent, base)
                self.assertEqual(destination.parent, base)
                previous.rename(destination)
                # An offline reader can open the copy before the first launch.
                self.assertEqual(evidence_path(destination, original).read_bytes(), b'measurement')
                store = Store(destination / 'data/platform.sqlite', root=destination)
                with store.connect() as rt:
                    path, saved_sha, saved_metadata = rt.db.execute('SELECT path,sha256,payload FROM platform_artifacts').fetchone()
                self.assertEqual(Path(path), destination / rel)
                self.assertEqual((saved_sha, saved_metadata), (sha,metadata))
                self.assertEqual(evidence_path(destination, previous / rel), destination / rel)
                with self.assertRaises(APIError):
                    evidence_path(destination, previous / 'backend/server.py')
            with self.assertRaises(APIError):
                evidence_path(third, base / 'unknown' / rel)
