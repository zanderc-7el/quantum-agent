"""Rotated surface-code memory experiments using the supplied qec_demo engine."""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor"))

from qec_demo.error_budget import circuit_result_budget
from qec_demo.experiments import build_experiment, run_experiment, surface_circuit
from noise_controls import advanced, apply_advanced, grouped_result, normalize_advanced, twirled_wait

BASELINE = ROOT / "config" / "d3_rotated.json"
PARAMETERS = ("p_1q", "p_2q", "p_idle", "p_measure_idle", "p_measure", "p_reset")
LIMITS = dict(zip(PARAMETERS, (0.75, 15 / 16, 0.75, 0.75, 1.0, 1.0)))


def _object(value, name, keys):
    if not isinstance(value, dict):
        raise ValueError(f"{name} 必须是对象")
    unknown = set(value) - set(keys)
    if unknown:
        raise ValueError(f"{name} 含未知字段 {', '.join(sorted(unknown))}")
    return value


def _number(value, name):
    if type(value) not in (int, float):
        raise ValueError(f"{name} 必须是有限数值")
    try:
        value = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} 超出浮点数可表示的范围") from exc
    if not math.isfinite(value):
        raise ValueError(f"{name} 必须是有限数值")
    return value


def _integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} 必须是 {low} 至 {high} 之间的整数")
    return value


def _timing_probabilities(timing):
    fields = ("t1_us", "t2_us", "one_qubit_ns", "two_qubit_ns", "measurement_ns")
    _object(timing, "timing", (*fields, "model"))
    if any(k not in timing for k in fields):
        raise ValueError("timing 需要 T1、T2、单比特门、双比特门及测量时长")
    model = timing.get("model", "isotropic")
    if model not in ("isotropic", "pauli_twirl"):
        raise ValueError("timing.model 支持 isotropic 或 pauli_twirl")
    t = {key: _number(timing[key], key) for key in fields}
    if min(t.values()) <= 0 or t["t2_us"] > 2 * t["t1_us"]:
        raise ValueError("T1、T2 和时长须为正，且 T2 ≤ 2 × T1")
    # Isotropize the Markovian decay rates along the three Bloch axes.
    # The resulting scalar channel composes exactly under the engine's idle rule.
    probs = {}
    for key in ("one_qubit_ns", "two_qubit_ns", "measurement_ns"):
        ns = t[key]
        # Dimensionless ratios avoid overflow in 1/T for tiny but comparable times.
        exponent = (ns / t["t1_us"] + 2 * (ns / t["t2_us"])) / 3000
        p = (math.fsum(twirled_wait(ns, t).values()) if model == "pauli_twirl"
             else -0.75 * math.expm1(-exponent))
        if p >= 0.75 and model == "isotropic":
            raise ValueError(f"{key} 相对 T1/T2 过长，退极化概率已数值饱和")
        if p / 3 == 0:
            raise ValueError(f"{key} 相对 T1/T2 过短，单比特噪声分量已数值下溢")
        relative_duration = ns / t["one_qubit_ns"]
        if relative_duration == 0 or not math.isfinite(relative_duration):
            raise ValueError(f"{key} 相对单比特门的时长超出数值范围")
        probs[key] = p
    if "model" in timing:
        t["model"] = model
    return t, probs["one_qubit_ns"], probs["measurement_ns"]


def normalize_config(request):
    """Resolve the two optional hardware-input modes to the six engine parameters."""
    fields = ("basis", "distance", "rounds", "shots", "seed", "noise", "fidelities", "timing",
              "channels", "overrides")
    _object(request, "配置", fields)
    template = json.loads(BASELINE.read_text(encoding="utf-8-sig"))
    basis = request.get("basis", "Z")
    if basis not in ("X", "Z"):
        raise ValueError("basis 必须为 X 或 Z")
    distance = request.get("distance", 3)
    if type(distance) is not int or distance not in (3, 5, 7):
        raise ValueError("distance 必须是 3、5、7 中的一个奇数码距")
    cfg = {
        "basis": basis,
        "distance": distance,
        "rounds": _integer(request.get("rounds", 3), "rounds", 1, 10),
        "shots": _integer(request.get("shots", 20_000), "shots", 100, 100_000),
        "seed": _integer(request.get("seed", 20261028), "seed", 0, 2**32 - 1),
    }
    noise = dict(template["hardware"]["parameters"])
    for key, value in _object(request.get("noise", {}), "noise", PARAMETERS).items():
        noise[key] = _number(value, key)
    if "fidelities" in request:
        conversions = {"one_qubit": ("p_1q", 1.5), "two_qubit": ("p_2q", 1.25)}
        f = _object(request["fidelities"], "fidelities", conversions)
        if not f:
            raise ValueError("fidelities 需要至少一个门的平均保真度")
        cfg["fidelities"] = {key: _number(value, key) for key, value in f.items()}
        # Convert only gates supplied as fidelities. Other gates retain their own probabilities.
        for key, fidelity in cfg["fidelities"].items():
            parameter, factor = conversions[key]
            noise[parameter] = factor * (1 - fidelity)
    if "timing" in request:
        cfg["timing"], noise["p_idle"], noise["p_measure_idle"] = _timing_probabilities(request["timing"])
    for key, value in noise.items():
        if key in ("p_idle", "p_measure_idle") and cfg.get("timing", {}).get("model") == "pauli_twirl":
            continue  # These per-site distributions bypass the scalar idle transform.
        if not 0 <= value < LIMITS[key]:
            raise ValueError(f"{key} 的固定解码器梯度支持 0 ≤ p < {LIMITS[key]:g}")
    cfg["noise"] = noise
    normalize_advanced(request, cfg)
    return cfg


