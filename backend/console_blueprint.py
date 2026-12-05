"""The console projects the platform's ownership catalog; protocol axes are in laboratory units."""

from dataclasses import asdict, dataclass
from functools import lru_cache
import json

from .catalog import Catalog, FULL_SINGLE_AUXILIARY, SCIENCE_METHODS
from .common import ROOT, APIError, number
from . import leeq_station as station


@dataclass(frozen=True)
class Sweep:
    label: str
    unit: str
    start: float
    stop: float
    points: int
    low: float
    high: float
    kind: str = "continuous"


def cases(label, count):
    return Sweep(label, "序号", 0, count - 1, count, 0, count - 1, "fixed")


TIME = Sweep("自由演化时间", "ns", 0, 80000, 17, 0, 500000, "integer")
FREQ = Sweep("驱动频偏", "MHz", -16, 16, 33, -100, 100)
CAVITY = Sweep("探测频偏", "MHz", -16, 16, 25, -100, 100)
AMPLITUDE = Sweep("驱动幅度系数", "a.u.", 0, 1.5, 25, 0, 2)
DRAG = Sweep("导数正交系数", "ns", -3, 3, 17, -12, 12)
DEPTH = Sweep("随机线路深度", "层", 1, 8, 8, 1, 32, "integer")
GATE = Sweep("耦合时长", "ns", 0, 80, 21, 0, 400, "integer")
DELAY = Sweep("相对时延", "ns", -40, 40, 17, -160, 160, "integer")
FLUX = Sweep("虚拟偏置", "a.u.", -0.4, 0.4, 17, -1, 1)
DETUNE = Sweep("避交叉失谐", "MHz", -18, 18, 17, -80, 80)
COUPLING = Sweep("耦合幅度系数", "a.u.", 0.7, 1.3, 15, 0.1, 2)
PROCEDURE_ALIAS = {"ro_resonator_survey": "resonator", "sq_rabi_amplitude": "rabi"}

# Each row is an actual sequence family. Distinct members retain their ID in the archive.
FAMILIES = {
    "cavity_power": (CAVITY, "ro_power_shift"),
    "cavity_bias": (CAVITY, "ro_bias_map ro_flux_scan"),
    "coupler_cavity": (CAVITY, "tq_coupler_resonator_map"),
    "spectrum": (FREQ, "sq_spectroscopy sq_flux_point_recheck"),
    "flux_spectrum": (FREQ, "sq_flux_map"),
    "two_photon": (FREQ, "sq_anharmonicity"),
    "spectrum12": (FREQ, "sq_shelve_spectrum12"),
    "rabi12": (AMPLITUDE, "sq_rabi12 sq_shelve_rabi12"),
    "time_rabi": (
        Sweep("XY 脉宽", "ns", 0, 160, 33, 0, 800, "integer"),
        "sq_rabi_time",
    ),
    "shape_rabi": (
        AMPLITUDE,
        "sq_shape_rabi_amplitude sq_shape_rabi_amplitude_repeat5",
    ),
    "amplify": (
        Sweep("门幅度系数", "a.u.", 0.85, 1.15, 21, 0.3, 1.7),
        "sq_amplitude_fine",
    ),
    "half": (cases("旋转门串", 4), "sq_shape_half_verify"),
    "drag": (DRAG, "sq_drag sq_drag_scan sq_drag_half_scan"),
    "xy_z": (DELAY, "sq_xy_z_timing"),
    "iq": (cases("制备态", 2), "ro_iq01"),
    "iq3": (cases("制备态", 3), "ro_iq012"),
    "shelve": (cases("制备态", 2), "sq_shelve_readout_compare"),
    "opt_read": (CAVITY, "ro_optimize"),
    "relax": (TIME, "sq_t1 sq_t1_frequency"),
    "ramsey": (
        Sweep("自由演化时间", "ns", 0, 8000, 33, 0, 500000, "integer"),
        "sq_ramsey sq_frequency_fine",
    ),
    "echo": (TIME, "sq_cpmg sq_echo"),
    "allxy": (cases("AllXY 门对", 21), "sq_allxy"),
    "rb": (DEPTH, "sq_rb sq_drag_irb"),
    "xeb": (DEPTH, "sq_xeb tq_xeb"),
    "swap": (GATE, "tq_exchange_off tq_iswap"),
    "zz": (
        Sweep("条件演化时间", "ns", 0, 1600, 25, 0, 50000, "integer"),
        "tq_residual_zz tq_dressed_zz",
    ),
    "chevron": (GATE, "tq_cz_chevron tq_cz_return"),
    "setup": (cases("波形合同", 1), "tq_cz_setup"),
    "cz_rough": (DETUNE, "tq_cz_rough"),
    "cz_timing": (DELAY, "tq_qz_cz_timing"),
    "cz_amp": (COUPLING, "tq_cz_amplitude_fine"),
    "phase": (DETUNE, "tq_cz_detune_fine"),
    "phase_check": (
        cases("分析线路", 8),
        "tq_gateoff_reference tq_cz_phase_verify tq_local_phase",
    ),
    "leakage": (Sweep("重复 CZ 次数", "次", 0, 8, 9, 0, 32, "integer"), "tq_leakage"),
    "truth": (cases("计算基输入", 4), "tq_truth_table"),
    "tomography": (
        cases("Pauli 分析基", 9),
        "tq_state_tomography tq_process_tomography",
    ),
    "bell": (cases("关联基", 3), "p0_bell"),
    "opt_cz": (COUPLING, "tq_optimizer"),
}
MODELS = {
    method: (family, axis)
    for family, (axis, ids) in FAMILIES.items()
    for method in ids.split()
}
EXTRA_LIMITS = {
    "shots": (32, 2048),
    "seed": (0, 2147483647),
    "echoCount": (1, 8),
    "czWidthNs": (4, 160),
    "couplingMHz": (1, 30),
    "ramseyMHz": (-8, 8),
    "dragNs": (-12, 12),
    "piAmplitude": (0.001, 1.5),
    "t1Us": (1, 500),
    "t2Us": (0.5, 1000),
}
EXTRA_DEFAULTS = {
    "shots": 256,
    "seed": 17,
    "echoCount": 4,
    "czWidthNs": 30,
    "couplingMHz": 12,
    "ramseyMHz": 0.5,
    "dragNs": 0,
    "t1Us": 50.0,
    "t2Us": 40.0,
}


