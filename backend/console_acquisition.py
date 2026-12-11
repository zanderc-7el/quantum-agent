"""Acquire immutable per-circuit traces, readings and joint outcomes on the virtual station."""

import math
from itertools import product

import numpy as np

from . import console_blueprint as bp, leeq_station as station
from .common import digest
from .console_dynamics import COMPUTATIONAL, Sequence
from .console_analysis import coherence, extract
from .console_protocols import INPUTS, build, conditions

METRICS = {
    "P1": "本比特 P(1)",
    "P2": "本比特 P(2)",
    "P0": "基态回归 P(0)",
    "IQ_ABS": "积分复幅 |I+iQ|",
    "P01": "联合 P(01)",
    "P11": "联合 P(11)",
    "LEAK": "总泄漏概率",
    "PARTNER1": "伙伴 P(1)",
    "ANALYZED1": "分析位 P(1)",
    "RETURN": "输入态回归概率",
    "CORR": "计算子空间 Pauli 关联",
    "XEB": "线性 XEB",
}
NOTES = {
    "cavity_power": "弱非线性读出使用假设功率牵引 −3 MHz × 幅度²。",
    "cavity_bias": "腔偏移采用假设映射 20 MHz/a.u.。",
    "coupler_cavity": "两个线性耦合模的极点与腔参与权重决定返回波，两模耦合设为 4 MHz。",
    "flux_spectrum": "比特频移按 50 MHz/a.u. 模拟。",
    "relax": "扫偏置时，各工作点使用配方中相同的 T₁。",
    "echo": "虚拟器件采用 Markov 退相干，未加入准静态磁通噪声。",
    "opt_cz": "按 11 制备的总泄漏与条件相位代价 (1+cos θ)/2 之和，在已采的耦合幅度和失谐网格中选最小值。候选需另行复测。",
    "rb": "每条随机 Clifford 序列带独立求得的逆 Clifford，曲线为虚拟抽样回归概率。",
    "xeb": "按全部 shots 归一化，泄漏样本在理想概率中权重为零。显示单条随机线路的线性 XEB。",
    "iq": "使用虚拟各态读出中心与显式高斯噪声生成逐 shot I/Q。前半训练，后半验证。",
    "iq3": "第三能级读出来自色散模型外推；逐 shot I/Q 和分类结果均为模拟。",
}


def run_axis(recipe, axis):
    scan = recipe.get("scan") or vars(axis)
    values = np.linspace(scan["start"], scan["stop"], scan["points"])
    return np.rint(values).astype(int) if axis.kind in ("fixed", "integer") else values


def read_channel(seq, target, populations, family, x, cond):
    c = seq.c
    device, _, cal, unit = seq.devices[target]
    adjusted = {**c, "readAmp": c["readAmp"] * cond.get("power", 1.0)}
    fr = device.readout_frequency + c["readDetuningMHz"]
    offset = 0.0
    if family in ("cavity_bias", "coupler_cavity", "cavity_power", "opt_read"):
        fr += x
    if family == "cavity_power":
        offset = -3 * adjusted["readAmp"] ** 2
    if family == "cavity_bias":
        offset = 20 * cond["bias"]
    if family == "coupler_cavity":
        delta = 40 * cond["bias"]
        gap = math.hypot(delta, 8.0)
        lo, hi = (delta - gap) / 2, (delta + gap) / 2
        weight = (1 + delta / gap) / 2
        incident, lower = station.readout_fields(
            adjusted, device, cal, fr, pole_offset_mhz=lo
        )
        _, upper = station.readout_fields(adjusted, device, cal, fr, pole_offset_mhz=hi)
        fields = [weight * a + (1 - weight) * b for a, b in zip(lower, upper)]
    else:
        incident, fields = station.readout_fields(
            adjusted, device, cal, fr, pole_offset_mhz=offset
        )
    returned = sum(p * wave for p, wave in zip(populations, fields))
    gate = slice(c["gateStartNs"], c["gateStartNs"] + c["gateWidthNs"])
    z = np.mean(returned[gate])
    return {
        "target": seq.targets[target],
        "unit": unit,
        "readMHz": fr,
        "i": float(z.real),
        "q": float(z.imag),
        "readIn": station.components(incident),
        "readOut": station.components(returned),
    }, np.array([np.mean(w[gate]) for w in fields])


