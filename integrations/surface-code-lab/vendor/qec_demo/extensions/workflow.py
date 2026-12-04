"""Additive next-experiment workflow with frozen inputs and existing estimators."""
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import pandas as pd
from .contracts import require_provider
from .device import DeviceSpec, apply_device_timing, Schedule
from .calibration import read_calibration, apply_calibration
from .coherence import coherence_config, apply_coherence
from ..circuit_editor import CircuitDraft, prepare_experiment
from ..experiments import run_experiments, experiment_fingerprint, assert_current_results
from ..workflow import load_config

SCHEMA = 'qec_device_experiment_v1'


def _config_fingerprint(config):
    return hashlib.sha256(json.dumps(config,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def freeze_device_config(source):
    if isinstance(source, dict):
        config, base = deepcopy(source), Path.cwd()
    else:
        path = Path(source).resolve()
        config, base = json.loads(path.read_text(encoding='utf-8-sig')), path.parent
    if config.get('schema') != SCHEMA:
        raise ValueError(f'需要 schema={SCHEMA}')
    allowed = {'schema','name','description','experiment','device','extensions','calibration','coherence'}
    if set(config)-allowed:
        raise ValueError(f'未知新实验配置字段：{set(config)-allowed}')
    extension = config.get('extensions',{})
    if set(extension)-{'noise_provider'}:
        raise ValueError('extensions 当前只接受 noise_provider；其他扩展尚未实现')
    DeviceSpec.from_dict(config['device'])
    if 'coherence' in config:
        config['coherence'] = coherence_config(config['coherence'])
        if config['coherence']['enabled'] and config['device']['mode'] != 'timed':
            raise ValueError('coherence 需要 device.mode=timed')
    exp = config['experiment']
    if len(exp.get('cases',[])) != 1:
        raise ValueError('新标准 v1 每份配置一个案例；扫描请构建多个独立配置')
    # Self-contained inputs avoid cwd-dependent external files in frozen replay.
    for entry in [exp,*exp['cases']]:
        for key in ('hardware','rules','edit_plan'):
            if isinstance(entry.get(key),str):
                raise ValueError(f'新标准中的 {key} 请使用内联对象')
        origin = entry.get('source',{})
        if origin and origin.get('kind') != 'stim_text':
            raise ValueError('自定义电路请用内联 stim_text，或给 prepare_device_experiment 传入 draft')
    calibration = config.get('calibration',{'enabled':False,'rows':[]})
    if set(calibration)-{'enabled','rows','path'} or not isinstance(calibration.get('enabled'),bool):
        raise ValueError('calibration 需要 enabled 布尔值，以及 rows 或 path')
    if 'rows' in calibration and 'path' in calibration:
        raise ValueError('calibration.rows 与 path 二选一')
    rows = read_calibration(base/calibration['path']) if 'path' in calibration else read_calibration(calibration.get('rows',[]))
    config['calibration'] = dict(enabled=calibration['enabled'],rows=rows)
    return config


@dataclass
class PreparedDeviceExperiment:
    config: dict
    base_draft: CircuitDraft
    draft: CircuitDraft
    experiment: object
    schedule: Schedule
    calibration: pd.DataFrame
    run_options: dict
    draft_fingerprint: str
    model_fingerprint: str
    config_fingerprint: str
    coherence: pd.DataFrame

    def assert_current(self):
        if self.draft.fingerprint() != self.draft_fingerprint:
            raise ValueError('准备后的草稿已修改；请从 base_draft 重新 prepare_device_experiment')
        if experiment_fingerprint(self.experiment) != self.model_fingerprint:
            raise ValueError('准备后的模型已修改；请重新准备实验')
        if _config_fingerprint(self.config) != self.config_fingerprint:
            raise ValueError('准备后的配置已修改；请重新准备实验')


def prepare_device_experiment(source, *, draft=None):
    """Compile without sampling; call again after gate/device/calibration edits."""
    config = freeze_device_config(source)
    _, cases, options = load_config(config['experiment'])
    require_provider(config.get('extensions',{}).get('noise_provider','independent_pauli'),options[0].get('methods',['diff','fd']))
    base = prepare_experiment(cases[0] if draft is None else draft)
    if draft is not None:
        config['experiment']['cases'] = [dict(name=base.document['name'],
            source=dict(kind='stim_text',text=str(base.ideal_circuit())),
            spec=deepcopy(base.document['spec']),edit_plan=deepcopy(base.document),
            hardware=deepcopy(base.document['hardware']),rules=deepcopy(base.document['rules']),
            decoder=base.document['decoder'],run=deepcopy(options[0]))]
    timed, schedule = apply_device_timing(base,config['device'])
    rows = config['calibration']['rows'] if config['calibration']['enabled'] else []
    calibrated, bindings = apply_calibration(timed,rows,mode=config['device']['mode'])
    coherence = pd.DataFrame()
    if config.get('coherence', {}).get('enabled'):
        if set(bindings.site_id) & set(schedule.waits.site_id):
            raise ValueError('coherence 替换等待噪声，不能同时给等待位置绑定概率标定；请标定门或读出')
        calibrated, coherence = apply_coherence(calibrated, schedule, config['coherence'])
        schedule.waits['reference_ns'] = config['coherence']['reference_ns']
        schedule.waits['duration'] = schedule.waits.duration_ns / config['coherence']['reference_ns']
        schedule.waits['probability_semantics'] = 'independent_X_event; see coherence.csv for Y/Z'
    exp = calibrated.compile()
    used = set(exp.used_parameters)
    requested = options[0].get('parameters')
    if requested is not None and set([requested] if isinstance(requested,str) else requested)-used:
        raise ValueError('run.parameters 包含未使用参数；局部标定后请检查 parameter_table')
    if config['device']['mode']=='timed' and len(schedule.waits):
        resolved = exp.noise_sites().set_index('site_id')
        schedule.waits['parameter'] = schedule.waits.site_id.map(resolved.parameter)
        schedule.waits['p'] = schedule.waits.site_id.map(resolved.p)
    result = PreparedDeviceExperiment(config,base,calibrated,exp,schedule,bindings,
                                      deepcopy(options[0]),calibrated.fingerprint(),
                                      experiment_fingerprint(exp),_config_fingerprint(config),coherence)
    return result


def export_prepared(prepared, directory):
    """Write a new inspection bundle; never overwrite prior runs or user files."""
    prepared.assert_current()
    target = Path(directory)
    target.mkdir(parents=True,exist_ok=False)
    (target/'config.frozen.json').write_text(json.dumps(prepared.config,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    prepared.draft.save(target/'edit_plan.json')
    for name, table in [('operations',prepared.schedule.operations),('waits',prepared.schedule.waits),
                        ('layers',prepared.schedule.layers),('calibration',prepared.calibration),
                        ('noise_sites',prepared.experiment.noise_sites())]:
        table.to_csv(target/(name+'.csv'),index=False,encoding='utf-8-sig')
    if len(prepared.coherence):
        prepared.coherence.to_csv(target/'coherence.csv',index=False,encoding='utf-8-sig')
    (target/'noisy.stim').write_text(str(prepared.experiment.circuit),encoding='utf8')
    return target


def budget_table(comparison):
    """Signed local budgets p*dP_L/dp, not additive fractions of failures."""
    from ..error_budget import circuit_budget_table
    return circuit_budget_table(comparison)


def run_prepared(prepared, *, shots=None, output_dir=None):
    """Use the existing fixed-decoder Diff/FD; no alternate proxy estimator."""
    from ..run_store import ACTIVE_RUN, RunArchive
    prepared.assert_current()
    options = deepcopy(prepared.run_options)
    if shots is not None: options['shots'] = shots
    require_provider(prepared.config.get('extensions',{}).get('noise_provider','independent_pauli'),options.get('methods',['diff','fd']))
    archive = ACTIVE_RUN.get()
    owned = archive is None and output_dir is not None
    token = None
    if owned:
        archive = RunArchive(output_dir,prepared.config['name'])
        token = ACTIVE_RUN.set(archive)
    try:
        if archive:
            export_prepared(prepared,archive.path/'inputs/device')
        result = run_experiments([prepared.experiment],case_options=[options],experiment_name=prepared.config['name'])
        if archive:
            budget_table(result).to_csv(archive.path/'data/device_error_budget.csv',index=False,encoding='utf-8-sig')
        if owned: archive.finish()
        return result
    except BaseException as exc:
        if owned: archive.finish('failed',exc)
        raise
    finally:
        if token is not None: ACTIVE_RUN.reset(token)


def execute_device_config(source, *, shots=None, output_dir=None):
    return run_prepared(prepare_device_experiment(source),shots=shots,output_dir=output_dir)
