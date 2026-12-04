"""Physical Pauli channels, site selection and grouped logical-rate sensitivities."""
from dataclasses import replace
import math

import numpy as np
import pymatching
import stim

from qec_demo.circuit_editor import prepare_experiment
from qec_demo.custom_noise import PauliChannel, _compile_fixed, _site_channel
from qec_demo.experiments import _decode
from qec_demo.pauli_diff import compile_categorical_model
from qec_demo.streaming import OnlineMoments, rate_from_counts

GROUPS = ("p_1q", "p_2q", "p_idle", "p_measure_idle", "p_measure", "p_reset")


class UnmatchedOverride(ValueError):
    """A valid selector has no counterpart in this circuit."""


def site_parameter(row):
    role = row["role"]
    if role == "gate":
        return "p_2q" if "," in row["qubits"] else "p_1q"
    return {"measurement_idle": "p_measure_idle", "idle": "p_idle",
            "measure": "p_measure", "reset": "p_reset"}[role]


def _table(parameter, value):
    if parameter == "p_measure":
        raise ValueError("读出采用经典对称记录翻转，只支持标量 p")
    if not isinstance(value, dict) or not value:
        raise ValueError("需要非空 Pauli 概率表")
    for x in value.values():
        if type(x) not in (int, float) or not 0 <= x <= 1:
            raise ValueError("Pauli 概率须为 [0,1] 内的有限数")
    channel = PauliChannel(value)
    if channel.width != (2 if parameter == "p_2q" else 1):
        raise ValueError(f"{parameter} 的 Pauli 表宽度不符")
    # Preserve explicitly supplied zeros for machine-readable configuration.
    return {k: float(v) for k, v in value.items()}


def normalize_advanced(request, cfg):
    channels = request.get("channels", {})
    if not isinstance(channels, dict) or set(channels) - set(GROUPS):
        raise ValueError("channels 含未知噪声组，或不是对象")
    if channels:
        cfg["channels"] = {k: _table(k, v) for k, v in channels.items()}
    overrides = request.get("overrides", [])
    if not isinstance(overrides, list):
        raise ValueError("overrides 需要列表")
    result = []
    for row in overrides:
        if not isinstance(row, dict) or set(row) - {"parameter", "round", "tick", "qubits", "probabilities", "p"}:
            raise ValueError("位置覆盖含未知字段，或不是对象")
        group = row.get("parameter")
        if group not in GROUPS:
            raise ValueError("位置覆盖须指定六类来源之一")
        width = 2 if group == "p_2q" else 1
        qs = row.get("qubits")
        if not isinstance(qs, list) or len(qs) != width or any(type(q) != int or q < 0 for q in qs) or len(set(qs)) != width:
            raise ValueError(f"{group} 需要 {width} 个有序且不同的非负比特编号")
        item = {"parameter": group, "qubits": qs.copy()}
        for field in ("tick", "round"):
            if field in row:
                if type(row[field]) is not int or row[field] < 0:
                    raise ValueError(f"{field} 必须为非负整数")
                item[field] = row[field]
        if ("p" in row) == ("probabilities" in row):
            raise ValueError("位置覆盖必须指定 p 或 probabilities 中的一项")
        if "p" in row:
            p = row["p"]
            if type(p) not in (int, float) or not 0 <= p <= 1:
                raise ValueError("位置覆盖的 p 须为 [0,1] 内的有限数")
            item["p"] = float(p)
        else:
            item["probabilities"] = _table(group, row["probabilities"])
        result.append(item)
    if result:
        cfg["overrides"] = result


def advanced(cfg):
    return bool(cfg.get("channels") or cfg.get("overrides") or cfg.get("timing", {}).get("model") == "pauli_twirl")


def twirled_wait(ns, timing):
    a = (ns / timing["t1_us"]) / 1000
    b = (ns / timing["t2_us"]) / 1000
    # Pz = [(1-exp(-b))^2 + exp(-a)*(1-exp(-(2b-a)))] / 4.
    # Both terms are nonnegative when T2 <= 2*T1, including T2=2*T1.
    pxy = -math.expm1(-a) / 4
    pz = (math.expm1(-b)**2 + math.exp(-a) * -math.expm1(-max(0., 2*b-a))) / 4
    return {"X": pxy, "Y": pxy, "Z": pz}


