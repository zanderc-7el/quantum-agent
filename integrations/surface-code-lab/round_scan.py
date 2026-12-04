"""Estimate cumulative logical failure as a function of the number of rounds."""
import numpy as np
from qec_demo.experiments import run_experiment
from noise_controls import UnmatchedOverride
from simulation import build_case, normalize_config


def scan_rounds(request):
    cfg = normalize_config(request["config"])
    shots = request.get("shots", min(5000, cfg["shots"]))
    if type(shots) is not int or not 100 <= shots <= 20000:
        raise ValueError("轮数扫描的每点采样数须为 100 至 20000 的整数。")
    rounds = sorted({1, 2, 3, 5, 7, 10, cfg["rounds"]})
    points = []
    skipped = []
    for basis in ("X", "Z"):
        for n in rounds:
            # Key the stream to the geometry; inserting a point leaves other seeds stable.
            seq = np.random.SeedSequence([cfg["seed"], ord(basis), n, 1])
            seed = int(seq.generate_state(1)[0])
            try:
                case = build_case({**cfg, "basis": basis, "rounds": n, "shots": shots})
            except UnmatchedOverride as error:
                skipped.append({"basis": basis, "rounds": n, "reason": str(error)})
                continue
            sample = run_experiment(case, shots=shots, methods="rate", parameters=(),
                                    seed=seed, store_contributions=False).rate
            points.append(dict(basis=basis, rounds=n, seed=seed, **sample))
    return {"points": points, "shots_per_point": shots, "skipped": skipped}
