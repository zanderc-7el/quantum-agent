"""Bell/d3 故障模型的实验配置、结果整理与归档；估计公式仍在 estimators。

此入口不把旧模型转换成门级噪声模型：保留基准点训练的固定 MAP 解码器。
"""
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
import json
import os
import numpy as np
import pandas as pd
from . import config, models, decoders, sampling, estimators
from .run_store import ACTIVE_RUN, dump

SCHEMA = 'qec_fault_experiment_v1'


def read_document(source):
    """dict/Mapping、JSON 文本或 UTF-8 字节、str/Path 文件路径 → (副本, 基准目录)。

    文件中的相对路径以文件所在目录为准；字典/JSON 文本中以 cwd 为准。
    不执行配置中的 Python 代码。概率表另支持命名 Series，见 read_error_config。
    """
    if isinstance(source, Mapping):
        return deepcopy(dict(source)), Path.cwd()
    if isinstance(source, bytes):
        value, base = json.loads(source.decode('utf-8-sig')), Path.cwd()
    elif isinstance(source, str) and source.lstrip('\ufeff \r\n\t').startswith(('{', '[')):
        value, base = json.loads(source.lstrip('\ufeff')), Path.cwd()
    else:
        path = Path(source).resolve()
        value, base = json.loads(path.read_text(encoding='utf-8-sig')), path.parent
    if not isinstance(value, dict):
        raise ValueError('实验配置必须是 JSON 对象')
    return value, base


def load_fault_config(source, *, shots=None):
    """读入并解析全部默认值；不采样、不绘图、不写文件。

    source 格式见 read_document。error_model 可为路径、完整概率配置、简写字典、
    JSON 文本或命名 Series；额外概率保留但不参与本模型。shots 为可选整数覆盖。
    返回自包含配置，外部概率文件已内联，适合归档/迁移。
    """
    cfg, base = read_document(source)
    requested_decoder = cfg.get('decoder', 'fixed_map_at_baseline')
    requested_failure = cfg.get('failure_rule', 'any_target')
    if cfg.get('schema') != SCHEMA:
        raise ValueError(f'故障实验需要 schema={SCHEMA}')
    model = dict(cfg.get('model', {}))
    kind = model.get('kind')
    if kind not in ('bell', 'd3'):
        raise ValueError('model.kind 只支持 bell 或 d3')
    allowed = {'kind', 'rounds'} if kind == 'bell' else {'kind'}
    if set(model) - allowed:
        raise ValueError(f'当前模型不支持这些设置：{sorted(set(model)-allowed)}')
    if kind == 'bell':
        rounds = model.setdefault('rounds', 2)
        if isinstance(rounds, bool) or not isinstance(rounds, (int, np.integer)) or not 1 <= rounds <= 3:
            raise ValueError('精确 Bell 示例只支持 1..3 轮（每轮 6 个故障）')
    names = config.BELL_PARAMETER_NAMES if kind == 'bell' else ('p_X', 'p_Z')
    error = cfg['error_model']
    if isinstance(error, (str, Path)) and not str(error).lstrip('\ufeff \r\n\t').startswith('{'):
        error = base/error
    cfg['error_model'] = config.read_error_config(error)
    _, p = config.load_error_config(cfg['error_model'], names)
    run = dict(backend='stim', shots=120_000, seed=20261022,
               fd_step_fraction=.1, save_raw_shots=True)
    if set(cfg.get('run', {})) - set(run):
        raise ValueError('run 存在未支持的选项，请参阅实验 README')
    run.update(cfg.get('run', {}))
    if shots is not None:
        run['shots'] = shots
    def integer(value, label, minimum):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < minimum:
            raise ValueError(f'{label} 必须为 >= {minimum} 的整数')
    integer(run['shots'], 'shots', 4*len(names))
    integer(run['seed'], 'seed', 0)
    if run['backend'] not in ('numpy', 'stim'):
        raise ValueError('backend 只支持 numpy/stim')
    if not isinstance(run['save_raw_shots'], bool):
        raise ValueError('save_raw_shots 需要布尔值')
    def step(value):
        if not np.isscalar(value) or not np.isfinite(value) or value <= 0 or np.any(p*(1-value) <= 0) or np.any(p*(1+value) >= 1):
            raise ValueError('FD 步长必须为正，且所有 p±h 严格位于 (0,1)')
    step(run['fd_step_fraction'])
    studies = dict(step_fractions=[], repeats=0, repeat_shots=12_000,
                   scan_scales=[], scan_shots=12_000)
    if set(cfg.get('studies', {})) - set(studies):
        raise ValueError('studies 存在未支持的选项')
    studies.update(cfg.get('studies', {}))
    integer(studies['repeats'], 'repeats', 0)
    if studies['repeats'] == 1:
        raise ValueError('重复实验须为 0（关闭）或 >=2 次')
    integer(studies['repeat_shots'], 'repeat_shots', 4*len(names))
    integer(studies['scan_shots'], 'scan_shots', 2)
    for fraction in studies['step_fractions']:
        step(fraction)
    for scale in studies['scan_scales']:
        if not np.isfinite(scale) or np.any(p*scale <= 0) or np.any(p*scale >= 1):
            raise ValueError('扫描概率必须严格位于 (0,1)')
    cfg.update(name=cfg.get('name', f'{kind}_diff_fd'), model=model, run=run,
               studies=studies, decoder='fixed_map_at_baseline', failure_rule='any_target')
    # 目前只有这一种解码/失败语义，拒绝偷偷忽略的其他要求。
    for key, requested in [('decoder', requested_decoder), ('failure_rule', requested_failure)]:
        if requested != cfg[key]:
            raise ValueError(f'当前仅支持 {key}={cfg[key]}')
    return cfg


