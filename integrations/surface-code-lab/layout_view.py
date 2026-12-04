"""Infer the measured stabilizers from the workbench's physical H/CZ circuit."""
from functools import lru_cache

import stim

from simulation import build_ideal_circuit, normalize_config


def _indices(op):
    return [target.value for target in op.targets_copy()]


def _extract_round(circuit, data, ancillas, gates, readout_tick):
    unitary = stim.Circuit()
    interactions = {a: [] for a in ancillas}
    hadamards = {a: [] for a in ancillas}
    for tick, op in gates:
        unitary.append(op)
        if op.name == "H":
            for a in ancillas.intersection(_indices(op)):
                hadamards[a].append(tick)
        elif op.name == "CZ":
            qubits = _indices(op)
            for a, b in zip(qubits[::2], qubits[1::2]):
                if a in data:
                    a, b = b, a
                if a not in interactions or b not in data:
                    raise ValueError("CZ 连接与数据位、辅助位的分区不符。")
                interactions[a].append({"tick": tick, "qubit": b})

    checks = {}
    for a in ancillas:
        observable = stim.PauliString(circuit.num_qubits)
        observable[a] = "Z"  # MR reads Z immediately before resetting the ancilla.
        pulled = observable.before(unitary)
        support = sorted(q for q in data if pulled[q])
        paulis = {pulled[q] for q in support}
        # Each ancilla starts in |0>. A clean CSS check pulls back to Z_a * S.
        if (pulled.sign != 1 or pulled[a] != 3 or any(pulled[q] for q in ancillas if q != a)
                or paulis not in ({1}, {3})):
            raise ValueError("辅助位读出不能解释为单一 X 或 Z 稳定子。")
        if sorted(step["qubit"] for step in interactions[a]) != support:
            raise ValueError("CZ 操作涉及的数据位与反传播得到的算符支持集不一致。")
        checks[a] = {
            "type": "X" if paulis == {1} else "Z",
            "support": support,
            "schedule": {"measurement_tick": readout_tick, "interactions": interactions[a],
                         "hadamard_ticks": hadamards[a]},
        }
    return checks


@lru_cache(maxsize=20)
def _layout(distance, basis, rounds):
    # Noise strengths and sample count do not enter the ideal unitary or its ticks.
    circuit = build_ideal_circuit(distance, basis, rounds).flattened()
    coords = circuit.get_final_qubit_coordinates()
    data = {q for op in circuit if op.name in ("M", "MX") for q in _indices(op)}
    ancillas = set(coords) - data
    qubits = {q: {"id": q, "x": coords[q][0], "y": coords[q][1],
                  "role": "data" if q in data else "ancilla"} for q in coords}
    gates = []
    checks = {}
    measurements = []
    logical_support = set()
    tick = 0
    final_tick = None
    for op in circuit:
        if op.name == "TICK":
            tick += 1
        elif op.name in ("H", "CZ"):
            gates.append((tick, op))
        elif op.name == "MR":
            targets = _indices(op)
            if set(targets) != ancillas:
                raise ValueError("该轮测量的辅助位集合发生变化。")
            for a, row in _extract_round(circuit, data, ancillas, gates, tick).items():
                check = checks.setdefault(a, {
                    "id": a, "type": row["type"], "support": row["support"],
                    "weight": len(row["support"]), "rounds": [],
                })
                if (check["type"], check["support"]) != (row["type"], row["support"]):
                    raise ValueError("不同轮次的稳定子发生变化。")
                check["rounds"].append(row["schedule"])
            gates.clear()
            measurements.extend(targets)
        elif op.name in ("M", "MX"):
            final_tick = tick
            measurements.extend(_indices(op))
        elif op.name == "OBSERVABLE_INCLUDE":
            for target in op.targets_copy():
                if not target.is_measurement_record_target:
                    raise ValueError("逻辑读出包含未支持的记录引用。")
                logical_support.symmetric_difference_update([measurements[target.value]])
    if len(checks) != len(ancillas) or final_tick is None or not logical_support.issubset(data):
        raise ValueError("未能从当前线路提取完整的稳定子与末态读出。")
    return {
        "distance": distance, "basis": basis, "rounds": rounds, "qubits": list(qubits.values()),
        "checks": [checks[q] for q in sorted(checks)],
        "final_readout": {"basis": basis, "tick": final_tick, "logical_support": sorted(logical_support)},
    }


def layout_view(config):
    cfg = normalize_config(config)
    return _layout(cfg["distance"], cfg["basis"], cfg["rounds"])