def _rescale(table, value, row):
    p = PauliChannel(table)
    non_identity = {k: v for k, v in p.probabilities.items() if k != "I" * p.width}
    if p.error_probability:
        out = {k: value * (v / p.error_probability) for k, v in non_identity.items()}
        # Correct the rounding residue when the requested channel is deterministic.
        k = max(out, key=out.get)
        out[k] = max(0., value - math.fsum(v for key, v in out.items() if key != k))
        return out
    if row["role"] == "reset":
        return {row["axis"]: value}
    return {k: value / len(non_identity) for k in non_identity}


def _decoder_circuit(circuit):
    """Add support to matching weights only, for sparse/saturated decoder graphs."""
    out = stim.Circuit()
    floor = 1e-6
    for op in circuit.flattened():
        name = op.name
        targets = op.targets_copy()
        if name in ("M", "MX", "MR", "MRX"):
            args = op.gate_args_copy()
            p = args[0] if args else 0.
            out.append(name, targets, floor + (1-2*floor)*p)
        else:
            out.append(op)
        if name in ("H", "CZ", "R", "RX", "MR", "MRX"):
            out.append("DEPOLARIZE2" if name == "CZ" else "DEPOLARIZE1", targets, floor)
    return out


def apply_advanced(base, cfg):
    draft = prepare_experiment(base)
    sites = draft.noise_sites().to_dict("records")
    overrides = cfg.get("overrides", [])
    matched = [0] * len(overrides)
    saturated = False
    for site in sites:
        group = site_parameter(site)
        qubits = list(map(int, site["qubits"].split(",")))
        chosen = None
        for i, item in enumerate(overrides):
            if item["parameter"] == group and item["qubits"] == qubits and all(
                item[k] == site[k] for k in ("round", "tick") if k in item
            ):
                if chosen is not None:
                    raise ValueError(f"位置覆盖重叠：{site['site_id']}")
                matched[i] += 1
                chosen = item
        table = cfg.get("channels", {}).get(group)
        timing = cfg.get("timing", {})
        if table is None and group in ("p_idle", "p_measure_idle") and timing.get("model") == "pauli_twirl":
            ns = timing["measurement_ns"] if group == "p_measure_idle" else site["duration"] * timing["one_qubit_ns"]
            table = twirled_wait(ns, timing)
        if chosen and group == "p_measure":
            p = chosen["p"]
            draft.document["noise_overrides"][site["site_id"]] = {"parameter": None, "constant": p}
            saturated |= p == 1.
            continue
        if chosen:
            if "p" in chosen:
                current = table if table is not None else _site_channel(site).probabilities
                table = _rescale(current, chosen["p"], site)
            else:
                table = chosen["probabilities"]
        if table is not None:
            channel = PauliChannel(table)
            saturated |= channel.error_probability == 1.
            draft.document["noise_overrides"][site["site_id"]] = dict(
                channel=f"pauli{channel.width}", axis="", parameter=None,
                constant=None, pauli_probabilities=channel.probabilities,
            )
    if 0 in matched:
        row = overrides[matched.index(0)]
        raise UnmatchedOverride(f"位置覆盖没有命中：{row['parameter']} q{row['qubits']}，轮次 {row.get('round', '全部')}，tick {row.get('tick', '全部')}。请确认有序比特和电路几何。")
    effective = _compile_fixed(base, draft.document)
    regularized = saturated
    options = {"decompose_errors": True, "approximate_disjoint_errors": True}
    if not regularized:
        try:
            dem = effective.circuit.detector_error_model(**options)
        except ValueError:
            # Some sparse single-channel models need additional support to split
            # a syndrome hyperedge into the graphlike edges used by matching.
            regularized = True
    if regularized:
        dem = _decoder_circuit(effective.circuit).detector_error_model(**options)
    decoder = replace(base.decoder, implementation=pymatching.Matching.from_detector_error_model(dem))
    effective = replace(effective, decoder_dem=dem, decoder=decoder)
    effective.spec["matching_regularization"] = 1e-6 if regularized else 0.
    return effective


