"""Virtual control sequences and conditioning axes for the owned blueprint procedures."""

import math
from itertools import product

import numpy as np

from .console_dynamics import ANH, cliffords, ideal_rotation

ALLXY = [
    "II",
    "XX",
    "YY",
    "XY",
    "YX",
    "xI",
    "yI",
    "xy",
    "yx",
    "xY",
    "yX",
    "Xy",
    "Yx",
    "xX",
    "Xx",
    "yY",
    "Yy",
    "XI",
    "YI",
    "xx",
    "yy",
]
BASES = ["".join(p) for p in product("XYZ", repeat=2)]
INPUTS = list(product(["0", "1", "+", "+i"], repeat=2))


def conditions(method, family):
    def rows(key, values, label):
        return [(label + str(v), {key: v}) for v in values]

    if family == "cavity_power":
        return rows("power", [0.3, 0.65, 1.0], "探测幅度 × ")
    if (
        family in ("cavity_bias", "coupler_cavity", "flux_spectrum")
        or method == "sq_t1_frequency"
    ):
        return rows("bias", [-0.25, 0.0, 0.25], "虚拟偏置 ")
    if family == "opt_read":
        return [
            (f"幅度 × {power} · 制备 {s}", dict(power=power, prep=s))
            for power, s in product([0.35, 0.7, 1.0], range(2))
        ]
    if family == "shelve":
        return rows("shelve", [0, 1], "Shelving ")
    if family in ("amplify", "drag", "cz_amp", "phase") or method == "sq_rabi12":
        ns = [1, 3, 5] if family != "phase" else [1, 2, 3]
        if family == "phase":
            return [
                (f"N={n} · {sp}{b}", dict(repeats=n, spectator=sp, basis=b))
                for n, sp, b in product(ns, (0, 1), "XY")
            ]
        return rows("repeats", ns, "N = ")
    if family == "two_photon":
        return rows("strength", [0.45, 0.9], "探测驱动 × ")
    if family == "spectrum":
        return rows("enabled", [1, 0], "频谱驱动 ")
    if family == "ramsey":
        return rows("basis", "XY", "分析基 ")
    if family == "zz":
        return [
            (f"旁观态 {s} · {b}", dict(spectator=s, basis=b))
            for s, b in product(range(2), "XY")
        ]
    if family == "swap" and method == "tq_exchange_off":
        return [
            (f"耦合 × {amp} · |{prep}⟩", dict(coupling=amp, prep=prep))
            for amp, prep in product([0.0, 0.5, 1.0], ["01", "10"])
        ]
    if family in ("swap", "chevron"):
        return rows("detune", [-12.0, 0.0, 12.0], "失谐 MHz ")
    if family == "cz_rough":
        return [("回归 |11⟩", dict(return11=True))] + [
            (f"旁观态 {sp} · {b}", dict(spectator=sp, basis=b))
            for sp, b in product(range(2), "XY")
        ]
    if family == "leakage":
        return rows("prep", ["00", "01", "10", "11"], "输入 ")
    if family == "truth":
        return rows("enabled", [1, 0], "CZ 开启 ")
    if method == "tq_process_tomography":
        return [(f"输入 |{a}⟩⊗|{b}⟩", dict(prep=[a, b])) for a, b in INPUTS]
    if method == "tq_optimizer":
        branches = [("回归 |11⟩", {"return11": True})] + [
            (f"旁观态 {sp} · {b}", dict(spectator=sp, basis=b))
            for sp, b in product(range(2), "XY")
        ]
        return [
            (f"{d:g} MHz · {name}", {"detune": d, **params})
            for d, (name, params) in product([-8.0, 0.0, 8.0], branches)
        ]
    if family in ("rb", "xeb"):
        if method == "sq_drag_irb":
            return [
                (f"线路 {s} · {name}", dict(circuit=s, interleave=v))
                for s, (name, v) in product(
                    range(3), [("参考", False), ("交错 Xπ", True)]
                )
            ]
        return rows("circuit", [0, 1, 2], "随机线路 ")
    if method == "tq_local_phase":
        return rows("corrected", [0, 1], "局域相位补偿 ")
    return [("主扫描", {})]


