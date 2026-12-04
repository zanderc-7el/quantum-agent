"""运行归档。路径接受 str/Path；JSON 保存实际值，不执行配置中的文字公式。"""
from contextvars import ContextVar
from datetime import datetime
from importlib import metadata
from pathlib import Path
import hashlib
import json
import os
import platform
import re
import sys
import traceback
import uuid
import zipfile

ACTIVE_RUN = ContextVar('qec_active_run', default=None)


def dump(path, value):
    """原子写 JSON；不允许 NaN。path 为 str/Path，value 为 JSON 可序列化对象。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    def convert(item):
        import numpy as np
        if isinstance(item, np.ndarray):
            return item.tolist()
        if isinstance(item, np.generic):
            return item.item()
        if isinstance(item, Path):
            return str(item)
        raise TypeError(f'不支持的 JSON 值：{type(item).__name__}')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False,
                                    default=convert)+'\n', encoding='utf-8')
    temporary.replace(path)


def slug(value):
    return re.sub(r'[^\w.-]+', '_', str(value)).strip('.') or 'experiment'


def now():
    return datetime.now().astimezone().isoformat()


def project_root():
    """可编辑安装时定位项目；轮子安装时返回 None，不猜测用户目录。"""
    for parent in Path(__file__).resolve().parents:
        if (parent/'pyproject.toml').is_file() and (parent/'experiments').is_dir():
            return parent
    return None


def environment():
    from . import __version__
    packages = {}
    for dist in metadata.distributions():
        name = dist.metadata.get('Name')
        if name:
            packages[name] = dist.version
    return dict(python=sys.version, executable=sys.executable, platform=platform.platform(),
                qec_source_version=__version__,
                packages=dict(sorted(packages.items())))


def snapshot_code(destination, experiment_dir=None):
    """保存库和实验工作文件；排除 history/旧 runs，避免把历史记录再次打包。"""
    root, package = project_root(), Path(__file__).resolve().parent
    excluded = {'__pycache__', '.ipynb_checkpoints', '.git', '.venv', 'history', 'runs', 'results', 'analysis_runs'}
    destination = Path(destination).resolve()
    output_root = destination.parent.parent
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as archive:
        def add_tree(source, prefix):
            source = source.resolve()
            for folder, directories, filenames in os.walk(source):
                folder = Path(folder)
                # 在遍历之前剪枝；大量历史文件也不会被逐一访问。
                directories[:] = sorted(name for name in directories if name not in excluded
                    and not (folder/name).is_symlink()
                    and (folder/name).resolve() not in (destination.parent, output_root))
                for name in sorted(filenames):
                    path = folder/name
                    if not path.is_symlink() and path.suffix != '.pyc' and path.resolve() != destination:
                        archive.write(path, (Path(prefix)/path.relative_to(source)).as_posix())
        add_tree(package, 'src/qec_demo')
        if root:
            archive.write(root/'pyproject.toml', 'pyproject.toml')
            if (root/'configs').is_dir():
                add_tree(root/'configs', 'configs')
        if experiment_dir is not None:
            add_tree(Path(experiment_dir), 'experiments/working')


class RunArchive:
    """一个运行目录。构造时冻结代码；finish 后不再允许添加计算批次。

    output_dir 为直接存放时间目录的 history 路径，不额外追加实验名。
    name 仅用于记录实验名称。notebook 为可选的已保存 ipynb 路径。
    mode='notebook' 表示受控完整执行，'interactive' 仅能证明计算输入，不能证明编辑器内核历史。
    """
    def __init__(self, output_dir, name, *, notebook=None, experiment_dir=None, mode='interactive'):
        identifier = datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
        self.path = Path(output_dir).resolve()/identifier
        self.path.mkdir(parents=True, exist_ok=False)
        for folder in ['inputs/circuits', 'notebooks', 'data', 'figures']:
            (self.path/folder).mkdir(parents=True)
        self.manifest = dict(schema='qec_run_v1', run_id=identifier, experiment=name,
                             started_at=now(), status='running', mode=mode,
                             notebook_source='missing', notebook_executed='missing',
                             note='源码/环境快照支持追溯；逐样本一致还取决于依赖版本、平台及 batch_size。')
        dump(self.path/'manifest.json', self.manifest)
        (self.path/'execution.log').write_text('Run started: '+now()+'\n', encoding='utf-8')
        try:
            snapshot_code(self.path/'source.zip', experiment_dir)
            dump(self.path/'environment.json', environment())
            if notebook is not None:
                notebook = Path(notebook)
                (self.path/'notebooks/source.ipynb').write_bytes(notebook.read_bytes())
                self.manifest['notebook_source'] = 'saved_file_snapshot'
            if experiment_dir is not None and (Path(experiment_dir)/'config.json').is_file():
                (self.path/'inputs/config.original.json').write_bytes((Path(experiment_dir)/'config.json').read_bytes())
            dump(self.path/'manifest.json', self.manifest)
        except BaseException as exc:
            self.finish('failed', exc)
            raise

    @classmethod
    def attach(cls, path):
        obj = cls.__new__(cls)
        obj.path = Path(path).resolve()
        obj.manifest = json.loads((obj.path/'manifest.json').read_text(encoding='utf-8'))
        if obj.manifest['status'] != 'running':
            raise ValueError('运行已结束；请创建新的运行记录')
        return obj

    def capture_config(self, config):
        """采样前保存自包含的实际配置；供故障模型等非门级实验复用归档容器。"""
        path = self.path/'inputs/config.resolved.json'
        if self.manifest.get('status') != 'running' or path.exists():
            raise ValueError('一次归档只允许一个计算批次，且必须尚未封存')
        dump(path, config)

    def capture_inputs(self, built, options):
        """每个案例独立保存硬件、噪声规则、实际参数和理想电路；采样前调用。"""
        config_path = self.path/'inputs/config.resolved.json'
        if config_path.exists():
            raise ValueError('一次归档只允许一个比较批次；请把所有案例传入同一次 run_experiments')
        cases = []
        for index, (exp, settings) in enumerate(zip(built, options)):
            key = f'{index+1:02d}_{slug(exp.name)}'
            relative = f'circuits/{key}.stim'
            (self.path/'inputs'/relative).write_text(str(exp.ideal_circuit), encoding='utf-8')
            cases.append(dict(name=exp.name, spec=exp.spec,
                source=dict(kind='stim_file', path=relative), hardware=exp.hardware.document,
                rules=exp.noisy.rules.to_dict(), decoder=exp.decoder.kind, run=settings))
            if exp.edit_plan is not None:
                edit_relative = f'circuits/{key}.edit.json'
                dump(self.path/'inputs'/edit_relative, exp.edit_plan)
                cases[-1]['edit_plan'] = edit_relative
        dump(config_path, dict(schema='qec_experiment_v1', name=self.manifest['experiment'], cases=cases))
        dump(self.path/'inputs/hardware.json', {c['name']: c['hardware'] for c in cases})

    def finish(self, status='completed', error=None):
        if status not in ('completed', 'failed'):
            raise ValueError('status 必须为 completed/failed')
        if self.manifest.get('status') != 'running':
            raise ValueError('运行已结束，禁止再次封存')
        self.manifest.update(status=status, finished_at=now())
        if error is not None:
            self.manifest['error'] = f'{type(error).__name__}: {error}'
            with (self.path/'execution.log').open('a', encoding='utf-8') as stream:
                stream.write(''.join(traceback.format_exception(error)))
        if (self.path/'notebooks/executed.ipynb').is_file():
            self.manifest['notebook_executed'] = 'captured'
        readme = f"# {self.manifest['experiment']}\n\n运行：{self.manifest['run_id']}\n\n状态：{status}\n\n"
        readme += '输入见 inputs/config.resolved.json（若构建前失败可能尚未生成）；数据在 data，图在 figures。\n\n'
        readme += f"notebook：{self.manifest['notebook_executed']}；执行方式：{self.manifest['mode']}。\n\n"
        readme += '复跑：`python -m qec_demo.run --replay "本目录完整路径"`；默认使用本目录 source.zip 中的代码。\n'
        (self.path/'README.md').write_text(readme, encoding='utf-8')
        with (self.path/'execution.log').open('a', encoding='utf-8') as stream:
            stream.write(f'Run {status}: {now()}\n')
        self.manifest['files'] = {p.relative_to(self.path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(self.path.rglob('*')) if p.is_file() and p.name != 'manifest.json'}
        dump(self.path/'manifest.json', self.manifest)


def verify_archive(path):
    """校验归档文件；旧结果缺快照时明确拒绝假装完整复跑。"""
    path = Path(path).resolve()
    manifest = json.loads((path/'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('schema') != 'qec_run_v1' or not manifest.get('files'):
        raise ValueError('历史记录没有完整源码/校验清单；只能按记录重建实验，不能声称原样复现')
    for relative, digest in manifest['files'].items():
        target = (path/relative).resolve()
        if not target.is_relative_to(path) or not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise ValueError(f'归档文件缺失或已变化：{relative}')
    return manifest
