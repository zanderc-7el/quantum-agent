"""Record each explicit literature-model solve and its actual numerical steps."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
import json
import logging
from pathlib import Path
import re
import sqlite3
import threading

from .common import APIError, dumps, ident, now
from . import qutip_publications


LOG = logging.getLogger(__name__)


def elapsed(start, end):
    return max(0, round((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds() * 1000, 3))


def finish_step(run, stamp, status):
    if run['steps'] and run['steps'][-1]['status'] == 'running':
        step = run['steps'][-1]
        step.update(status=status, finishedAt=stamp, elapsedMs=elapsed(step['startedAt'], stamp))


class PublicationRuns:
    def __init__(self, root, path=None):
        self.root = Path(root)
        self.path = Path(path or self.root / 'data' / 'qutip.sqlite')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.closed = False
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='literature-qutip')
        with closing(self.connect()) as db, db:
            db.execute('''CREATE TABLE IF NOT EXISTS publication_runs (
                id TEXT PRIMARY KEY, operation TEXT NOT NULL UNIQUE, curve TEXT NOT NULL,
                status TEXT NOT NULL, document TEXT NOT NULL)''')
            db.execute('CREATE INDEX IF NOT EXISTS publication_runs_curve ON publication_runs(curve)')
            for row, in db.execute("SELECT document FROM publication_runs WHERE status IN ('running','queued')").fetchall():
                run = json.loads(row)
                stamp = now()
                # End time of an interrupted solver is unknown. Preserve only
                # the timestamps actually observed before the interruption.
                if run['steps'] and run['steps'][-1]['status'] == 'running':
                    run['steps'][-1]['status'] = 'failed'
                run.update(status='failed', error='上次运算因服务退出而中断，可重新运算。', interruptedAt=stamp)
                self.save(db, run)

    def connect(self):
        return sqlite3.connect(self.path, timeout=15)

    @staticmethod
    def save(db, run):
        db.execute('UPDATE publication_runs SET status=?, document=? WHERE id=?',
                   (run['status'], dumps(run), run['id']))

    def persist(self, run):
        with closing(self.connect()) as db, db:
            self.save(db, run)

    def latest(self, curve_id):
        with closing(self.connect()) as db:
            row = db.execute('SELECT document FROM publication_runs WHERE curve=? ORDER BY rowid DESC LIMIT 1',
                             (curve_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def get(self, run_id):
        with closing(self.connect()) as db:
            row = db.execute('SELECT document FROM publication_runs WHERE id=?', (run_id,)).fetchone()
        if not row:
            raise APIError('QUTIP_RUN_UNKNOWN', '找不到这次运算', 404)
        return json.loads(row[0])

    def create(self, curve_id, body):
        operation = body.get('operationId') if isinstance(body, dict) else None
        if not isinstance(operation, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', operation):
            raise APIError('QUTIP_OPERATION_INVALID', '需要有效的运算操作编号')
        with self.lock:
            if self.closed:
                raise APIError('QUTIP_STOPPING', '服务正在关闭', 503)
            with closing(self.connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                prior = db.execute('SELECT curve,document FROM publication_runs WHERE operation=?', (operation,)).fetchone()
                if prior:
                    if prior[0] != curve_id:
                        raise APIError('QUTIP_OPERATION_CONFLICT', '此操作编号已用于另一条曲线', 409)
                    return json.loads(prior[1])
                options = qutip_publications.publication_calculation_options(self.root, curve_id)
                if not options['available']:
                    raise APIError('QUTIP_MODEL_UNAVAILABLE', options['reason'], 422)
                run = dict(id=ident('qpr'), curveId=curve_id, status='queued', createdAt=now(), steps=[])
                db.execute('INSERT INTO publication_runs (id,operation,curve,status,document) VALUES (?,?,?,?,?)',
                           (run['id'], operation, curve_id, run['status'], dumps(run)))
            # Return a separate snapshot to the HTTP handler, even when a fast
            # solver starts writing its first stage before POST has returned.
            self.executor.submit(self.execute, run['id'])
            return run

    def execute(self, run_id):
        run = self.get(run_id)
        run.update(status='running', startedAt=now())
        self.persist(run)

        def emit(key, label, evidence):
            stamp = now()
            steps = run['steps']
            if steps and steps[-1]['key'] == key:
                steps[-1]['evidence'].update(evidence)
            else:
                finish_step(run, stamp, 'completed')
                steps.append(dict(key=key, label=label, evidence=dict(evidence), status='running', startedAt=stamp))
            self.persist(run)

        try:
            result = qutip_publications.run_calculation(self.root, run['curveId'], emit)
            run.update(status='completed', result=result)
        except Exception as exc:
            LOG.exception('Publication model solve failed for %s', run_id)
            run.update(status='failed', error=str(exc) or 'QuTiP 未返回计算结果')
        stamp = now()
        finish_step(run, stamp, run['status'])
        run.update(finishedAt=stamp, elapsedMs=elapsed(run['startedAt'], stamp))
        self.persist(run)

    def close(self):
        with self.lock:
            self.closed = True
        self.executor.shutdown(wait=True)
