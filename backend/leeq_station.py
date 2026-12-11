"""Pulse-level virtual station. All frequencies are MHz and sample times ns on the API."""

import json
import math
from functools import lru_cache
from importlib import metadata
from threading import Lock

from .common import ROOT, APIError, digest

REVISION = "6754084ee3c0679d54426a0cbc4fc31079b3814b"
SCHEMA = 1
RATE = 1000  # LeeQ MS/s, 1 ns per complex baseband sample
NOTCH_DEPTH = 0.72  # normalized feed-through minus this fraction of the cavity pole


def fixed_station():
    # Project the physical ports of the same fixed v3 profile as the blueprint.
    # Only passive configuration is read; no instrument adapter is constructed.
    profile = json.loads(
        (ROOT / "adapters/arclight_profile_v3.json").read_text(encoding="utf-8")
    )
    instrument = profile["instrument"]
    return {
        "id": "f8-virtual",
        "profileId": profile["id"],
        "label": "八号机 · 固定虚拟测控链",
        "sampleRateMSps": RATE,
        "ports": {
            "XY": instrument["xyPhysical"],
            "Read in": instrument["readoutPhysical"],
            "Read out": instrument["adcPhysical"],
        },
    }


STATION = fixed_station()
EXPERIMENTS = {"rabi": "幅度 Rabi", "resonator": "读出腔扫频"}
CHIPS = {
    "a": {
        "label": "虚拟芯片 A · Rabi 标定",
        "qubits": {
            "Q0": (4982.0, 6742.0, 8.0, -4.0, "kono"),
            "Q1": (5120.0, 6798.0, 6.0, -3.0, None),
        },
    },
    "b": {
        "label": "虚拟芯片 B · 腔谱标定",
        "qubits": {
            "Q0": (4860.0, 10470.0, 8.0, -4.0, "sett"),
            "Q1": (5085.0, 7102.0, 5.0, -2.0, None),
        },
    },
}
SHAPES = ("square", "gaussian", "blackman")
LIMITS = {
    "xyScale": (0, 1.5),
    "xyWidthNs": (4, 256),
    "xyPhaseDeg": (-360, 360),
    "driveDetuningMHz": (-20, 20),
    "readAmp": (0.01, 1.5),
    "readPhaseDeg": (-360, 360),
    "readWidthNs": (32, 1600),
    "readDetuningMHz": (-24, 24),
    "gateStartNs": (0, 1600),
    "gateWidthNs": (1, 1600),
}
DEFAULT = {
    "xyWidthNs": 40,
    "xyPhaseDeg": 0,
    "driveDetuningMHz": 0,
    "xyShape": "square",
    "readAmp": 1.0,
    "readPhaseDeg": 0,
    "readShape": "square",
    "readWidthNs": 880,
    "readDetuningMHz": 0,
    "gateStartNs": 640,
    "gateWidthNs": 192,
}
IMPORT_LOCK = Lock()


@lru_cache(maxsize=1)
def runtime():
    # LeeQ imports its experiment framework on first use. Keep optional SDK imports
    # off the controller startup path and initialize its shape registry only once.
    with IMPORT_LOCK:
        try:
            from leeq.compiler.utils.pulse_shape_utils import PulseShapeFactory
            from leeq.theory.simulation.numpy.rotated_frame_simulator import (
                VirtualTransmon,
            )

            package = metadata.distribution("leeq")
            provenance = json.loads(package.read_text("direct_url.json") or "{}").get(
                "vcs_info", {}
            )
            commit = provenance.get("commit_id")
            if commit and commit != REVISION:
                raise APIError(
                    "LEEQ_VERSION",
                    "LeeQ 版本与已验证版本不同，请安装 requirements-leeq.txt。",
                    503,
                )
            return (
                PulseShapeFactory(),
                VirtualTransmon,
                {"name": "LeeQ", "version": package.version, "commit": commit},
            )
        except ImportError as exc:
            raise APIError(
                "LEEQ_UNAVAILABLE",
                "请在启动平台的 Python 环境安装 requirements-leeq.txt。",
                503,
            ) from exc


def catalog():
    return {
        "station": STATION,
        "chips": [
            {"id": k, "label": v["label"], "qubits": list(v["qubits"])}
            for k, v in CHIPS.items()
        ],
        "experiments": EXPERIMENTS,
        "shapes": SHAPES,
        "limits": LIMITS,
        "defaults": {e: defaults(e) for e in EXPERIMENTS},
    }


