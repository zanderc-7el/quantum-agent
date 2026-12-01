"""Durable, offline science jobs. The solver receives a frozen plan and model."""
from contextlib import closing, contextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from uuid import uuid4
import json
import logging
import queue
import re
import sqlite3
import threading

from .common import APIError, digest, dumps, now, number
from . import qutip_sources


LOG = logging.getLogger(__name__)
TERMINAL = {'completed', 'failed', 'cancelled', 'interrupted'}


def engine_version():
    try:
        return version('qutip')
    except PackageNotFoundError:
        return None


class QutipJobs:
    def __init__(self, root, store_path=None, readout_loader=None):
        self.root = Path(root)
        self.path = Path(store_path or self.root / 'data/qutip.sqlite')
        self.readout_loader = readout_loader
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.queue = queue.Queue()
        with self._write() as db:
            db.execute('CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, operation TEXT UNIQUE, document TEXT)')
            for (document,) in db.execute("SELECT document FROM jobs WHERE json_extract(document, '$.status') IN ('queued','running')").fetchall():
                job = json.loads(document)
                job.update(status='interrupted', error='服务重启，已保留已完成点数。可用冻结输入重试。')
                self._put(db, job)
        self.worker = threading.Thread(target=self._run, name='qutip-jobs', daemon=True)
        self.worker.start()

    @contextmanager
    def _write(self):
        with closing(sqlite3.connect(self.path, timeout=15)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            yield db

    @staticmethod
    def _put(db, job):
        db.execute('UPDATE jobs SET document=? WHERE id=?', (dumps(job), job['id']))

    @staticmethod
    def _read(db, job_id):
        row = db.execute('SELECT document FROM jobs WHERE id=?', (job_id,)).fetchone()
        if not row:
            raise APIError('QUTIP_JOB_UNKNOWN', '仿真记录不存在', 404)
        return json.loads(row[0])

    def get(self, job_id):
        with closing(sqlite3.connect(self.path)) as db:
            return self._read(db, job_id)

    def sources(self):
        return {'sources': qutip_sources.sources(self.root), 'engineVersion': engine_version()}

    def list(self):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute('SELECT document FROM jobs ORDER BY rowid DESC LIMIT 100')
            keys = ('id','status','completed','total','calibrationSource','targetSource','createdAt','engineVersion')
            return {'jobs': [{key: job.get(key) for key in keys} for job in (json.loads(row[0]) for row in rows)]}

    def create(self, body):
        operation = body.get('operationId')
        seed = body.get('seed', 0)
        options = body.get('model', {})
        if not isinstance(operation, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}', operation):
            raise APIError('QUTIP_OPERATION_INVALID', '需要合法的操作编号')
        if type(seed) is not int or not 0 <= seed <= 2**32-1 or not isinstance(options, dict):
            raise APIError('QUTIP_MODEL_INVALID', '模型选项或随机种子无效')
        with self._write() as db:
            prior = db.execute('SELECT document FROM jobs WHERE operation=?', (operation,)).fetchone()
            if prior:
                return self._prior(prior, body)
        installed = engine_version()
        if installed is None:
            raise APIError('QUTIP_UNAVAILABLE', '本机尚未安装 QuTiP，请安装 requirements-qutip.txt', 503)
        calibration = qutip_sources.plan(self.root, body.get('calibrationId'))
        target = qutip_sources.plan(self.root, body.get('targetId'))
        qutip_sources.validate_pair(calibration, target)
        readout_id = body.get('readoutCalibrationId')
        readout = None
        if readout_id:
            from .science_comparison import forward_observation
            context = target.get('readoutCalibrationContext')
            if not context or not self.readout_loader or not isinstance(readout_id, str):
                raise APIError('QUTIP_READOUT_CONTEXT', '此目标记录缺少独立读出标定的绑定条件')
            readout = self.readout_loader(readout_id)
            if readout.get('kind') != 'readout_calibration' or readout.get('evidenceIntact') is False:
                raise APIError('QUTIP_READOUT_CONTEXT', '选择可核验的独立读出标定')
            forward_observation([], readout, context, target['acquiredAt'])
        job_id = 'qt-' + uuid4().hex
        job = {'id': job_id, 'operationId': operation, 'requestHash': digest(body), 'engine': 'QuTiP',
               'engineVersion': installed, 'createdAt': now(), 'status': 'queued', 'readoutCalibration': readout,
               'calibrationSource': calibration, 'targetSource': target, 'plan': target,
               'planHash': target['planHash'], 'orderedQubits': target['orderedQubits'],
               'procedureId': target['procedureId'], 'seed': seed, 'options': options, 'model': None,
               'total': len(target['axes'][0]['values']), 'completed': 0, 'predictions': [], 'generation': 0,
               'comparison': None, 'error': None, 'mask': {}}
        with self._write() as db:
            prior = db.execute('SELECT document FROM jobs WHERE operation=?', (operation,)).fetchone()
            if prior:
                return self._prior(prior, body)
            db.execute('INSERT INTO jobs VALUES (?,?,?)', (job_id, operation, dumps(job)))
        self.queue.put((job_id, 0))
        return job

    @staticmethod
    def _prior(prior, body):
        job = json.loads(prior[0])
        if job['requestHash'] != digest(body):
            raise APIError('QUTIP_OPERATION_CONFLICT', '此操作编号已绑定另一份输入', 409)
        return job

    def action(self, job_id, action, body=None):
        if action == 'mask':
            return self.mask(job_id, body or {})
        with self._write() as db:
            job = self._read(db, job_id)
            if action == 'cancel':
                if job['status'] not in TERMINAL:
                    job.update(status='cancelled')
                self._put(db, job)
                return job
            if action != 'retry' or job['status'] not in TERMINAL - {'completed'}:
                raise APIError('QUTIP_STATE_CONFLICT', '当前仿真状态无法重试', 409)
            if engine_version() != job['engineVersion']:
                raise APIError('QUTIP_VERSION_CHANGED', 'QuTiP 版本已改变，请用新的操作编号运行', 409)
            job.update(status='queued', completed=0, predictions=[], comparison=None, error=None, generation=job['generation']+1)
            job.pop('predictionHash', None)
            job.pop('predictionFrozenAt', None)
            job.pop('errorCode', None)
            self._put(db, job)
        self.queue.put((job_id, job['generation']))
        return job

    def mask(self, job_id, body):
        from .qutip_models import result_metrics
        coordinate, reason = body.get('coordinate'), body.get('reason')
        if not number(coordinate) or (reason is not None and
                (not isinstance(reason, str) or not reason.strip() or len(reason) > 280)):
            raise APIError('QUTIP_MASK_INVALID', '选择一个实测坐标并填写排除原因，或恢复该点')
        snapshot = self.get(job_id)
        if snapshot['status'] != 'completed' or coordinate not in snapshot['plan']['axes'][0]['values']:
            raise APIError('QUTIP_MASK_INVALID', '此坐标未出现在已完成记录')
        mask = {float(x): value for x, value in snapshot['mask'].items()}
        if reason is None:
            mask.pop(coordinate, None)
        else:
            mask[coordinate] = reason.strip()
        plan = snapshot['plan']
        observation = qutip_sources.observations(self.root, plan['id'], plan)
        comparison = result_metrics(plan, snapshot['model'], snapshot['predictions'], observation, mask=mask,
                                    readout=snapshot.get('readoutCalibration'))
        with self._write() as db:
            current = self._read(db, job_id)
            if current['mask'] != snapshot['mask']:
                raise APIError('QUTIP_MASK_CONFLICT', '排除点已更新，请重新读取记录', 409)
            current.update(mask={str(x): value for x, value in mask.items()}, comparison=comparison)
            self._put(db, current)
            return current

    def close(self):
        with self._write() as db:
            for (document,) in db.execute("SELECT document FROM jobs WHERE json_extract(document, '$.status') IN ('queued','running')").fetchall():
                job = json.loads(document)
                job.update(status='interrupted', error='服务关闭，可用冻结输入重试。')
                self._put(db, job)
        self.queue.put(None)

    def _update(self, job_id, generation, **changes):
        with self._write() as db:
            job = self._read(db, job_id)
            if job['status'] != 'running' or job['generation'] != generation:
                return False
            job.update(changes)
            self._put(db, job)
            return True

    def _run(self):
        while (entry := self.queue.get()) is not None:
            job_id, generation = entry
            with self._write() as db:
                job = self._read(db, job_id)
                if job['status'] != 'queued' or job['generation'] != generation:
                    continue
                job.update(status='running')
                self._put(db, job)
            try:
                self._solve(job)
            except APIError as error:
                self._update(job_id, generation, status='failed', error=str(error), errorCode=error.code)
            except Exception:
                LOG.exception('QuTiP job %s failed', job_id)
                self._update(job_id, generation, status='failed', error='本地 QuTiP 求解失败，请查阅 API 日志。', errorCode='QUTIP_SOLVER_FAILURE')

    def _solve(self, job):
        from . import qutip_models
        jid, generation = job['id'], job['generation']
        plan, calibration = job['plan'], job['calibrationSource']
        first = qutip_sources.observations(self.root, calibration['id'], calibration)
        model = qutip_models.calibrate(calibration, first, job['options'])
        model_hash = digest(model)
        if not self._update(jid, generation, model=model, modelHash=model_hash):
            return
        points = []
        for coordinate in plan['axes'][0]['values']:
            points.append(qutip_models.predict_point(plan, model, coordinate))
            if not self._update(jid, generation, predictions=points, completed=len(points)):
                return
        fingerprint = digest({'planHash':job['planHash'], 'modelHash':model_hash, 'predictions':points})
        if not self._update(jid, generation, predictionHash=fingerprint, predictionFrozenAt=now()):
            return
        # Target reads are allowed only after the predictions have been committed.
        observed = qutip_sources.observations(self.root, plan['id'], plan)
        comparison = qutip_models.result_metrics(plan, model, points, observed, readout=job.get('readoutCalibration'))
        self._update(jid, generation, comparison=comparison, status='completed', endedAt=now())