def measure(seq, family, x, cond, meta, rng, classifier=None):
    c = seq.c
    width = c["readWidthNs"]
    seq.wait(24, label="读出前保护间隔")
    pops = seq.populations()
    local = (
        [pops]
        if not seq.pair
        else [pops.reshape(3, 3).sum(axis=axis) for axis in (1, 0)]
    )
    read = []
    centers = []
    for target, sub in enumerate(local):
        signal, means = read_channel(seq, target, sub, family, x, cond)
        read.append(signal)
        centers.append(means)
    labels = (
        [str(i) for i in range(3)]
        if not seq.pair
        else ["".join(str(i) for i in pair) for pair in product(range(3), repeat=2)]
    )
    outcomes = rng.choice(len(pops), size=c["shots"], p=pops)
    count = np.bincount(outcomes, minlength=len(pops))
    empirical = count / c["shots"]
    payload = {
        "counts": dict(zip(labels, count.tolist())),
        "populations": dict(zip(labels, pops.tolist())),
        "shots": c["shots"],
        "protocol": meta,
        "events": seq.events,
    }
    if classifier is not None or family in ("iq", "iq3", "opt_read", "shelve"):
        means = centers[0]
        # Fixed receiver noise relative to nominal untuned (unit incident) calibrated complex gain.
        sigma = max(abs(seq.devices[0][2][2]) * 0.13, 1e-12)
        z = means[outcomes] + sigma * (
            rng.normal(size=c["shots"]) + 1j * rng.normal(size=c["shots"])
        )
        payload["shotIQ"] = station.components(z)
        payload["noiseSigma"] = sigma
        if classifier:
            frozen = np.array([complex(*pair) for pair in classifier["centers"]])
            assigned = np.argmin(abs(z[:, None] - frozen), axis=1)
            total = np.bincount(assigned, minlength=2)
            payload["assignedCounts"] = {"0": int(total[0]), "1": int(total[1])}
    xy, drive, xy_start = (
        seq.first_xy
        if seq.first_xy is not None
        else (np.array([], dtype=complex), seq.devices[0][0].qubit_frequency, 0)
    )
    start = seq.t
    gate = [start + c["gateStartNs"], start + c["gateStartNs"] + c["gateWidthNs"]]
    for signal in read:
        seq.event(
            "Read in " + signal["target"],
            start,
            width,
            "读出激励",
            carrierMHz=signal["readMHz"],
        )
        seq.event(
            "Read out " + signal["target"],
            start,
            len(signal["readOut"]["i"]),
            "复基带接收",
            carrierMHz=signal["readMHz"],
        )
        seq.event("ADC " + signal["target"], gate[0], c["gateWidthNs"], "积分窗")
    signal = read[0]
    if seq.pair:
        payload["partnerReadout"] = read[1]
    payload.update(
        x=float(x),
        i=signal["i"],
        q=signal["q"],
        p1=float(local[0][1]),
        xy=station.components(xy),
        xyStartNs=xy_start,
        readIn=signal["readIn"],
        readOut=signal["readOut"],
        readMHz=signal["readMHz"],
        driveMHz=drive,
        driveAmplitude=float(np.max(abs(xy), initial=0)),
        dtNs=1,
        readStartNs=start,
        gateNs=gate,
        rho={"real": seq.rho.real.tolist(), "imag": seq.rho.imag.tolist()},
    )
    return payload, empirical


def score_metric(name, point, p, targets):
    if name == "IQ_ABS":
        return math.hypot(point["i"], point["q"])
    if len(p) == 3:
        if name == "XEB":
            return 2 * np.dot(p[:2], point["protocol"]["idealProbabilities"]) - 1
        return p[int(name[-1])]
    joint = p.reshape(3, 3)
    comp = p[COMPUTATIONAL]
    if name == "LEAK":
        return 1 - comp.sum()
    if name == "CORR":
        return np.dot(comp, [1, -1, -1, 1])
    if name == "XEB":
        return 4 * np.dot(comp, point["protocol"]["idealProbabilities"]) - 1
    if name == "RETURN":
        a, b = map(int, point["protocol"]["prepared"])
        return joint[a, b]
    if name == "ANALYZED1":
        axis = targets.index(point["protocol"]["analysisTarget"])
        return joint.sum(axis=1 - axis)[1]
    if name == "PARTNER1":
        return joint[:, 1].sum()
    if name in ("P01", "P11"):
        return joint[int(name[1]), int(name[2])]
    return joint[1, :].sum()


