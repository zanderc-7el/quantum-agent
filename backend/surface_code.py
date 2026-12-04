"""Run the bundled surface-code simulator in its own local Python environment."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import subprocess
import threading

from .common import APIError, dumps


VIEWS = {'layout', 'circuit', 'noise-positions'}
OPERATIONS = VIEWS | {'simulate', 'replay', 'sites', 'local-study', 'round-scan'}
VIEW_SLOTS = threading.BoundedSemaphore(2)
COMPUTE_SLOTS = threading.BoundedSemaphore(2)


def engine_dir(root):
    return Path(root) / 'integrations' / 'surface-code-lab'


def worker_python(root):
    relative = 'Scripts/python.exe' if os.name == 'nt' else 'bin/python'
    return engine_dir(root) / '.venv' / relative


def baseline(root):
    template = json.loads((engine_dir(root) / 'config' / 'd3_rotated.json').read_text(encoding='utf-8-sig'))
    case = template['cases'][0]
    return {'config': {'basis': case['basis'], 'distance': case['distance'], 'rounds': case['rounds'],
                       'shots': 20_000, 'seed': template['run']['seed'], 'noise': template['hardware']['parameters']}}


def calculate(root, operation, data):
    if operation not in OPERATIONS:
        raise APIError('NOT_FOUND', '没有此表面码计算接口', 404)
    if not isinstance(data, dict):
        raise APIError('SURFACE_CODE_INPUT', '需要 JSON 参数对象')
    if operation != 'simulate' and not isinstance(data.get('config'), dict):
        raise APIError('SURFACE_CODE_INPUT', '需要当前仿真配置')
    try:
        payload = dumps(data).encode('utf-8')
    except (ValueError, TypeError) as exc:
        raise APIError('SURFACE_CODE_INPUT', '参数无效') from exc
    if len(payload) > 65_536:
        raise APIError('SURFACE_CODE_INPUT', '仿真请求超过 64 KiB', 413)
    directory = engine_dir(root)
    executable = worker_python(root)
    if not executable.is_file():
        raise APIError('SURFACE_CODE_ENV', '请先安装表面码模块的 Python 环境', 503)
    preview = operation in VIEWS
    slots = VIEW_SLOTS if preview else COMPUTE_SLOTS
    if not slots.acquire(timeout=12 if preview else 0):
        raise APIError('SURFACE_CODE_BUSY', '已有两项计算在运行，请稍后重试', 429)
    try:
        env = {**os.environ, 'MPLBACKEND': 'Agg', 'MPLCONFIGDIR': str(directory / '.venv' / 'mpl-cache')}
        try:
            process = subprocess.run(
                [str(executable), '-I', '-B', '-X', 'utf8', str(directory / 'worker.py'), operation],
                input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                cwd=directory, env=env, timeout=900, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        except subprocess.TimeoutExpired as exc:
            raise APIError('SURFACE_CODE_TIMEOUT', '计算超时，请缩小电路或采样规模后重试', 504) from exc
        except OSError as exc:
            raise APIError('SURFACE_CODE_ENV', '表面码计算进程无法启动，请检查模块的 Python 环境', 503) from exc
        if process.returncode == 2:
            raise APIError('SURFACE_CODE_INPUT', json.loads(process.stdout)['message'])
        if process.returncode:
            logging.error('Surface-code %s exited with %s: %s', operation, process.returncode,
                          process.stderr.decode('utf-8', errors='replace')[-2500:])
            if process.returncode == 3:
                raise APIError('SURFACE_CODE_ENV', '表面码计算依赖未就绪，请检查模块的 Python 环境', 503)
            raise APIError('SURFACE_CODE_FAILED', '表面码计算失败，请查看本地服务日志', 500)
        return json.loads(process.stdout)
    finally:
        slots.release()