def defaults(experiment):
    return {**DEFAULT, "xyScale": 1.0 if experiment == "rabi" else 0.0}


def validate(body):
    if not isinstance(body, dict):
        raise APIError("LEEQ_REQUEST", "模拟请求必须是对象。")
    chip, qubit, experiment = (body.get(k) for k in ("chip", "qubit", "experiment"))
    if (
        not all(isinstance(v, str) for v in (chip, qubit, experiment))
        or chip not in CHIPS
        or qubit not in CHIPS[chip]["qubits"]
        or experiment not in EXPERIMENTS
    ):
        raise APIError("LEEQ_SELECTION", "请选择已登记的芯片、比特和实验。")
    controls = defaults(experiment)
    changes = body.get("controls", {})
    if not isinstance(changes, dict) or set(changes) - controls.keys():
        raise APIError("LEEQ_CONTROL", "包含未识别的脉冲参数。")
    controls.update(changes)
    for key, (low, high) in LIMITS.items():
        val = controls[key]
        if (
            type(val) not in (int, float)
            or not math.isfinite(val)
            or not low <= val <= high
        ):
            raise APIError("LEEQ_RANGE", f"{key} 应在 {low} 到 {high} 之间。")
        if key.endswith("Ns") and int(val) != val:
            raise APIError("LEEQ_SAMPLE_GRID", "时序须落在 1 ns 采样网格。")
        controls[key] = int(val) if key.endswith("Ns") else float(val)
    if controls["xyShape"] not in SHAPES or controls["readShape"] not in SHAPES:
        raise APIError("LEEQ_SHAPE", "请选择支持的脉冲包络。")
    if controls["gateStartNs"] + controls["gateWidthNs"] > controls["readWidthNs"]:
        raise APIError("LEEQ_GATE", "积分窗必须落在读出脉冲内，起点相对 Read in。")
    return {
        "chip": chip,
        "qubit": qubit,
        "experiment": experiment,
        "controls": controls,
    }


@lru_cache(maxsize=1)
def kono_fit():
    import numpy as np
    from scipy.optimize import least_squares

    # The manifest preserves the original signed receiver quadrature in mV.
    doc = json.loads(
        (ROOT / "data/published/coherence/manifest.json").read_text(encoding="utf-8")
    )
    src = next(s for s in doc["sources"] if s["id"] == "kono2024-correlated")
    trace = next(c for c in src["curves"] if c["id"] == "kono24-rabi_amplitude-1")
    x, y = np.asarray(trace["x"]), np.asarray(trace["y"])
    training = np.arange(len(x)) % 4 != 2
    a, b = x[training], y[training]

    def residual(p):
        return p[0] + p[1] * np.sin(p[2] * a) ** 2 - b

    fit = least_squares(
        residual,
        [b[0], max(b) - min(b), 1.6],
        bounds=([-np.inf, 0, 0.1], [np.inf, np.inf, np.pi]),
    )
    if not fit.success:
        raise APIError("LEEQ_FIT", "幅度 Rabi 标定未收敛。", 422)
    return (
        x,
        y,
        fit.x,
        {
            "record": trace["id"],
            "quantity": "接收 I (mV)",
            "url": src["data_url"],
            "source": trace["provenance"],
            "hash": digest(trace),
            "license": src["license"],
        },
    )


@lru_cache(maxsize=1)
def sett_fit():
    import numpy as np

    from .qutip_extended_models import _spectral_fit

    doc = json.loads((ROOT / "config/leeq-sett-iq.json").read_text(encoding="utf-8"))
    x, i, q = np.asarray(doc["rows"]).T
    training = np.arange(len(x)) % 4 != 2
    fit = _spectral_fit("ro_s21", x[training] * 1e9, (i + 1j * q)[training])
    if not fit:
        raise APIError("LEEQ_FIT", "腔谱复数标定未收敛。", 422)
    return (
        x * 1000,
        i + 1j * q,
        fit,
        {
            "record": doc["recordId"],
            "quantity": "接收 I/Q (a.u.)",
            "url": doc["url"],
            "source": doc["source"],
            "hash": doc["sha256"],
            "license": doc["license"],
        },
    )