def confusion(records):
    train = []
    test = []
    for point in records:
        shot = point["shotIQ"]
        z = np.array(shot["i"]) + 1j * np.array(shot["q"])
        n = len(z) // 2
        train.append(np.mean(z[:n]))
        test.append(z[n:])
    counts = [
        np.bincount(
            abs(z[:, None] - np.array(train)).argmin(axis=1), minlength=len(train)
        ).tolist()
        for z in test
    ]
    f = np.diag(counts) / np.sum(counts, axis=1)
    return {
        "heldoutCounts": counts,
        "assignment": f.tolist(),
        "meanAssignment": float(f.mean()),
        "trainingCenters": [[float(z.real), float(z.imag)] for z in train],
    }


def tomography(samples):
    # Linear inversion of the measured, subnormalized computational block. Leakage remains in the denominator.
    pauli = {
        "I": np.eye(2),
        "X": np.array([[0, 1], [1, 0]]),
        "Y": np.array([[0, -1j], [1j, 0]]),
        "Z": np.diag([1, -1]),
    }
    moments = {}
    for s in samples:
        cnt = s["counts"]
        n = sum(cnt.values())
        a, b = s["protocol"]["basis"]
        p = np.array([cnt[k] / n for k in ("00", "01", "10", "11")])
        for key, sign in [
            (a + b, [1, -1, -1, 1]),
            (a + "I", [1, 1, -1, -1]),
            ("I" + b, [1, -1, 1, -1]),
            ("II", [1, 1, 1, 1]),
        ]:
            moments.setdefault(key, []).append(float(p @ sign))
    moments = {k: float(np.mean(v)) for k, v in moments.items()}
    rho = sum(v * np.kron(pauli[k[0]], pauli[k[1]]) for k, v in moments.items()) / 4
    return rho, {
        "moments": moments,
        "real": rho.real.tolist(),
        "imag": rho.imag.tolist(),
        "trace": float(rho.trace().real),
        "eigenvalues": np.linalg.eigvalsh(rho).tolist(),
    }


def summarize(method, family, records, slices):
    def at(s):
        return records[s["start"] : s["start"] + s["count"]]

    if family in ("iq", "iq3", "shelve"):
        return {
            "classification": [
                {"condition": s["label"], **confusion(at(s))} for s in slices
            ]
        }
    if family == "opt_read":
        candidates = []
        for s, t in zip(slices[::2], slices[1::2]):
            for p, q in zip(at(s), at(t)):
                candidates.append(
                    {
                        "offsetMHz": p["x"],
                        "powerScale": s["parameters"]["power"],
                        **confusion([p, q]),
                    }
                )
        return {
            "readoutCandidates": candidates,
            "candidate": max(candidates, key=lambda p: p["meanAssignment"]),
        }
    if family == "tomography":
        matrices = []
        info = []
        for s in slices:
            rho, item = tomography(at(s))
            matrices.append(rho)
            info.append({"condition": s["label"], **item})
        result = {"tomography": info}
        if method == "tq_process_tomography":
            v = {
                "0": np.array([1, 0]),
                "1": np.array([0, 1]),
                "+": np.array([1, 1]) / math.sqrt(2),
                "+i": np.array([1, 1j]) / math.sqrt(2),
            }
            prepared = [np.kron(v[a], v[b]) for a, b in INPUTS]
            design = np.column_stack([np.outer(a, a.conj()).ravel() for a in prepared])
            # Row-major superoperator S[mn,ij]; Choi indices (i,m),(j,n).
            superop = np.column_stack([a.ravel() for a in matrices]) @ np.linalg.inv(
                design
            )
            choi = superop.reshape(4, 4, 4, 4).transpose(2, 0, 3, 1).reshape(16, 16)
            result["process"] = {
                "inputs": 16,
                "bases": 9,
                "circuits": 144,
                "choiReal": choi.real.tolist(),
                "choiImag": choi.imag.tolist(),
                "trace": float(choi.trace().real),
                "designRank": int(np.linalg.matrix_rank(design)),
            }
        return result
    if family == "opt_cz":
        groups = {}
        for s in slices:
            for p in at(s):
                params = s["parameters"]
                obj = groups.setdefault((p["x"], params["detune"]), {})
                if params.get("return11"):
                    obj["leakage"] = p["value"]
                else:
                    obj.setdefault(params["spectator"], {})[params["basis"]] = p
        candidates = []
        for (amp, d), obj in groups.items():
            z0, z1 = coherence(obj[0]), coherence(obj[1])
            if min(abs(z0), abs(z1)) < 1e-12:
                continue
            angle = float(np.angle(z1 * z0.conjugate()))
            candidates.append(
                {
                    "couplingScale": amp,
                    "detuneMHz": d,
                    "leakage": obj["leakage"],
                    "conditionalPhaseRad": angle,
                    "objective": obj["leakage"] + (1 + math.cos(angle)) / 2,
                }
            )
        return {
            "candidates": candidates,
            "candidate": min(candidates, key=lambda p: p["objective"])
            if candidates
            else None,
        }
    return {}


