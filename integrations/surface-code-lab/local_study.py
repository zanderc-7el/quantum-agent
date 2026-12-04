"""Single-site or notebook reference Pauli interventions with a fixed decoder."""
from qec_demo.custom_noise import prepare_pauli_noise, _site_channel
from qec_demo.local_noise_study import run_local_noise

from simulation import build_case, normalize_config
from noise_controls import site_parameter


def _position(row):
    return {"id": row["site_id"], "round": int(row["round"]), "tick": int(row["tick"]),
            "qubits": [int(q) for q in row["qubits"].split(",")], "parameter": site_parameter(row)}


def noise_positions(config):
    # The scope chooser reads geometry even while an older override is being repaired.
    geom = {"distance": config.get("distance", 3), "basis": config.get("basis", "Z"), "rounds": config.get("rounds", 3)}
    return [_position(r) for r in build_case(geom).noise_sites().to_dict("records") if r["enabled"]]


def list_sites(config):
    rows = build_case(config).noise_sites().to_dict("records")
    return [{**_position(r), "p": float(r["p"]), "probabilities": _site_channel(r).probabilities}
            for r in rows if r["enabled"] and r["placement"] != "record"]


def reference_targets():
    return [
        {"selector": {"round": 2, "role": "measurement_idle", "qubits": [4], "expected": 1},
         "probabilities": {"X": .002, "Y": .002, "Z": .006}},
        {"selector": {"round": 2, "role": "measurement_idle", "qubits": [5], "expected": 1},
         "probabilities": {"X": .003, "Y": .001, "Z": .006}},
        {"selector": {"round": 2, "role": "gate", "qubits": [9, 1], "expected": 1},
         "qubit_order": [9, 1], "probabilities": {"IX": .001, "XI": .001, "ZZ": .008}},
    ]


def local_study(request):
    cfg = normalize_config(request["config"])
    if request.get("mode") == "reference":
        if cfg["distance"] != 3 or cfg["basis"] != "Z" or cfg["rounds"] < 2:
            raise ValueError("参考三处修改适用于 d = 3 的 Z 基存储，至少 2 轮。")
        targets = reference_targets()
    elif request.get("mode") == "site":
        site = request["site"]
        if not isinstance(site, str) or not isinstance(request["probabilities"], dict):
            raise ValueError("需要位置编号与 Pauli 概率表。")
        target = {"selector": {"site_id": site, "expected": 1}, "probabilities": request["probabilities"]}
        if "qubits" in request:
            target["qubit_order"] = request["qubits"]
        targets = [target]
    else:
        raise ValueError("未知干预模式。")
    exp = build_case(cfg)
    plan = prepare_pauli_noise(exp, targets)
    result = run_local_noise(plan, shots=cfg["shots"], seed=cfg["seed"], run_diff=False)
    rates = result["tables"]["rates"]
    summary = result["tables"]["effect"].iloc[0]
    return {
        "rates": rates[["stage","count","shots","rate","ci95_low","ci95_high"]].to_dict("records"),
        "drop": float(summary["drop"]), "low": float(summary["drop_ci95_low"]),
        "high": float(summary["drop_ci95_high"]),
        "changes": plan.changes[["site_id","round","tick","qubits","old_p","new_p"]].to_dict("records"),
    }