def grouped_result(experiment, cfg):
    """Unbiased direction derivative by a probability-weighted conditional site."""
    model = compile_categorical_model(experiment)
    nd = experiment.circuit.num_detectors
    n_sites = len(model.sites)
    # Propagation is XOR-linear. Bit packing avoids a full detector vector per
    # site/outcome gather, especially at d=7 with hundreds of detectors.
    width = nd + experiment.circuit.num_observables
    mapping = np.zeros((n_sites, 16, (width+7)//8), dtype=np.uint8)
    distributions = {}
    cdf = np.ones((n_sites, 15))
    totals = np.zeros(n_sites)
    group_ids = {key: [] for key in GROUPS}
    group_probabilities = {key: [] for key in GROUPS}
    for i, (site, p, responses) in enumerate(zip(model.sites, model.probabilities, model.responses)):
        mapping[i, :len(p)] = np.packbits(responses, axis=1)
        distributions.setdefault(tuple(p), []).append(i)
        r = math.fsum(p[1:])
        totals[i] = r
        key = site_parameter(site)
        group_probabilities[key].append(r)
        if r:
            cdf[i, :len(p)-1] = np.cumsum(p[1:] / r)
            cdf[i, len(p)-2] = 1.
            group_ids[key].append(i)
    del model
    # Search equal categorical distributions together. Bound each temporary
    # gather even when many sites fire at once in a high-noise experiment.
    blocks = []
    for distribution, indices in distributions.items():
        if distribution[0] == 1. and not any(distribution[1:]):
            continue
        cumulative = np.cumsum(distribution)
        cumulative[-1] = 1.
        for pos in range(0, len(indices), 128):
            blocks.append((np.asarray(indices[pos:pos+128]), cumulative))
    weights = {k: math.fsum(totals[ids]) for k, ids in group_ids.items()}
    rng = np.random.default_rng(cfg["seed"])
    failures = 0
    moments = OnlineMoments(len(GROUPS))
    shots = cfg["shots"]
    def failure(response):
        bits = np.unpackbits(response, axis=1, count=width)
        return _decode(experiment, bits[:, :nd], bits[:, nd:]).astype(float)
    for start in range(0, shots, 512):
        n = min(512, shots-start)
        rows = np.arange(n)
        response = np.zeros((n, mapping.shape[2]), dtype=np.uint8)
        original_outcomes = np.zeros((n_sites, n), dtype=np.uint8)
        uniforms = rng.random((n_sites, n))
        for indices, cumulative in blocks:
            draws = np.searchsorted(cumulative, uniforms[indices], side="right").astype(np.uint8)
            original_outcomes[indices] = draws
            local, shot = np.nonzero(draws)
            np.bitwise_xor.at(response, shot, mapping[indices[local], draws[local, shot]])
        del uniforms
        failures += int(failure(response).sum())
        contributions = np.zeros((n, len(GROUPS)))
        for j, key in enumerate(GROUPS):
            ids = group_ids[key]
            if not ids:
                continue
            weight = weights[key]
            sites = rng.choice(ids, size=n, p=totals[ids]/weight)
            background = response ^ mapping[sites, original_outcomes[sites, rows]]
            outcome = 1 + (rng.random(n)[:, None] >= cdf[sites]).sum(axis=1)
            nonidentity = background ^ mapping[sites, outcome]
            contributions[:, j] = weight * (failure(nonidentity) - failure(background))
        moments.update(contributions)
    budgets = []
    for j, key in enumerate(GROUPS):
        weight = weights[key]
        value = float(moments.mean[j])
        se = math.sqrt(max(0., moments.covariance[j, j]))
        # Two-sided pointwise empirical Bernstein bound for a variable in [-W,W].
        radius = math.sqrt(2*math.log(80))*se + 14*weight*math.log(80)/(3*(shots-1))
        probabilities = group_probabilities[key]
        budgets.append(dict(parameter=key, budget=value, se=se, ci95_low=max(-weight, value-radius),
                            ci95_high=min(weight, value+radius), gradient=None,
                            low_counts=min(failures, shots-failures) < 30 and weight > 0,
                            active_sites=len(group_ids[key]), site_count=len(probabilities),
                            min_site_p=min(probabilities, default=None),
                            max_site_p=max(probabilities, default=None),
                            total_site_probability=weight,
                            interval="pointwise_empirical_bernstein_95"))
    rate = rate_from_counts(shots, failures)
    rate["sampling"] = "categorical_pauli"
    return dict(config=cfg, rate=rate, budgets=budgets, decoder=experiment.decoder.kind,
                decoder_regularization=experiment.spec["matching_regularization"],
                decoder_graph="effective_pauli_dem_approximate_disjoint_errors",
                sampling=rate["sampling"], budget_method="group_conditional_scale",
                rate_interval="Wilson 95%", budget_interval="逐组经验 Bernstein 95%")
