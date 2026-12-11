"""Recompute the readout comparison for the portable demo from its published data."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/published/gates/manifest.json"
SOURCE_ID = "sett-cavity-transmission"
CURVE_ID = "sett-s21-152-60"


def transmitted_power(offset_mhz, center_mhz, linewidth_mhz, peak):
    """Two-port resonator transmission power. The linewidth is the power FWHM."""
    return peak / (1.0 + (2.0 * (offset_mhz - center_mhz) / linewidth_mhz) ** 2)


def match_spectrum(frequency_ghz, observed):
    x = np.asarray(frequency_ghz, dtype=float)
    y = np.asarray(observed, dtype=float)
    if x.shape != (61,) or y.shape != x.shape or not np.all(np.diff(x) > 0):
        raise ValueError("The registered reference must have 61 increasing frequency coordinates.")
    if not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)) or np.any(y < 0):
        raise ValueError("Expected finite frequencies and nonnegative measured power.")

    # The publication workbench also reserves indices 2, 6, ... strictly inside the sweep.
    holdout = np.arange(len(x)) % 4 == 2
    reference_ghz = x[0]
    mhz = (x - reference_ghz) * 1000
    train_x, train_y = mhz[~holdout], y[~holdout]
    guess_center = train_x[np.argmax(train_y)]
    guess_width = (train_x[-1] - train_x[0]) / 8
    result = least_squares(
        lambda p: transmitted_power(train_x, *p) - train_y,
        x0=(guess_center, guess_width, max(train_y)),
        bounds=((train_x[0], 1e-9, 0.0), (train_x[-1], np.inf, np.inf)),
        xtol=1e-13, ftol=1e-13, gtol=1e-13,
    )
    if not result.success:
        raise RuntimeError(result.message)
    center, width, peak = result.x
    predicted = transmitted_power(mhz, *result.x)
    residual = predicted[holdout] - y[holdout]
    return {
        "parameters": {
            "resonanceGHz": float(reference_ghz + center / 1000),
            "linewidthMHz": float(width),
            "peakTransmissionPower": float(peak),
        },
        "validation": {
            "method": "within-scan-frequency-holdout",
            "calibrationCount": int((~holdout).sum()),
            "holdoutCount": int(holdout.sum()),
            "rmse": float(np.sqrt(np.mean(residual**2))),
            "mae": float(np.mean(np.abs(residual))),
            "unit": "a.u.",
        },
        "points": [
            {"x": float(xi), "y": float(yi), "predicted": float(pi),
             "role": "holdout" if held else "calibration"}
            for xi, yi, pi, held in zip(x, y, predicted, holdout)
        ],
    }


def build_reference(manifest=MANIFEST):
    sources = json.loads(manifest.read_text(encoding="utf-8"))["sources"]
    source = next(s for s in sources if s["id"] == SOURCE_ID)
    trace = next(c for c in source["curves"] if c["id"] == CURVE_ID)
    fit = match_spectrum(trace["x"], trace["y"])
    pars, score = fit["parameters"], fit["validation"]
    return {
        "title": "公开实验 · 裸腔传输谱",
        "device": "Sett 等 · 两端口微波腔",
        "recordId": CURVE_ID,
        "source": "公开设备实测 · " + str(source["year"]) + " · Figure 1",
        "model": "两端口稳态透射功率 P(f) = P₀ / [1 + (2(f − f₀)/B)²]，B 为功率半高全宽。",
        "modelNote": (
            "按频率序号每四点留出一点，46 个标定点确定 f₀、B 与峰值功率。"
            f"在同一扫描的 15 个留出频点计算误差。峰值拟合为 {pars['peakTransmissionPower']:.6f} a.u.。"
        ),
        "provenance": [
            {"label": "扫描设置", "value": f"{trace['x'][0]:.4f}–{trace['x'][-1]:.4f} GHz，61 个频点，源端设置 +10 dBm。"},
            {"label": "作者", "value": source["authors"]},
            {"label": "论文", "url": source["paper_url"]},
            {"label": "数据集", "url": source["data_url"]},
            {"label": "许可", "value": source["license"], "url": source["license_url"]},
            {"label": "原始数据", "value": trace["provenance"]},
            {"label": "原始文件 SHA-256", "value": trace["raw_sha256"]},
        ],
        "notes": [
            "标定和核验取自同一次功率扫描，共用作者给出的 A₀² 归一化。独立采集复测需要另一条设备记录。",
            "本记录提供频域透射功率。页面上方的入射波、出射波、相位与积分 I/Q 来自教学腔模型。",
        ],
        "parameters": pars,
        "validation": score,
        "series": [{
            "label": "归一化透射功率",
            "xLabel": "探测频率 (GHz)",
            "yLabel": "归一化透射功率 (a.u.)",
            "points": fit["points"],
            "metrics": [
                {"label": "拟合腔频", "value": f"{pars['resonanceGHz']:.6f} GHz"},
                {"label": "加载线宽", "value": f"{pars['linewidthMHz']:.3f} MHz"},
                {"label": "留出 RMSE · 15 点", "value": f"{score['rmse']:.6f} a.u."},
            ],
        }],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write JSON to this path (default: stdout)")
    args = parser.parse_args()
    payload = json.dumps(build_reference(), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)


if __name__ == "__main__":
    main()