@lru_cache(maxsize=1)
def groups():
    canonical = Catalog()
    path = ROOT / "vendor/experience/config/procedure_catalog.json"
    entries = {
        p["id"]: p for p in json.loads(path.read_text(encoding="utf-8"))["procedures"]
    }
    result = []
    for owner in canonical.owners:
        rows = []

        def add(pid, label, source):
            if any(r["id"] == pid for r in rows):
                return
            detail = entries.get(pid, {})
            method = PROCEDURE_ALIAS.get(pid, pid)
            rows.append(
                {
                    "id": pid,
                    "method": method,
                    "label": label,
                    "source": source,
                    "purpose": detail.get("purpose", label),
                    "sequence": detail.get("sequence", []),
                    "observables": detail.get("observables", []),
                    "primary": pid == owner["main_procedure_id"],
                    "kind": "compile" if pid == "tq_cz_setup" else "acquire",
                    "axis": asdict(MODELS[pid][1]) if pid in MODELS else None,
                }
            )

        for pid in owner["procedure_ids"]:
            add(pid, entries[pid]["name"], "蓝图")
        for parent, pid, label, _, _ in FULL_SINGLE_AUXILIARY:
            if parent == owner["id"]:
                add(pid, label, "完整流程")
        for pid, (label, parent, _) in SCIENCE_METHODS.items():
            if parent == owner["id"]:
                add(pid, label, "科学扩展")
        result.append(
            {
                "id": owner["id"],
                "label": owner["name"],
                "dependsOn": canonical.dependencies[owner["id"]],
                "domain": "单比特" if owner["id"].startswith("s") else "双比特流程",
                "methods": rows,
            }
        )
    return result


def methods():
    return {
        p["method"]: p["label"]
        for group in groups()
        for p in group["methods"]
        if p["method"] in MODELS
    }


def needs_pair(method):
    return method.startswith("tq_") or method == "p0_bell"