@dataclass
class FaultExperiment:
    config: dict
    model: models.FaultModel
    p: np.ndarray
    decoder: object
    configurations: tuple | None
    exact_at: object
    output_dir: Path | None = None


def prepare_fault_experiment(source, *, shots=None):
    """配置 → 模型、精确分布、固定 MAP 解码器；不生成 Monte Carlo 样本。

    <=20 个事件保留逐故障枚举；更多事件直接累积输出分布，configurations 为 None。

    正式运行先保存实际配置；交互调用只返回对象。CLI --shots 优先于配置，
    覆盖主比较与 FD 步长研究的单次预算；重复/扫描预算仍由 studies 指定。
    """
    override = os.environ.get('QEC_SHOTS_OVERRIDE')
    cfg = load_fault_config(source, shots=int(override) if override else shots)
    archive = ACTIVE_RUN.get()
    if archive:
        archive.capture_config(cfg)
    names = config.BELL_PARAMETER_NAMES if cfg['model']['kind'] == 'bell' else ('p_X', 'p_Z')
    _, p = config.load_error_config(cfg['error_model'], names)
    model = (models.make_bell_model(cfg['model']['rounds'], names)
             if cfg['model']['kind'] == 'bell' else models.make_d3_model(names, *models.d3_checks()))
    configurations = models.enumerate_model(model) if len(model.events) <= 20 else None
    decoder = decoders.fit_exact_map(model, p, configurations)
    return FaultExperiment(cfg, model, p, decoder, configurations,
        estimators.exact_reference(model, decoder), archive.path if archive else None)


def combine_estimates(parameter_names, diff, fd, exact):
    """只整理已有结果，不重跑：名称序列 + 两个估计器结果字典 + 精确参考字典 → DataFrame。"""
    reference = dict(zip(parameter_names, exact['gradient']))
    frames = []
    for method, result in [('DIFF', diff), ('FD', fd)]:
        table = result['table'].copy()
        table['method'] = method
        table['exact'] = table['parameter'].map(reference)
        table['error'] = table['estimate'] - table['exact']
        frames.append(table)
    return pd.concat(frames, ignore_index=True)


def convergence_table(contributions, parameter_names, exact, points=40):
    """已有 [shots, parameters] 贡献数组 → 前缀样本均值/标准误差；不重新采样。

    点之间共享样本，不是独立重复实验。包含全部成功样本的零贡献。
    """
    y = np.asarray(contributions, dtype=float)
    rows = []
    for n in np.unique(np.geomspace(2, len(y), points).astype(int)):
        mean, se = y[:n].mean(axis=0), y[:n].std(axis=0, ddof=1)/np.sqrt(n)
        rows.extend(dict(shots=int(n), parameter=k, estimate=mean[i], se=se[i], exact=exact['gradient'][i])
                    for i, k in enumerate(parameter_names))
    return pd.DataFrame(rows)