def build(seq, method, family, x, cond, rng):
    c = seq.c
    drive, wait, prepare, analyze, interact = (
        seq.drive,
        seq.wait,
        seq.prepare,
        seq.analyze,
        seq.interaction,
    )
    width = c["xyWidthNs"]
    gate = c.get("czWidthNs", 30)
    repeats = cond.get("repeats", 1)
    basis = cond.get("basis", "X")
    meta = {}
    metric = "P1"

    def cz(n=1, **kw):
        for _ in range(n):
            interact(gate, **kw)

    if (
        family in ("cavity_bias", "coupler_cavity", "cavity_power", "flux_spectrum")
        or method == "sq_t1_frequency"
    ):
        if "bias" in cond:
            seq.event(
                "Coupler bias" if family == "coupler_cavity" else "Z bias",
                0,
                0,
                "静态工作点",
                biasAU=cond["bias"],
            )
    if family in ("cavity_power", "cavity_bias", "coupler_cavity"):
        return "IQ_ABS", meta
    if family == "opt_read":
        prepare(0, str(cond["prep"]))
        return "IQ_ABS", meta
    if family in ("spectrum", "flux_spectrum", "two_photon", "spectrum12"):
        shift = 50 * cond.get("bias", 0.0)
        if family == "spectrum12":
            prepare(0, "1")
        offset = (
            ANH / 2
            if family == "two_photon"
            else ANH
            if family == "spectrum12"
            else 0.0
        )
        amp = cond.get("strength", 0.1) * cond.get("enabled", 1)
        drive(
            turns=amp, width=width * 8, delta=offset + x, bias=shift, label="频谱探测"
        )
        metric = "P2" if family in ("two_photon", "spectrum12") else "P1"
    elif family == "rabi12":
        prepare(0, "1")
        for _ in range(repeats):
            drive(turns=x / math.sqrt(2), delta=ANH, label="f12 驱动")
        metric = "P2"
    elif family == "time_rabi":
        drive(width=int(x), label="可变时长 XY")
    elif family in ("shape_rabi", "amplify"):
        for _ in range(5 if method.endswith("repeat5") else repeats):
            drive(turns=x, label="同轴重复门")
    elif family == "half":
        turns, axes = [
            (0.5, [0]),
            (0.5, [0, 0]),
            (0.5, [0, math.pi]),
            (0.5, [math.pi / 2, math.pi / 2]),
        ][int(x)]
        for axis in axes:
            drive(turns=turns, axis=axis)
    elif family == "drag":
        for _ in range(repeats):
            drive(turns=0.5 if "half" in method else 1, drag=x, label="DRAG 正转")
            drive(turns=0.5, axis=math.pi / 2, drag=x, label="DRAG 正交分析")
        metric = "P2"
    elif family == "xy_z":
        # Simultaneous rectangular detuning and a compiled XY drive. Split at actual pulse edges.
        txy = max(0, -int(x))
        tz = max(0, int(x))
        u = c["xyScale"] * 250 / (seq.devices[0][2][0] * 40)
        from .console_dynamics import envelope, propagator, ANN, N, station

        shape = (
            envelope(c["xyShape"], width)
            * u
            * np.exp(1j * math.radians(c["xyPhaseDeg"]))
        )
        seq.event("Z " + seq.targets[0], tz, width, "时延扫描", levelMHz=38.0)
        seq.event(
            "XY " + seq.targets[0],
            txy,
            width,
            "XYπ",
            carrierMHz=seq.devices[0][0].qubit_frequency + c["driveDetuningMHz"],
            wave=station.components(shape),
        )
        seq.first_xy = (
            shape,
            seq.devices[0][0].qubit_frequency + c["driveDetuningMHz"],
            txy,
        )
        total = max(tz, txy) + width
        for t in range(total):
            z = 38.0 if tz <= t < tz + width else 0.0
            a = (
                shape[t - txy]
                * np.exp(-1j * 2 * math.pi * c["driveDetuningMHz"] * (t - txy) / 1000)
                if txy <= t < txy + width
                else 0.0
            )
            h = np.diag(ANH * N * (N - 1) / 2 + z * N) + seq.devices[0][2][0] * (
                a * ANN.T + np.conj(a) * ANN
            )
            seq.evolve(propagator(h, 1), 1)
    elif family in ("iq", "iq3", "shelve"):
        prepare(0, str(int(x)))
        if cond.get("shelve") and x == 1:
            drive(turns=1 / math.sqrt(2), delta=ANH, label="Shelving 1→2")
        metric = "IQ_ABS"
    elif family == "relax":
        prepare(0, "1")
        wait(x, shift=50 * cond.get("bias", 0))
    elif family in ("ramsey", "echo"):
        drive(turns=0.5, label="制备 π/2")
        n = c.get("echoCount", 1) if family == "echo" else 0
        edges = [0] + [round(x * (k + 0.5) / n) for k in range(n)] + [int(x)]
        for i, (a, b) in enumerate(zip(edges, edges[1:])):
            wait(b - a)
            if i < n:
                drive(axis=math.pi / 2, label="重聚焦 Yπ")
        phase = 2 * math.pi * (
            c.get("ramseyMHz", 0) + c["driveDetuningMHz"]
        ) * x / 1000 + (math.pi / 2 if basis == "Y" else 0)
        drive(turns=0.5, axis=phase, label=basis + " 正交分析")
    elif family == "allxy":
        word = ALLXY[int(x)]
        for gate_name in word:
            if gate_name == "I":
                wait(width, label="等长空门")
            else:
                drive(
                    turns=0.5 if gate_name.islower() else 1,
                    axis=math.pi / 2 if gate_name.upper() == "Y" else 0,
                    label=gate_name,
                )
        meta["gates"] = word
    elif family == "rb":
        group = cliffords()
        total = np.eye(2, dtype=complex)
        words = []
        for _ in range(int(x)):
            u, word = group[int(rng.integers(len(group)))]
            total = u @ total
            words.append(list(word))
            for axis in word:
                drive(turns=0.5, axis=axis * math.pi / 2, drag=c.get("dragNs", 0))
            if cond.get("interleave"):
                drive(drag=c.get("dragNs", 0), label="交错 Xπ")
                total = ideal_rotation(1, 0) @ total
        u, word = max(group, key=lambda item: abs(np.trace(item[0] @ total)))
        for axis in word:
            drive(
                turns=0.5,
                axis=axis * math.pi / 2,
                drag=c.get("dragNs", 0),
                label="逆 Clifford",
            )
        meta.update(
            cliffordWords=words,
            inverseWord=list(word),
            idealReturn=float(abs((u @ total)[0, 0]) ** 2),
        )
        metric = "P0"
    elif family == "xeb":
        dim = 4 if seq.pair else 2
        ideal = np.eye(dim, dtype=complex)[:, 0]
        axes = []
        for _ in range(int(x)):
            layer = rng.integers(8, size=len(seq.devices)).tolist()
            local = []
            for q, angle in enumerate(layer):
                drive(q, 0.5, angle * math.pi / 4, label="随机 π/2")
                local.append(ideal_rotation(0.5, angle * math.pi / 4))
            if seq.pair:
                cz()
                ideal = np.diag([1, 1, 1, -1]) @ np.kron(*local) @ ideal
            else:
                ideal = local[0] @ ideal
            axes.append(layer)
        meta.update(idealProbabilities=(abs(ideal) ** 2).tolist(), randomAxes=axes)
        metric = "XEB"
    elif family == "swap":
        for q, v in enumerate(cond.get("prep", "10")):
            prepare(q, v)
        interact(
            x,
            cz=False,
            coupling=cond.get("coupling", 1) * c["couplingMHz"],
            detune=cond.get("detune", 0),
        )
        metric = "P01"
    elif family == "zz":
        prepare(0, str(cond["spectator"]))
        prepare(1, "+")
        # Postulate an explicit diagonal idle ZZ interaction, distinct from the dressed exchange model.
        if method == "tq_residual_zz":
            from .console_dynamics import N, TAU

            zz = 0.18
            seq.event("Coupler", seq.t, x, "空闲交叉 Kerr", levelMHz=0.0, zzMHz=zz)
            seq.evolve(
                np.diag(np.exp(-1j * TAU * x * (zz * N[:, None] * N).ravel())), int(x)
            )
        else:
            det = seq.devices[1][0].qubit_frequency - seq.devices[0][0].qubit_frequency
            interact(x, cz=False, detune=det, coupling=c["couplingMHz"])
        drive(
            1,
            -0.5 if basis == "X" else 0.5,
            (math.pi / 2 if basis == "X" else 0.0)
            + 2 * math.pi * c["ramseyMHz"] * x / 1000,
            label=basis + " 条件分析",
        )
        meta.update(
            analysisTarget=seq.targets[1],
            targetIndex=1,
            analysisBasis=basis,
            spectator=cond["spectator"],
        )
        metric = "PARTNER1"
    elif family in ("chevron", "cz_amp") or (
        family == "cz_rough" and cond.get("return11")
    ):
        prepare(0, "1")
        prepare(1, "1")
        if family == "chevron":
            interact(x, detune=cond["detune"])
        elif family == "cz_amp":
            cz(repeats, coupling=c["couplingMHz"] * x)
        else:
            cz(detune=x)
        metric = "LEAK" if method == "tq_cz_return" else "P11"
    elif family == "cz_timing":
        prepare(0, "1")
        delay = int(x)
        begin = seq.t
        # In the shared f01 frame the qubits exchange while the two gate windows overlap.
        from .console_dynamics import ANN, N, propagator

        z0 = max(0, -delay)
        j0 = max(0, delay)
        idle = seq.devices[1][0].qubit_frequency - seq.devices[0][0].qubit_frequency
        seq.event("Z " + seq.targets[1], begin + z0, gate, "调谐至共振", levelMHz=-idle)
        seq.event("Coupler", begin + j0, gate, "交换窗", levelMHz=c["couplingMHz"])
        edges = sorted({0, z0, j0, z0 + gate, j0 + gate})
        for a, b in zip(edges, edges[1:]):
            dt = b - a
            delta = 0.0 if z0 <= a < z0 + gate else idle
            j = c["couplingMHz"] if j0 <= a < j0 + gate else 0.0
            h = np.diag(
                (
                    ANH * (N[:, None] * (N[:, None] - 1) + N * (N - 1)) / 2 + delta * N
                ).ravel()
            ) + j * (np.kron(ANN.T, ANN) + np.kron(ANN, ANN.T))
            seq.evolve(propagator(h, dt), dt)
        metric = "P01"
    elif family in ("phase", "phase_check", "cz_rough"):
        idx = int(x) if family == "phase_check" else 0
        target = idx // 4 if family == "phase_check" else 1
        spectator = cond.get("spectator", (idx % 4) // 2)
        basis = cond.get("basis", "XY"[idx % 2])
        prepare(1 - target, str(spectator))
        prepare(target, "+")
        if method != "tq_gateoff_reference":
            cz(repeats, detune=x if family in ("phase", "cz_rough") else 0.0)
        correction = 0.0
        if cond.get("corrected"):
            # Calculate the modeled gate's local Z from a separate |+0> / |0+> reference.
            ref = type(seq)(
                {"controls": c, "qubit": seq.targets[0], "partner": seq.targets[1]},
                seq.devices,
            )
            ref.prepare(target, "+")
            ref.interaction(gate)
            idx1 = 3 if target == 0 else 1
            correction = float(np.angle(ref.rho[idx1, 0]))
        drive(
            target,
            -0.5 if basis == "X" else 0.5,
            (math.pi / 2 if basis == "X" else 0.0) + correction,
            label=basis + " 相位分析",
        )
        meta.update(
            analysisTarget=seq.targets[target],
            targetIndex=target,
            analysisBasis=basis,
            spectator=spectator,
            frameCorrectionRad=correction,
        )
        metric = "ANALYZED1"
    elif family in ("leakage", "truth"):
        prep = cond.get("prep", format(int(x), "02b"))
        for q, v in enumerate(prep):
            prepare(q, v)
        cz(int(x) if family == "leakage" else cond.get("enabled", 1))
        meta["prepared"] = prep
        metric = "LEAK" if family == "leakage" else "RETURN"
    elif family == "tomography":
        for q, state in enumerate(cond.get("prep", ["+", "+"])):
            prepare(q, state)
        cz()
        bases = BASES[int(x)]
        for q, b in enumerate(bases):
            analyze(q, b)
        meta["basis"] = bases
        metric = "CORR"
    elif family == "bell":
        prepare(0, "1")
        interact(round(1000 / (8 * c["couplingMHz"])), cz=False)
        bases = ["XY", "YX", "ZZ"][int(x)]
        for q, b in enumerate(bases):
            analyze(q, b)
        meta["basis"] = bases
        metric = "CORR"
    elif family == "opt_cz":
        if cond.get("return11"):
            prepare(0, "1")
            prepare(1, "1")
        else:
            prepare(0, str(cond["spectator"]))
            prepare(1, "+")
        cz(coupling=x * c["couplingMHz"], detune=cond["detune"])
        if cond.get("return11"):
            metric = "LEAK"
        else:
            analyze(1, basis)
            meta.update(
                analysisTarget=seq.targets[1],
                targetIndex=1,
                analysisBasis=basis,
                spectator=cond["spectator"],
            )
            metric = "PARTNER1"
    else:
        raise ValueError("Unknown acquisition family " + family)
    return metric, meta