def qubit_model(recipe, levels=2):
    _, transmon, _ = runtime()
    fq, fr, width, shift, reference = CHIPS[recipe["chip"]]["qubits"][recipe["qubit"]]
    gain_mhz, offset, gain, slope, ref_mhz = 6.25, 1 + 0j, -NOTCH_DEPTH + 0j, 0.0, fr
    unit = "a.u."
    if reference == "sett":
        _, _, fit, _ = sett_fit()
        fr, width = fit["resonanceHz"] / 1e6, fit["linewidthHz"] / 1e6
        offset, gain = complex(*fit["offset"]), complex(*fit["gain"])
        slope, ref_mhz = (
            fit["receiverPhaseSlopeRadPerHz"] * 1e6,
            fit["referenceHz"] / 1e6,
        )
    device = transmon(
        recipe["qubit"],
        fq,
        -230.0,
        50.0,
        40.0,
        fr,
        readout_linewith=width,
        readout_dipsersive_shift=shift,
        truncate_level=levels,
    )
    if reference == "kono":
        _, _, (base, contrast, angle), _ = kono_fit()
        # LeeQ uses 2π × drive(MHz) × width(µs) as the exponent of Pauli X.
        gain_mhz = angle / (2 * math.pi * DEFAULT["xyWidthNs"] * 0.001)
        h0, h1 = device.get_resonator_response(fr)[:2]
        gain = contrast / (h1 - h0)
        offset = base - gain * h0
        unit = "mV"
    return device, reference, (gain_mhz, offset, gain, slope, ref_mhz), unit


def sweep_axis(recipe, device, source):
    import numpy as np

    if recipe["experiment"] == "rabi":
        if source == "kono":
            x, obs, _, evidence = kono_fit()
            return x, obs, evidence
        return np.linspace(0, 1, 41), None, None
    if source == "sett":
        x, obs, _, evidence = sett_fit()
        return x, obs, evidence
    return (
        np.linspace(device.readout_frequency - 20, device.readout_frequency + 20, 41),
        None,
        None,
    )


def pulse(shape, amplitude, phase_deg, width_ns):
    import numpy as np

    factory, _, _ = runtime()
    return np.asarray(
        factory.compile_pulse_shape(
            shape,
            sampling_rate=RATE,
            width=width_ns / 1000,
            amp=amplitude,
            phase=math.radians(phase_deg),
            trunc=1,
        ),
        dtype=complex,
    )


def components(signal):
    return {"i": signal.real.tolist(), "q": signal.imag.tolist()}


def readout_fields(c, device, calibration, fr, *, pole_offset_mhz=0.0):
    """Common Read in and state-conditioned Read out at the ends of 1 ns intervals."""
    import numpy as np
    from scipy.signal import lfilter

    _, offset, gain, slope, ref_mhz = calibration
    read = pulse(c["readShape"], c["readAmp"], c["readPhaseDeg"], c["readWidthNs"])
    incident = np.pad(read, (0, 112))
    gamma = math.pi * device.readout_linewidth / 1000
    phase = np.exp(1j * (fr - ref_mhz) * slope)
    fields = []
    for pole in device.get_resonator_response(fr - pole_offset_mhz):
        a = np.exp(-gamma / pole)
        field = lfilter([pole * (1 - a)], [1, -a], incident)
        fields.append(phase * (offset * incident + gain * field))
    return incident, fields