def defaults(method):
    family = MODELS[method][0]
    extra = ["seed", "shots"]
    if needs_pair(method):
        extra += ["czWidthNs", "couplingMHz"]
    if family in ("echo", "ramsey", "zz"):
        extra += ["ramseyMHz"]
    if method == "sq_cpmg":
        extra += ["echoCount"]
    if method == "sq_drag_irb":
        extra += ["dragNs"]
    if family not in ("setup", "cavity_power", "cavity_bias", "coupler_cavity"):
        extra += ["t1Us", "t2Us"]
    values = {**station.defaults("rabi"), **{k: EXTRA_DEFAULTS[k] for k in extra}}
    if family in ("echo", "zz"):
        values["ramseyMHz"] = 0.0
    return values


def validate(body):
    method = body["experiment"]
    baseline = defaults(method)
    changes = body.get("controls", {})
    if (
        isinstance(changes, dict)
        and "piAmplitude" in changes
        and method in {"ro_iq01", "ro_optimize", "sq_t1", "sq_cpmg", "sq_rb"}
    ):
        baseline["piAmplitude"] = changes["piAmplitude"]
    if not isinstance(changes, dict) or set(changes) - baseline.keys():
        raise APIError("CONSOLE_CONTROL", "该方法含有未登记的控制参数。")
    c = {**baseline, **changes}
    base = station.validate(
        {
            **body,
            "experiment": "rabi",
            "controls": {
                k: v for k, v in c.items() if k in station.DEFAULT or k == "xyScale"
            },
        }
    )
    for key, (lo, hi) in EXTRA_LIMITS.items():
        if key not in c:
            continue
        if (
            not number(c[key])
            or not lo <= c[key] <= hi
            or (
                key in ("shots", "seed", "echoCount", "czWidthNs")
                and type(c[key]) is not int
            )
        ):
            raise APIError("CONSOLE_CONTROL", f"{key} 超出有效范围。")
    if "t2Us" in c and c["t2Us"] > 2 * c["t1Us"]:
        raise APIError("CONSOLE_COHERENCE", "该耗散模型要求 T₂ ≤ 2T₁。")
    result = {**base, "experiment": method, "controls": {**c, **base["controls"]}}
    if "classifier" in body:
        classifier = body["classifier"]
        centers = classifier.get("centers") if isinstance(classifier, dict) else None
        if (
            method not in {"sq_t1", "sq_cpmg", "sq_rb"}
            or not isinstance(centers, list)
            or len(centers) != 2
            or not all(
                isinstance(z, list) and len(z) == 2 and all(number(v) for v in z)
                for z in centers
            )
            or centers[0] == centers[1]
            or not isinstance(classifier.get("sourceRun"), str)
        ):
            raise APIError(
                "CONSOLE_CLASSIFIER", "需要同一工作点的两个不同 IQ 中心及来源运行。"
            )
        result["classifier"] = {
            "centers": centers,
            "sourceRun": classifier["sourceRun"],
        }
    if needs_pair(method):
        available = station.CHIPS[base["chip"]]["qubits"]
        peer = body.get("partner", next(q for q in available if q != base["qubit"]))
        if not isinstance(peer, str) or peer == base["qubit"] or peer not in available:
            raise APIError("CONSOLE_PAIR", "请选择芯片内两个不同的比特。")
        result["partner"] = peer
    if "scan" in body:
        axis = MODELS[method][1]
        scan = body["scan"]
        if (
            axis.kind == "fixed"
            or not isinstance(scan, dict)
            or set(scan) != {"start", "stop", "points"}
        ):
            raise APIError("CONSOLE_SCAN", "该扫描轴配置无效。")
        a, b, n = scan["start"], scan["stop"], scan["points"]
        if not (
            number(a)
            and number(b)
            and axis.low <= a < b <= axis.high
            and type(n) is int
            and 2 <= n <= 81
        ):
            raise APIError(
                "CONSOLE_SCAN",
                f"扫描范围应在 {axis.low} 到 {axis.high} 之间，点数为 2–81。",
            )
        if axis.kind == "integer" and (int(a) != a or int(b) != b or n > b - a + 1):
            raise APIError("CONSOLE_SCAN", "时序与门次数扫描须使用互异整数。")
        result["scan"] = {**scan}
    return result
