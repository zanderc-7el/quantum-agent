"""Deterministic fault injections into the same rotated surface-code memory circuit."""
from functools import lru_cache
from copy import deepcopy
from dataclasses import dataclass
import json

import numpy as np
import stim

from simulation import build_case, normalize_config
from qec_demo.circuit_editor import prepare_experiment
from qec_demo.noise import schedule_idle
from qec_demo.pauli_diff import _distribution


EXAMPLES = {
    "data_x": "数据位 X 翻转",
    "data_z": "数据位 Z 翻转",
    "readout": "辅助位读出翻转",
    "cz_zz": "CZ 门后相关 ZZ",
    "logical_chain": "贯穿码面的逻辑错误链",
}


@dataclass
class ReplayModel:
    experiment: object
    sites: list
    outcomes: list
    probabilities: list
    responses: list


def _probe(case, memory_round):
    """Use uniquely tagged faults to get the exact Clifford propagation of replay candidates."""
    draft = prepare_experiment(case)
    table = case.noisy.sites if case.noisy.sites is not None else draft.noise_sites()
    candidates = table[table["round"] == memory_round].to_dict("records")
    sites, outcomes, probabilities, responses = [], [], [], []
    instructions, tags = {}, {}
    width = case.circuit.num_detectors + case.circuit.num_observables
    for row in candidates:
        if row["role"] == "measurement_idle":
            names = ("X", "Z")
        elif row["placement"] == "record":
            names = ("record_flip",)
        elif row["role"] == "gate" and len(_qubits(row)) == 2:
            names = ("ZZ",)
        else:
            continue
        i = len(sites)
        all_names, p = _distribution(row)
        sites.append(row)
        outcomes.append(names)
        probabilities.append([p[all_names.index(name)] for name in names])
        responses.append(np.zeros((len(names), width), dtype=bool))
        for j, name in enumerate(names):
            tag = f"replay_{i}_{j}"
            tags[tag] = (i, j)
            instructions.setdefault(row["instruction"], []).append((tag, name, _qubits(row)))

    scheduled = schedule_idle(draft.ideal_circuit(), case.noisy.rules)
    probe = stim.Circuit()
    for k, op in enumerate(scheduled.flattened()):
        injections = instructions.get(k, [])
        if injections and injections[0][1] == "record_flip":
            # M(p)/MR(p) flip the record while preserving the postmeasurement state.
            tagged = {qubits[0]: tag for tag, _, qubits in injections}
            for target in op.targets_copy():
                tag = tagged.get(target.value)
                probe.append(op.name, [target], 0.01 if tag else 0., tag=tag or "")
        else:
            probe.append(op)
            for tag, pauli, qubits in injections:
                targets = [getattr(stim, "target_"+axis.lower())(q) for axis, q in zip(pauli, qubits)]
                probe.append("E", targets, .01, tag=tag)
    for event in probe.detector_error_model(decompose_errors=False).flattened():
        if event.type != "error":
            continue
        i, j = tags[event.tag]
        for target in event.targets_copy():
            k = target.val if target.is_relative_detector_id() else case.circuit.num_detectors + target.val
            responses[i][j, k] ^= True
    return ReplayModel(case, sites, outcomes, probabilities, responses)


def _qubits(row):
    return [int(q) for q in row["qubits"].split(",")]


