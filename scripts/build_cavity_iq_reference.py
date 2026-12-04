"""Match Sett et al. Figure 1 measured receiver quadratures using the station's QuTiP engine.

From the repository root, with requirements-qutip.txt installed:
python -m scripts.build_cavity_iq_reference /path/to/Figure1.zip --output /tmp/cavity-iq.json
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import zipfile

import numpy as np
import qutip

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.qutip_extended_models import _spectral_fit, predict_point
from scripts.build_cavity_reference import CURVE_ID, MANIFEST, SOURCE_ID


MEMBER = "Figure1/S21_power_sweep_152_data_210823_21h50m19s.txt"
POWER_INDEX = 60


def read_measurement(archive, trace):
    with zipfile.ZipFile(archive) as source:
        raw = source.read(MEMBER)
    if hashlib.sha256(raw).hexdigest() != trace["raw_sha256"]:
        raise ValueError("The raw IQ file does not match the registered SHA-256.")
    rows = raw.decode("utf-8").splitlines()
    # The instrument export and the authors' companion Figure 1 notebook give these row offsets.
    if not all(rows[line].lstrip("% ").startswith(label)
               for line, label in [(1, "R_power_source ~dBm"), (7, "~Freq. trace GHz"),
                                   (13, "I"), (139, "Q")]):
        raise ValueError("Unexpected column labels or units in the instrument export.")
    power_dbm = np.fromstring(rows[4], sep=" ")
    frequency, i, q = [np.fromstring(rows[line], sep=" ") for line in (10, 136, 262)]
    if (power_dbm.size <= POWER_INDEX or power_dbm[POWER_INDEX] != 10
            or not frequency.size == i.size == q.size == 101):
        raise ValueError("Expected the registered +10 dBm source power row and 101 frequency samples.")
    frequency, iq = frequency[20:-20], (i + 1j * q)[20:-20]
    if not np.allclose(frequency, trace["x"], rtol=0, atol=1e-12) or not np.isfinite(iq).all():
        raise ValueError("Raw IQ and the published 61-point frequency window do not align.")
    return frequency, iq


def match_iq(frequency_ghz, observed):
    x = np.asarray(frequency_ghz, dtype=float) * 1e9
    y = np.asarray(observed, dtype=complex)
    if (x.shape != (61,) or y.shape != x.shape or not np.isfinite(x).all()
            or not np.isfinite(y).all() or not np.all(np.diff(x) > 0)):
        raise ValueError("Expected 61 finite complex quadratures with increasing frequencies.")
    holdout = np.arange(x.size) % 4 == 2
    plan = {"procedureId": "ro_s21"}
    # The authors define Q = Im(S21) and a pole with +i(f−f0); retain the recorded Q sign.
    fit = _spectral_fit(plan["procedureId"], x[~holdout], y[~holdout])
    if not fit:
        raise ValueError("The calibration subset does not support a complex cavity fit.")
    model = {key: fit[key] for key in ("resonanceHz", "linewidthHz")}
    model["calibrationFit"] = fit
    prediction = []
    for frequency_hz in x:
        point = predict_point(plan, model, float(frequency_hz))
        prediction.append(complex(point["responseI"], point["responseQ"]))
    prediction = np.asarray(prediction)
    residual = (prediction - y)[holdout]
    return {
        "fit": fit, "predicted": prediction, "holdout": holdout,
        "rmseI": float(np.sqrt(np.mean(residual.real**2))),
        "rmseQ": float(np.sqrt(np.mean(residual.imag**2))),
    }


def build_reference(archive):
    sources = json.loads(MANIFEST.read_text(encoding="utf-8"))["sources"]
    source = next(s for s in sources if s["id"] == SOURCE_ID)
    trace = next(t for t in source["curves"] if t["id"] == CURVE_ID)
    freq, measured = read_measurement(archive, trace)
    result = match_iq(freq, measured)
    fit, predicted, holdout = result["fit"], result["predicted"], result["holdout"]
    parameters = {
        "resonanceGHz": fit["resonanceHz"] / 1e9,
        "linewidthMHz": fit["linewidthHz"] / 1e6,
        "effectiveDelayNs": -fit["receiverPhaseSlopeRadPerHz"] * 1e9 / (2 * math.pi),
        "backgroundIQ": fit["offset"], "gainIQ": fit["gain"], "referenceHz": fit["referenceHz"],
    }
    series = []
    for label, values, model_values in [("I", measured.real, predicted.real), ("Q", measured.imag, predicted.imag)]:
        calibration_span = float(np.ptp(values[~holdout]))
        fractional_error = result["rmse" + label] / calibration_span
        series.append({
            "label": "接收端 " + label, "xLabel": "探测频率 (GHz)", "yLabel": label + "（接收相对单位）",
            "points": [
                {"x": float(x), "y": float(y), "predicted": float(p), "role": "holdout" if held else "calibration"}
                for x, y, p, held in zip(freq, values, model_values, holdout)
            ],
            "metrics": [
                {"label": f"{label} 留出 RMSE · 15 点", "value": f"{result['rmse' + label]:.4g} a.u."},
                {"label": "RMSE / 标定峰峰值", "value": f"{fractional_error:.2%}"},
                {"label": "拟合腔频", "value": f"{parameters['resonanceGHz']:.6f} GHz"},
                {"label": "加载线宽", "value": f"{parameters['linewidthMHz']:.4f} MHz"},
                {"label": "等效链路延迟", "value": f"{parameters['effectiveDelayNs']:.3f} ns"},
            ],
        })
    return {
        "title": "公开实测 · 裸腔复传输", "recordId": CURVE_ID,
        "device": "Sett 等 · 两端口微波腔", "source": "Figure 1 裸腔表征 · 源端 +10 dBm · 扫频切线 60",
        "model": f"QuTiP {qutip.__version__} 单线性腔稳态相干场。仓库 ro_s21 引擎由算符 ⟨a⟩ 求复响应，接收链包含复背景、复增益和随频率线性变化的相位。",
        "modelNote": "只用同一扫描的 46 个频点联合标定 I 和 Q；其余 15 个频点只用于计算误差。作者的腔频、线宽、增益、相位等拟合参数均未用于标定。",
        "provenance": [
            {"label": "实验与数据作者", "value": source["authors"]},
            {"label": "实验论文", "url": source["paper_url"]},
            {"label": "数据集", "url": source["data_url"]},
            {"label": "数据许可", "value": source["license"], "url": source["license_url"]},
            {"label": "原始文件", "value": MEMBER + " · 第 11 行 GHz，第 137/263 行 I/Q；各裁去首尾 20 个频点。"},
            {"label": "原始文件 SHA-256", "value": trace["raw_sha256"]},
        ],
        "notes": [
            "I/Q 取自作者公开的接收机数据，保留原始数值及 Q 符号。文件没有给出校准到芯片端电压的换算系数。",
            "作者 notebook 以 Q = Im(S₂₁)、复分母 +i(f−f₀) 描述复传输，与仓库相位约定相同；本重建保留原方向。",
            "I/Q 为每个频点的稳态接收读数。上方教学模型的时域脉冲属于另一套示例条件。",
            "这里核验同一扫描中的留出坐标；独立复测、跨天漂移与本地台站校准需另外的设备记录。",
        ],
        "parameters": parameters,
        "validation": {
            "method": "within-scan-frequency-holdout", "calibrationCount": int((~holdout).sum()),
            "holdoutCount": int(holdout.sum()), "rmseI": result["rmseI"], "rmseQ": result["rmseQ"],
            "unit": "receiver a.u.", "qutipVersion": qutip.__version__,
        },
        "series": series,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Sett et al. Figure1.zip from Zenodo 10518321")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(build_reference(args.archive), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    if args.output:
        args.output.write_text(result + "\n", encoding="utf-8")
    else:
        print(result)


if __name__ == "__main__":
    main()
