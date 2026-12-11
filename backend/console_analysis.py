"""Reduce archived circuit counts and complex readings, with explicit finite-sample observables."""

import math

import numpy as np


def outcome(point, target=0):
    counts = point.get("assignedCounts", point["counts"])
    return sum(v for k, v in counts.items() if k[target] == "1") / sum(counts.values())


def coherence(branches):
    # X and Y analyzers conserve |2>; use P(0)-P(1), treating leakage as zero weight.
    def expectation(p):
        target = p["protocol"].get("targetIndex", 0)
        return sum(
            (1 if k[target] == "0" else -1 if k[target] == "1" else 0) * n
            for k, n in p["counts"].items()
        ) / sum(p["counts"].values())

    return complex(expectation(branches["X"]), expectation(branches["Y"]))


def extract(method, family, records, slices):
    def rows(s):
        return records[s["start"] : s["start"] + s["count"]]

    def desc(label, value, unit=""):
        return {"label": label, "value": float(value), "unit": unit}

    result = {}
    descriptors = []
    if family == "relax" or (family == "echo" and "assignedCounts" in records[0]):
        from scipy.optimize import curve_fit

        fits = []
        for s in slices:
            samples = rows(s)
            t = np.array([p["x"] * 0.001 for p in samples])
            p = np.array([outcome(r) for r in samples])
            if len(t) < 4 or np.ptp(p) < 0.04:
                continue
            try:
                coeff, _ = curve_fit(
                    lambda x, a, tau, b: b + a * np.exp(-x / tau),
                    t,
                    p,
                    p0=(0.85, max(0.1, np.ptp(t) / 2), 0.03),
                    bounds=([0.0, 0.001, 0.0], [1.0, 5000.0, 1.0]),
                    maxfev=5000,
                )
            except (ValueError, RuntimeError):
                continue
            key = "t1Us" if family == "relax" else "t2Us"
            fits.append({"condition": s["label"], key: float(coeff[1])})
            descriptors.append(
                desc(
                    s["label"]
                    + (
                        " · 计数拟合 T₁" if family == "relax" else " · CPMG 包络拟合 T₂"
                    ),
                    coeff[1],
                    "μs",
                )
            )
        result["decays"] = fits
    elif family in ("phase", "phase_check", "cz_rough", "zz"):
        grouped = {}
        for s in slices:
            for p in rows(s):
                meta = p["protocol"]
                if "analysisBasis" not in meta:
                    continue
                x = 0 if family == "phase_check" else p["x"]
                key = (
                    x,
                    s["parameters"].get("repeats", 1),
                    s["parameters"].get("corrected", 0),
                    meta["analysisTarget"],
                )
                grouped.setdefault(key, {}).setdefault(meta["spectator"], {})[
                    meta["analysisBasis"]
                ] = p
        angles = []
        for (x, n, corrected, target), groups in grouped.items():
            if any(set(groups.get(state, {})) != {"X", "Y"} for state in (0, 1)):
                continue
            z0, z1 = (coherence(groups[state]) for state in (0, 1))
            phi = (
                float(np.angle(z1 * z0.conjugate()))
                if min(abs(z0), abs(z1)) > 1e-12
                else None
            )
            angles.append(
                {
                    "x": x,
                    "repeats": n,
                    "corrected": corrected,
                    "target": target,
                    "phaseRad": phi,
                    "contrast0": abs(z0),
                    "contrast1": abs(z1),
                    "z0": [z0.real, z0.imag],
                    "z1": [z1.real, z1.imag],
                }
            )
        result["conditionalPhases"] = angles
        if angles and angles[0]["phaseRad"] is not None:
            a = angles[0]
            descriptors.append(
                desc(a["target"] + " · 首组条件相位（主值）", a["phaseRad"], "rad")
            )
    elif family == "ramsey":
        # For these final +π/2 rotations, Px and Py encode cos and sin of the programmed analyzer phase.
        a, b = (rows(s) for s in slices)
        t = np.array([p["x"] * 0.001 for p in a])
        z = np.array(
            [complex(2 * outcome(px) - 1, 2 * outcome(py) - 1) for px, py in zip(a, b)]
        )
        # The +Y analyzer is displaced by +π/2 relative to +X; conjugate to read its applied rotation sign.
        z = z.conjugate()
        angles = np.unwrap(np.angle(z))
        amp = abs(z)
        result["quadratures"] = [
            {
                "timeNs": p["x"],
                "x": float(v.real),
                "y": float(v.imag),
                "contrast": float(r),
                "phaseRad": float(ph),
            }
            for p, v, r, ph in zip(a, z, amp, angles)
        ]
        mask = amp > 0.15
        if mask.sum() >= 3:
            freq = float(np.polyfit(t[mask], angles[mask], 1)[0] / (2 * math.pi))
            descriptors.append(desc("条纹相位斜率（采样带内）", freq, "MHz"))
    elif family in ("rb", "xeb"):
        grouped = {}
        for s in slices:
            for p in rows(s):
                key = (p["x"], bool(s["parameters"].get("interleave")))
                grouped.setdefault(key, []).append(p["value"])
        result["depthMeans"] = [
            {
                "depth": x,
                "interleaved": irb,
                "mean": float(np.mean(v)),
                "circuits": len(v),
                "sem": float(np.std(v, ddof=1) / math.sqrt(len(v)))
                if len(v) > 1
                else None,
            }
            for (x, irb), v in grouped.items()
        ]
        if family == "rb":
            from scipy.optimize import curve_fit

            for branch in sorted({irb for _, irb in grouped}):
                selected = [
                    p for p in result["depthMeans"] if p["interleaved"] == branch
                ]
                depth = np.array([p["depth"] for p in selected])
                vals = np.array([p["mean"] for p in selected])
                # Short, flat scans cannot resolve the decay parameter separately from offsets.
                if len(depth) < 5 or np.ptp(vals) < 0.04:
                    continue
                try:
                    coef, _ = curve_fit(
                        lambda m, a, p, b: a * p**m + b,
                        depth,
                        vals,
                        p0=(0.5, 0.95, 0.5),
                        bounds=([0, 0, 0], [1, 1, 1]),
                        maxfev=5000,
                    )
                except (ValueError, RuntimeError):
                    continue
                descriptors.append(
                    desc(("交错" if branch else "参考") + " RB 衰减 p", coef[1])
                )
    if descriptors:
        result["readings"] = descriptors
    return result
