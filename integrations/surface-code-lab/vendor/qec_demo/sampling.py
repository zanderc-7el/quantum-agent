"""NumPy/Stim 采样、原始记录与失败判据；backend 必须由调用者明确传入。"""
from dataclasses import dataclass
from collections.abc import Mapping
import numpy as np
from .models import as_binary, fault_array, propagate_faults, parameter_vector


@dataclass
class ShotBatch:
    '一次采样的数据容器。每行是一个 shot；保留 faults、syndrome、truth、prediction、residual、fail。'
    faults: np.ndarray
    syndrome: np.ndarray
    truth: np.ndarray
    prediction: np.ndarray
    residual: np.ndarray
    fail: np.ndarray


def any_target_failure(truth, prediction):
    return np.any(truth != prediction, axis=1)


def decode_batch(faults, syndrome, truth, decoder, failure_rule=any_target_failure):
    '用 decoder 解码已有记录。三个数据矩阵为二维 0/1 数组；failure_rule 返回每 shot 一个布尔值。'
    faults = as_binary(faults, 'faults')
    syndrome = as_binary(syndrome, 'syndrome')
    truth = as_binary(truth, 'truth')
    prediction = as_binary(decoder(syndrome), 'decoder output')
    if prediction.shape != truth.shape:
        raise ValueError('解码器输出形状必须与 truth 相同')
    fail = np.asarray(failure_rule(truth, prediction), dtype=bool)
    if fail.shape != (len(faults),):
        raise ValueError('failure_rule 必须为每 shot 输出一个布尔值')
    return ShotBatch(faults, syndrome, truth, prediction, truth ^ prediction, fail)


def evaluate_faults(model, faults, decoder, failure_rule=any_target_failure):
    '从二维故障数组或带 event 列名的 DataFrame 构建 ShotBatch。decoder 接收 syndrome 数组，返回二维预测。'
    faults = fault_array(model, faults)
    syndrome, truth = propagate_faults(model, faults)
    return decode_batch(faults, syndrome, truth, decoder, failure_rule)


def make_stim_dem(model, p):
    import stim
    w, _ = model.probabilities(p)
    dem = stim.DetectorErrorModel()
    for e, probability in enumerate(w):
        targets = [stim.target_relative_detector_id(int(j))
                   for j in np.flatnonzero(model.syndrome_response[e])]
        targets += [stim.target_logical_observable_id(int(a))
                    for a in np.flatnonzero(model.target_response[e])]
        # 不合并同响应事件；error[e]、faults[:, e]、w[e]、J[e, :] 必须同序。
        dem.append(stim.DemInstruction('error', [float(probability)], targets,
                                       tag=str(model.events.iloc[e]['event'])))
    # 显式声明列数，保留可能不被任何故障翻转的输出列。
    for j in range(len(model.syndrome_names)):
        dem.append('detector', [], [stim.target_relative_detector_id(j)])
    for a in range(len(model.target_names)):
        dem.append('logical_observable', [], [stim.target_logical_observable_id(a)])
    if dem.num_errors != len(model.events):
        raise ValueError('DEM error 数量与原始故障表不一致')
    return dem


def stim_seed(seed):
    # FD 的独立子流是 SeedSequence；Stim 需要一个 64 位整数。
    sequence = seed if isinstance(seed, np.random.SeedSequence) else np.random.SeedSequence(seed)
    return int(sequence.generate_state(1, dtype=np.uint64)[0])


def simulate(model, p, decoder, shots, seed, failure_rule=any_target_failure, *, backend):
    '采样并返回 ShotBatch。p 支持向量/dict/Series；shots 为整数；seed 为整数、SeedSequence 或 None；必须显式指定 backend="numpy" 或 "stim"。'
    if not isinstance(shots, (int, np.integer)) or shots < 2:
        raise ValueError('shots 必须是 >=2 的整数')
    if backend == 'numpy':
        w, _ = model.probabilities(p)
        faults = (np.random.default_rng(seed).random((shots, len(w))) < w).astype(np.uint8)
        syndrome, truth = propagate_faults(model, faults)
    elif backend == 'stim':
        dem = make_stim_dem(model, p)
        sampler = dem.compile_sampler(seed=stim_seed(seed))
        detector_data, obs_data, error_data = sampler.sample(shots=shots, return_errors=True)
        faults = error_data.astype(np.uint8)
        syndrome = detector_data.astype(np.uint8)
        truth = obs_data.astype(np.uint8)
        expected_shapes = [(shots, len(model.events)), (shots, len(model.syndrome_names)),
                           (shots, len(model.target_names))]
        if [a.shape for a in (faults, syndrome, truth)] != expected_shapes:
            raise ValueError('Stim 输出列数与模型定义不一致')
    else:
        raise ValueError('backend 只能是 numpy 或 stim')
    return decode_batch(faults, syndrome, truth, decoder, failure_rule)


def load_recorded_faults(source, model, p):
    """读取 NPZ 文件（str/Path）或记录字典；返回按当前模型排列的故障数组。

    记录须有 faults、event_names、parameter_names、parameter_values 四项。
    数组/列表均可。名称顺序可以不同，会按标签对齐；缺失/重复名称和生成概率不符会报错。
    当前 p 同样支持向量、字典或 Series。不会修改传入的记录。
    """
    def read(data):
        required = {'faults', 'event_names', 'parameter_names', 'parameter_values'}
        if not required.issubset(data):
            raise ValueError(f'记录缺少字段：{sorted(required - set(data))}')
        events = tuple(data['event_names'])
        parameters = tuple(data['parameter_names'])
        expected = tuple(model.events['event'])
        if len(set(events)) != len(events) or set(events) != set(expected):
            raise ValueError('外部故障名称必须恰好对应模型，且无重复')
        if len(set(parameters)) != len(parameters) or set(parameters) != set(model.parameter_names):
            raise ValueError('外部参数名称必须恰好对应模型，且无重复')
        values = parameter_vector(data['parameter_values'], parameters)
        generated_p = parameter_vector(dict(zip(parameters, values)), model.parameter_names)
        if not np.array_equal(generated_p, parameter_vector(p, model.parameter_names)):
            raise ValueError('外部数据生成参数与当前参数不同，不能直接复用 score')
        faults = as_binary(data['faults'], 'imported faults')
        if faults.shape[1] != len(events):
            raise ValueError('外部故障列数与列名数量不同')
        return faults[:, [events.index(name) for name in expected]]
    if isinstance(source, Mapping):
        return read(source)
    with np.load(source, allow_pickle=False) as data:
        return read(data)


def first_target_failure(truth, prediction):
    return truth[:, 0] != prediction[:, 0]
