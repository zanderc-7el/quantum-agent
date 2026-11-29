"""Archive lookups in a copied project with untouched original evidence metadata."""
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest

from backend.common import APIError
from backend.controller import Controller
from backend.evidence_paths import ARCHIVE_ORIGIN, evidence_path
from backend.result_archive import _artifacts


class RelocatedEvidence(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / '迁移后的项目'
        self.relative = Path('data/runs/arclight_operations/op/results/raw_scan.npz')
        self.path = self.root / self.relative
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b'recorded bytes')
        self.old = str(ARCHIVE_ORIGIN / self.relative)
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.execute('CREATE TABLE platform_artifacts(id TEXT PRIMARY KEY,path TEXT,sha256 TEXT,payload TEXT)')
        self.item = dict(id='real-test', name=self.path.name, sourcePath=self.old, kind='raw',
                         sha256=sha256(self.path.read_bytes()).hexdigest())
        self.db.execute('INSERT INTO platform_artifacts VALUES(?,?,?,?)',
                        (self.item['id'], self.old, self.item['sha256'], json.dumps(self.item)))
        @contextmanager
        def connect():
            yield SimpleNamespace(db=self.db)
        self.controller = object.__new__(Controller)
        self.controller.root = self.root
        self.controller.store = SimpleNamespace(connect=connect)

    def test_download_and_archive_keep_recorded_source(self):
        local, metadata = self.controller.artifact(self.item['id'])
        self.assertEqual(local, self.path)
        self.assertEqual(metadata, self.item)
        entry, = _artifacts(self.db, {'artifacts': [self.item]}, self.root)
        self.assertEqual((entry['storage'], entry['relativePath']), ('project_file', self.relative.as_posix()))
        self.path.write_bytes(b'changed')
        with self.assertRaisesRegex(APIError, '产物已丢失或内容变化'):
            self.controller.artifact(self.item['id'])
        self.path.unlink()
        with self.assertRaisesRegex(APIError, '产物已丢失或内容变化'):
            self.controller.artifact(self.item['id'])

    def test_source_and_new_relative_ids_share_only_their_operation(self):
        for value in (self.old, self.relative.as_posix(), str(self.path)):
            self.assertEqual(evidence_path(self.root, value, parent=self.path.parent), self.path)
            with self.assertRaises(APIError):
                evidence_path(self.root, value, parent=self.root / 'data/runs/arclight_operations/other')
        rejected = (str(ARCHIVE_ORIGIN / 'backend/common.py'),
                    str(ARCHIVE_ORIGIN / 'data/runs-other/a'), str(ARCHIVE_ORIGIN / 'data/runs/../a'),
                    str(ARCHIVE_ORIGIN / 'data/runs/a:extra'), str(ARCHIVE_ORIGIN / 'data/runs/NUL'),
                    'C:/unknown/project/data/runs/a', '//server/share/data/runs/a',
                    'D:relative', '../copies/a', '/wrong/root/a', '')
        for value in rejected:
            with self.subTest(value=value), self.assertRaises(APIError):
                evidence_path(self.root, value)

    def test_registered_history_uses_relocated_copy_and_keeps_lab_source(self):
        artifact = dict(self.item, id='history-test', sourcePath='D:/lab/Q11/Q11_raw.npz')
        self.db.execute('INSERT INTO platform_artifacts VALUES(?,?,?,?)', (
            artifact['id'], self.old, artifact['sha256'], json.dumps(artifact)))
        clean = self.controller._artifact(SimpleNamespace(db=self.db), artifact)
        self.assertEqual(clean['sourcePath'], artifact['sourcePath'])
        self.assertEqual(self.controller.artifact(artifact['id'])[0], self.path)

    def test_archived_sampling_rehashes_blocks_and_original_completion(self):
        from adapters.arclight_rabi16_runtime import execute_worker
        from backend.archived_sampling import verify
        from tests.rabi16_archive_fixture import archive_result

        directory = self.root / 'data/runs/arclight_operations/test-blocks'
        parameters = {'acquisitions_per_point': 2, 'shots': 4}
        job = {'acquisitions_per_point': 2, 'captures': 1, 'spec': {'meta': {'shots': 4}}}
        plan = {'operationId': 'fixture', 'parameters': parameters, 'totalRows': 1,
                'executionBinding': {}, 'estimated_total_shots': 8, 'jobs': [job]}
        adapter = SimpleNamespace(profile={}, build_plan=lambda _: plan, _operation_dir=lambda _: directory,
                                  _result=lambda *args: {})
        archive_result(adapter, {'operationId': 'fixture'})
        completed = directory / 'completion.json'
        completion = json.loads(completed.read_bytes())
        files = list(map(Path, completion['files']))
        for key in ('folders', 'files'):
            completion[key] = [str(ARCHIVE_ORIGIN / Path(p).relative_to(self.root)) for p in completion[key]]
        completed.write_text(json.dumps(completion), encoding='utf-8')
        registered = [{'name': p.name, 'sha256': execute_worker.sha(p)} for p in files]
        proof = verify(self.root, directory, plan, completion, registered)
        self.assertEqual(proof['totalShots'], 8)
        self.assertEqual(set(proof['checkedFiles']), set(completion['files']))
        with self.assertRaises(APIError):
            verify(self.root, directory, plan, {**completion, 'acquiredAt':'other'}, registered)
        with self.assertRaises(APIError):
            verify(self.root, directory, plan, completion, registered[:-1])
        (directory / 'results/TEST_ONLY/point_0000_block_001.npz').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            verify(self.root, directory, plan, completion, registered)