def _select(model, example, memory_round, basis, coords, data):
    """Select sites by their circuit roles. Verify logical support from actual responses."""
    nd = model.experiment.circuit.num_detectors
    candidates = [(i, row) for i, row in enumerate(model.sites) if int(row["round"]) == memory_round]
    idle = {int(row["qubits"]): i for i, row in candidates if row["role"] == "measurement_idle"}
    if example in ("data_x", "data_z"):
        center = sorted(data, key=lambda q: (coords[q][1], coords[q][0]))[len(data) // 2]
        return [(idle[center], example[-1].upper())]
    if example == "readout":
        for i, row in candidates:
            if row["placement"] == "record" and int(row["qubits"]) not in data:
                a = model.outcomes[i].index("record_flip")
                if np.count_nonzero(model.responses[i][a, :nd]) == 2:
                    return [(i, "record_flip")]
    if example == "cz_zz":
        for i, row in candidates:
            if "ZZ" in model.outcomes[i] and model.responses[i][0, :nd].any():
                return [(i, "ZZ")]
    if example == "logical_chain":
        # Pick a complete row or column of simultaneous data faults. The encoding
        # and memory basis determine which orientation implements the logical flip.
        pauli = "X" if basis == "Z" else "Z"
        for axis in (0, 1):
            lines = sorted({coords[q][axis] for q in data})
            for value in sorted(lines, key=lambda k: abs(k - lines[len(lines) // 2])):
                ids = [idle[q] for q in sorted(data) if coords[q][axis] == value]
                combined = np.logical_xor.reduce([
                    model.responses[i][model.outcomes[i].index(pauli)] for i in ids
                ])
                if np.all(~combined[:nd]) and np.any(combined[nd:]):
                    return [(i, pauli) for i in ids]
    raise ValueError("当前电路无法构造所选故障案例。")


def _trace(config, example, model):
    exp = model.experiment
    ideal = exp.ideal_circuit
    coords = ideal.get_final_qubit_coordinates()
    data = set()
    links = set()
    for op in ideal.flattened():
        if op.name in ("M", "MX"):
            data.update(t.value for t in op.targets_copy())
        elif op.name == "CZ":
            targets = [t.value for t in op.targets_copy()]
            links.update(tuple(sorted(pair)) for pair in zip(targets[::2], targets[1::2]))

    selected = _select(model, example, min(2, config["rounds"]), config["basis"], coords, data)
    faults, vectors = [], []
    for i, outcome in selected:
        row = model.sites[i]
        component = model.outcomes[i].index(outcome)
        vectors.append(model.responses[i][component])
        faults.append(dict(site_id=row["site_id"], round=int(row["round"]), tick=int(row["tick"]),
                           role=row["role"], qubits=_qubits(row), outcome=outcome,
                           probability=float(model.probabilities[i][component])))
    combined = np.logical_xor.reduce(vectors)
    nd = ideal.num_detectors
    syndrome = combined[:nd].astype(np.uint8)
    truth = int(combined[nd])
    edges, predicted, note = [], None, None
    try:
        predicted = int(exp.decoder.decode_batch(syndrome[None, :])[0, 0])
    except ValueError:
        # Forced injections can be outside the support of a user-specified noise
        # model (including the perfect-device preset). Preserve the real syndrome.
        note = "当前噪声配置的解码图无法匹配这组强制注入的探测事件。"
    if predicted is not None and syndrome.any():
        matched = exp.decoder.implementation.decode_to_edges_array(syndrome)
        edges = [[int(a), int(b)] for a, b in matched]

    detections = [
        dict(id=int(i), x=pos[0], y=pos[1], round=int(pos[2]) + 1, fired=bool(syndrome[i]))
        for i, pos in ideal.get_detector_coordinates().items()
    ]
    return dict(
        example=example, title=EXAMPLES[example], distance=config["distance"], basis=config["basis"], rounds=config["rounds"],
        qubits=[dict(id=q, x=p[0], y=p[1], data=q in data) for q, p in coords.items()],
        couplings=sorted(links), faults=faults, detectors=detections, matching_edges=edges,
        truth=truth, prediction=predicted, failed=None if predicted is None else predicted != truth,
        decoder_note=note,
    )


@lru_cache(maxsize=3)
def _traces(structure):
    # Retain only five small replay payloads. Large circuits, response tables
    # and matching graphs can be released when the geometry has been decoded.
    config = json.loads(structure)
    model = _probe(build_case(config), min(2, config["rounds"]))
    return {name: _trace(config, name, model) for name in EXAMPLES}


def replay(config, example):
    if not isinstance(example, str) or example not in EXAMPLES:
        raise ValueError("请选择已有的典型故障案例。")
    config = normalize_config(config)
    structure = {k: v for k, v in config.items() if k not in ("shots", "seed")}
    return deepcopy(_traces(json.dumps(structure, sort_keys=True))[example])