def compile_point(recipe, devices, family, x, cond, index, observe=None):
    seq = Sequence(recipe, devices, observe=observe)
    # Reference/interleaved RB share Clifford words at equal depth.
    circuit_rng = np.random.default_rng([
        recipe["controls"]["seed"], cond.get("circuit", 0),
        int(x) if family in ("rb", "xeb") else index,
    ])
    metric, meta = build(seq, recipe["experiment"], family, x, cond, circuit_rng)
    return seq, metric, meta


def model_identity(engine, recipe):
    return digest(["blueprint-pulse/1", engine, recipe])


def acquire(recipe, capture):
    method = recipe["experiment"]
    family, axis = bp.MODELS[method]
    devices = [station.qubit_model(recipe, 3)]
    if bp.needs_pair(method):
        devices.append(station.qubit_model({**recipe, "qubit": recipe["partner"]}, 3))
    c = recipe["controls"]
    engine = station.runtime()[2]
    result = {
        "recipe": recipe,
        "engine": engine,
        "station": station.STATION,
        "unit": devices[0][3],
        "axis": f"{axis.label} ({axis.unit})",
        "axisLabel": axis.label,
        "axisUnit": axis.unit,
        "record": None,
        "score": None,
        "runId": model_identity(engine, recipe),
        "index": 0,
        "modelNote": NOTES.get(family, "")
        + " LeeQ 编译包络并提供读出腔参数，本地三能级旋转波模型计算状态。记录包含模型期望的基带 I/Q 与独立的虚拟 shots。",
    }
    if family == "setup":
        seq = Sequence(recipe, devices)
        seq.interaction(c["czWidthNs"])
        program = {
            "kind": "program",
            "events": seq.events,
            "durationNs": seq.t,
            "couplingMHz": c["couplingMHz"],
            "branch": "|11⟩ ↔ |02⟩",
            "anharmonicityMHz": -230.0,
        }
        capture(program)
        return {**result, "kind": "program", "program": program, "points": []}
    points = []
    slices = []
    records = []
    xvalues = run_axis(recipe, axis)
    for k, (label, cond) in enumerate(conditions(method, family)):
        slices.append(
            {
                "label": label,
                "parameters": cond,
                "start": len(points),
                "count": len(xvalues),
            }
        )
        for i, x in enumerate(xvalues):
            seq, metric, meta = compile_point(recipe, devices, family, x, cond, i)
            shot_rng = np.random.default_rng([c["seed"], k, i, 101])
            trace, p = measure(
                seq, family, x, cond, meta, shot_rng, recipe.get("classifier")
            )
            series_metric = {
                "id": metric,
                "label": METRICS[metric],
                "unit": result["unit"] if metric == "IQ_ABS" else "1",
            }
            value = float(score_metric(metric, trace, p, seq.targets))
            if "assignedCounts" in trace:
                state = "0" if family == "rb" else "1"
                value = trace["assignedCounts"][state] / trace["shots"]
                series_metric = {
                    **series_metric,
                    "label": "冻结 IQ 判读 P(" + state + ")",
                }
            slices[-1]["metric"] = series_metric
            trace.update(value=value, slice=k)
            sample = {
                key: trace[key] for key in ("x", "i", "q", "p1", "value", "slice")
            }
            points.append(sample)
            capture(trace)
            # Keep only evidence needed for post-acquisition reduction, not every dense waveform.
            records.append(
                {
                    k: v
                    for k, v in trace.items()
                    if k
                    in (
                        "shotIQ",
                        "counts",
                        "assignedCounts",
                        "protocol",
                        "value",
                        "x",
                        "slice",
                    )
                }
            )
    return {
        **result,
        "points": points,
        "slices": slices,
        "metric": slices[0]["metric"],
        "analysis": {
            **summarize(method, family, records, slices),
            **extract(method, family, records, slices),
        },
    }
