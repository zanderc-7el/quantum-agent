"""实验输入与展示。支持新配置和旧 comparison/config.json；路径相对配置文件解析。"""
from pathlib import Path
from copy import deepcopy
import json
import os
from .hardware import load_hardware
from .experiments import build_experiment, run_experiments
from .run_store import ACTIVE_RUN, project_root


def experiment_directory(name=None):
    """正式执行使用冻结目录；交互使用 cwd 或可编辑安装项目中的指定实验名。"""
    if os.environ.get('QEC_EXPERIMENT_DIR'):
        return Path(os.environ['QEC_EXPERIMENT_DIR'])
    if (Path.cwd()/'config.json').is_file():
        return Path.cwd()
    root = project_root()
    if root and name and (root/'experiments'/name).is_dir():
        return root/'experiments'/name
    raise FileNotFoundError('请在实验目录打开 notebook，或传入已安装项目中的实验名称')


def load_config(source, *, noise_overrides=None, run_overrides=None, uniform_probability=None):
    """source 为 JSON 路径或 dict。dict 中相对路径以 cwd 解析；路径输入以文件父目录解析。

    每个 cases 项可独立提供 hardware、rules、run；省略时继承顶层。
    source 支持 stim_file、stim_text；无 source 时按表面码设置构建。
    noise_overrides/run_overrides 只修改内存副本，优先于逐案例设置；返回配置同步记录覆盖结果。
    """
    if isinstance(source, dict):
        config, base = deepcopy(source), Path.cwd()
    else:
        path = Path(source).resolve()
        config, base = json.loads(path.read_text(encoding='utf-8-sig')), path.parent
    def hardware(value):
        if isinstance(value, str):
            value = base/value
        return load_hardware(value)
    cases, options = [], []
    entries = config.get('cases', config.get('experiments', []))
    if not entries:
        raise ValueError('配置需要非空 cases 或 experiments 列表')
    seed = config.get('run', {}).get('seed', 20261026)
    for i, entry in enumerate(entries):
        entry = deepcopy(entry)
        hw = hardware(entry.pop('hardware', config.get('hardware')))
        if uniform_probability is not None:
            hw = hw.updated(**dict.fromkeys(hw.values, uniform_probability))
        rules = entry.pop('rules', config.get('rules'))
        if isinstance(rules, str):
            rules = base/rules
        selected = dict(config.get('run', {}), seed=seed+i)
        selected.update(entry.pop('run', {}))
        if noise_overrides is not None:
            hw = hw.updated(**noise_overrides)
        if run_overrides is not None:
            selected.update(deepcopy(run_overrides))
        if noise_overrides is not None or run_overrides is not None or uniform_probability is not None:
            entries[i]['hardware'] = deepcopy(hw.document)
            entries[i]['run'] = deepcopy(selected)
        origin = entry.pop('source', None)
        name = entry.pop('name', None)
        spec = entry.pop('spec', None)
        decoder = entry.pop('decoder', config.get('decoder', 'pymatching'))
        edit_plan = entry.pop('edit_plan', None)
        if isinstance(edit_plan, str):
            edit_plan = json.loads((base/edit_plan).read_text(encoding='utf-8-sig'))
        if origin:
            if origin['kind'] == 'stim_file':
                circuit = base/origin['path']
            elif origin['kind'] == 'stim_text':
                import stim
                circuit = stim.Circuit(origin['text'])
            else:
                raise ValueError('source.kind 只支持 stim_file/stim_text')
            experiment = build_experiment(circuit, hardware=hw, rules=rules, name=name, decoder=decoder, edit_plan=edit_plan)
            if spec:
                experiment.spec = spec
        else:
            experiment = build_experiment(entry, hardware=hw, rules=rules, name=name, decoder=decoder, edit_plan=edit_plan)
        cases.append(experiment)
        options.append(selected)
    return config, cases, options


def execute_config(source, *, output_dir=None, shots=None):
    """从配置运行；每项参数按案例保存。shots 为可选的整组预算覆盖。"""
    from .fault_workflow import read_document, SCHEMA, execute_fault_config
    document, _ = read_document(source)
    if document.get('schema') == 'qec_device_experiment_v1':
        from .extensions.workflow import execute_device_config
        return execute_device_config(source, shots=shots, output_dir=output_dir)
    if document.get('schema') == SCHEMA:
        if output_dir is not None:
            raise ValueError('故障实验请使用 python -m qec_demo.run 生成完整归档；交互调用无需 output_dir')
        return execute_fault_config(source, shots=shots)
    config, cases, options = load_config(source)
    if shots is not None:
        for option in options:
            option['shots'] = shots
    return run_experiments(cases, case_options=options, output_dir=output_dir,
                               experiment_name=config.get('name', 'comparison'))


def save_figures(comparison):
    """只画已有数据；完整归档只能在本次受控运行尚未封存时写图。返回 Figure 列表。"""
    from .fault_workflow import FaultResult
    if isinstance(comparison, FaultResult):
        from .fault_plots import save_fault_figures
        return save_fault_figures(comparison)
    from .comparison_plots import plot_rates, plot_sensitivities
    archive = ACTIVE_RUN.get()
    figures = [plot_rates(comparison)]
    names = ['failure_rates.png']
    if not comparison.sensitivities.empty:
        figures.append(plot_sensitivities(comparison))
        names.append('sensitivities.png')
    if comparison.output_dir is not None:
        if archive is None or archive.path != comparison.output_dir:
            raise ValueError('该运行已封存。请将重新绘制的图另存到新目录；正式运行使用 python -m qec_demo.run')
        for fig, name in zip(figures, names):
            fig.savefig(archive.path/'figures'/name, dpi=160, bbox_inches='tight')
    return figures