@dataclass
class FaultResult:
    experiment: FaultExperiment
    rates: pd.DataFrame
    sensitivities: pd.DataFrame
    tables: dict = field(default_factory=dict)
    output_dir: Path | None = None


def collect_results(exp, batch, diff, fd, exact, *, studies=None, walkthrough=None):
    """整理已有计算，正式运行时保存；不采样、不绘图。

    studies/walkthrough 为 {文件名: DataFrame}，保存为 data 下的 CSV。
    diff、fd 保持独立调用；此函数不会再次执行它们。
    """
    table = combine_estimates(exp.model.parameter_names, diff, fd, exact)
    rates = pd.DataFrame([dict(target=name, **estimators.binary_rate(values)) for name, values in
        [('any_target', batch.fail), *zip(exp.model.target_names, batch.residual.T)]])
    budget = pd.DataFrame([
        dict(method='DIFF', requested=exp.config['run']['shots'], used=diff['shots'], unused=0),
        dict(method='FD', requested=exp.config['run']['shots'], used=fd['shots'], unused=fd['unused_shots'])])
    tables = dict(comparison=table, rates=rates, budget=budget,
                  events=models.event_mapping(exp.model, exp.p),
                  parameters=config.error_parameter_table(exp.config['error_model'], exp.model.parameter_names),
                  convergence=convergence_table(diff['contributions'], exp.model.parameter_names, exact))
    tables.update(studies or {})
    tables.update(walkthrough or {})
    result = FaultResult(exp, rates, table, tables, exp.output_dir)
    if exp.output_dir is None:
        return result
    archive = ACTIVE_RUN.get()
    if archive is None or archive.path != exp.output_dir or archive.manifest['status'] != 'running':
        raise ValueError('只能写入本次未封存的运行记录')
    out = archive.path
    for name, frame in tables.items():
        if Path(name).name != name or name in ('.', '..') or '/' in name or '\\' in name:
            raise ValueError('结果表名称必须是普通文件名')
        frame.to_csv(out/'data'/f'{name}.csv', index=False)
    dump(out/'data/exact.json', exact)
    dump(out/'data/budget.json', dict(main=budget.to_dict('records'), studies=exp.config['studies'],
        note='研究循环另外消耗预算；精确枚举不计为实验 shots。FD 均分取整，剩余预算未使用。'))
    np.savez_compressed(out/'data/diff.npz', contributions=diff['contributions'],
                        covariance=diff['covariance'], score_mean=diff['score_mean'])
    np.savez_compressed(out/'inputs/model.npz', syndrome_response=exp.model.syndrome_response,
                        target_response=exp.model.target_response, decoder_table=exp.decoder.table)
    if exp.config['run']['save_raw_shots']:
        np.savez_compressed(out/'data/raw_shots.npz', **vars(batch),
            event_names=exp.model.events['event'].to_numpy(dtype=str),
            parameter_names=np.array(exp.model.parameter_names), parameter_values=exp.p)
    if exp.config['run']['backend'] == 'stim':
        (out/'inputs/circuits/fault_model.dem').write_text(str(sampling.make_stim_dem(exp.model, exp.p)), encoding='utf-8')
    return result


def execute_fault_config(source, *, shots=None):
    """配置执行/复跑入口，和 notebook 使用相同基础函数。图像由独立 save_figures 处理。"""
    from .fault_studies import run_studies
    exp = prepare_fault_experiment(source, shots=shots)
    run = exp.config['run']
    batch = sampling.simulate(exp.model, exp.p, exp.decoder, run['shots'], run['seed'], backend=run['backend'])
    diff = estimators.estimate_diff(exp.model, exp.p, batch)
    fd = estimators.estimate_fd(exp.model, exp.p, exp.decoder, run['shots'],
        run['fd_step_fraction'], run['seed']+1, backend=run['backend'])
    exact = exp.exact_at(exp.p)
    from .error_budget import add_error_budget
    result = collect_results(exp, batch, diff, fd, exact, studies=run_studies(exp, exact))
    return add_error_budget(result)