def _layer_durations(ideal, timing):
    """The generated H/CZ circuit has homogeneous gate or readout layers."""
    reference = timing["one_qubit_ns"]
    durations = []
    layer = []
    ns = dict(H=reference, CZ=timing["two_qubit_ns"])
    for gate in ("M", "MX", "MR", "MRX", "R", "RX"):
        ns[gate] = timing["measurement_ns"]
    for op in ideal.flattened():
        if op.name == "TICK":
            if layer:
                durations.append(max(layer) / reference)
            layer.clear()
        elif op.name not in ("QUBIT_COORDS", "DETECTOR", "OBSERVABLE_INCLUDE", "SHIFT_COORDS"):
            layer.append(ns[op.name])
    if layer:
        durations.append(max(layer) / reference)
    return durations


def _case_spec(template, distance, basis, rounds):
    case = template["cases"][0].copy()
    case.pop("name")
    case.update(distance=distance, basis=basis, rounds=rounds)
    return case


def build_ideal_circuit(distance, basis, rounds):
    cfg = normalize_config({"distance": distance, "basis": basis, "rounds": rounds})
    template = json.loads(BASELINE.read_text(encoding="utf-8-sig"))
    return surface_circuit(**_case_spec(template, cfg["distance"], cfg["basis"], cfg["rounds"]))


def _build(cfg):
    template = json.loads(BASELINE.read_text(encoding="utf-8-sig"))
    case = _case_spec(template, cfg["distance"], cfg["basis"], cfg["rounds"])
    name = f"d{cfg['distance']}_rotated_{cfg['basis']}"
    rules = template["rules"]
    hardware = template["hardware"]
    hardware["parameters"] = cfg["noise"].copy()
    if cfg.get("timing", {}).get("model") == "pauli_twirl":
        # Replaced below by the category distribution at each physical duration.
        # Zero here also allows a fully decohered (p=3/4) custom channel.
        for key in ("p_idle", "p_measure_idle"):
            if hardware["parameters"][key] >= .75:
                hardware["parameters"][key] = 0.
    if "timing" in cfg:
        ideal = surface_circuit(**case)
        rules["idle_durations"] = _layer_durations(ideal, cfg["timing"])
    base = build_experiment(case, name=name, hardware=hardware, rules=rules, decoder=template["decoder"])
    return apply_advanced(base, cfg) if advanced(cfg) else base


def build_case(request):
    """Build a qec_demo Experiment with its matching decoder and no sampling."""
    return _build(normalize_config(request))


def simulate(request):
    cfg = normalize_config(request)
    experiment = _build(cfg)
    if advanced(cfg):
        return grouped_result(experiment, cfg)
    active = [p for p in PARAMETERS if cfg["noise"][p] > 0 and p in experiment.used_parameters]
    result = run_experiment(
        experiment, shots=cfg["shots"], seed=cfg["seed"], batch_size=1024,
        methods="diff" if active else "rate", parameters=active, store_contributions=False,
    )
    sampled = {row.parameter: row for row in circuit_result_budget(result).itertuples()}
    budgets = []
    for key in PARAMETERS:
        row = sampled.get(key)
        if row is None:
            # At zero probability its multiplicative sensitivity is exactly zero;
            # the additive derivative at the boundary was never estimated.
            budgets.append(dict(parameter=key, budget=0.0, se=0.0, ci95_low=0.0,
                                ci95_high=0.0, low_counts=False, gradient=None))
        else:
            low_counts = bool(row.low_counts)
            budgets.append(dict(
                parameter=key, budget=float(row.budget),
                se=None if low_counts else float(row.budget_se),
                ci95_low=None if low_counts else float(row.budget_ci95_low),
                ci95_high=None if low_counts else float(row.budget_ci95_high),
                low_counts=low_counts, gradient=float(row.estimate),
            ))
    return dict(
        config=cfg, rate=result.rate, budgets=budgets,
        decoder=experiment.decoder.kind, sampling=result.rate["sampling"],
        budget_method="fixed_decoder_score" if active else "zero_noise_exact", rate_interval="Wilson 95%",
        budget_interval=("逐项正态近似 95%；成功或失败少于 30 次时不报告" if active
                         else "全零噪声的乘性预算为 0，各项区间为 [0, 0]"),
    )