def point(recipe, device, calibration, coord, with_trace):
    import numpy as np

    c = recipe["controls"]
    is_rabi = recipe["experiment"] == "rabi"
    drive_amp = c["xyScale"] * (coord if is_rabi else 1.0)
    fq = device.qubit_frequency + c["driveDetuningMHz"]
    fr = (device.readout_frequency if is_rabi else coord) + c["readDetuningMHz"]
    xy = pulse(c["xyShape"], drive_amp, c["xyPhaseDeg"], c["xyWidthNs"])
    drive_gain = calibration[0]
    device.reset_state()
    # At resonance these fixed-phase slices commute. Off resonance retain sample ordering.
    if c["driveDetuningMHz"]:
        for sample in xy:
            device.apply_drive(fq, np.array([sample * drive_gain]), RATE)
        device.apply_drive(fq, np.zeros(24), RATE)
    else:
        device.apply_drive(fq, xy * drive_gain, RATE)
    rho = (
        device._density_matrix.copy()
    )  # LeeQ exposes populations but no public complex coherence accessor.
    pops = np.diag(rho).real
    start = len(xy) + 24
    u, fields = readout_fields(c, device, calibration, fr)
    out = sum(pop * field for pop, field in zip(pops, fields))
    gate = c["gateStartNs"]
    iq = np.mean(out[gate : gate + c["gateWidthNs"]])
    value = {
        "x": float(coord),
        "i": float(iq.real),
        "q": float(iq.imag),
        "p1": float(pops[1]),
    }
    if with_trace:
        value.update(
            xy=components(xy),
            readIn=components(u),
            readOut=components(out),
            rho={"real": rho.real.tolist(), "imag": rho.imag.tolist()},
            readStartNs=start,
            gateNs=[start + gate, start + gate + c["gateWidthNs"]],
            dtNs=1,
            driveMHz=fq,
            readMHz=fr,
            driveAmplitude=float(drive_amp),
        )
    return value


def model_identity(recipe, device, calibration, engine, evidence):
    return digest(
        [
            SCHEMA,
            engine,
            STATION,
            recipe,
            calibration[0],
            device.qubit_frequency,
            device.readout_frequency,
            device.readout_linewidth,
            device.readout_dipsersive_shift,
            [[z.real, z.imag] for z in calibration[1:]],
            evidence and evidence["hash"],
        ]
    )


def calculate(body, *, detail=False, capture=None, scan=None):
    recipe = validate(body)
    engine = runtime()[2]
    device, source, calibration, unit = qubit_model(recipe)
    x, observed, evidence = sweep_axis(recipe, device, source)
    if scan is not None:
        import numpy as np
        recipe = {**recipe, "scan": scan}
        origin = device.readout_frequency if recipe["experiment"] == "resonator" else 0
        x = origin + np.linspace(scan["start"], scan["stop"], scan["points"])
        # Published observations belong to the source coordinates only.
        observed, evidence = None, None
    identity = model_identity(recipe, device, calibration, engine, evidence)
    if detail:
        idx = body.get("index")
        if body.get("runId") != identity:
            raise APIError("LEEQ_RUN", "运行参数已改变，请重新计算曲线。", 409)
        if type(idx) is not int or not 0 <= idx < len(x):
            raise APIError("LEEQ_INDEX", "扫描点不在本次曲线上。")
        return {
            "runId": identity,
            "index": idx,
            "point": point(recipe, device, calibration, x[idx], True),
        }
    middle = len(x) // 2
    points = []
    for idx, coord in enumerate(x):
        sample = point(recipe, device, calibration, coord, capture is not None or idx == middle)
        points.append({key: sample[key] for key in ("x", "i", "q", "p1")})
        if idx == middle:
            middle_point = sample
        if capture is not None:
            capture(sample)
    score = None
    comparable = observed is not None and recipe["controls"] == defaults(
        recipe["experiment"]
    )
    if observed is not None:
        errors = []
        for idx, (p, obs) in enumerate(zip(points, observed)):
            p["observedI"] = float(obs.real)
            p["role"] = "holdout" if idx % 4 == 2 else "calibration"
            if source == "sett":
                p["observedQ"] = float(obs.imag)
            if comparable and p["role"] == "holdout":
                errors.append(
                    complex(
                        p["i"] - obs.real, p["q"] - obs.imag if source == "sett" else 0
                    )
                )
        if errors:
            score = {
                "count": len(errors),
                "train": len(points) - len(errors),
                "rmseI": math.sqrt(sum(e.real**2 for e in errors) / len(errors)),
                "rmseQ": math.sqrt(sum(e.imag**2 for e in errors) / len(errors))
                if source == "sett"
                else None,
            }
    return {
        "runId": identity,
        "recipe": recipe,
        "engine": engine,
        "station": STATION,
        "unit": unit,
        "cavity": {
            "groundMHz": device.readout_frequency,
            "linewidthMHz": device.readout_linewidth,
            "excitedMHz": device.readout_frequency - device.readout_dipsersive_shift,
        },
        "axis": "驱动幅度设定 (a.u.)"
        if recipe["experiment"] == "rabi"
        else "名义探测频率 (MHz)",
        "record": evidence,
        "score": score,
        "points": points,
        "index": middle,
        "point": middle_point,
    }
