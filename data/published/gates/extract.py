"""Rebuild these published traces from the authors' archives, without running their notebooks."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from io import BytesIO
from pathlib import Path

import h5py
import numpy as np
from scipy.io import loadmat, netcdf_file


def digest(data):
    return hashlib.sha256(data).hexdigest()


def numbers(data):
    return [float(format(v, ".12g")) for v in data]


def source(key, title, authors, year, paper, data, note, curves):
    return {
        "id": key,
        "title": title,
        "authors": authors,
        "year": year,
        "paper_url": f"https://doi.org/{paper}",
        "data_url": f"https://doi.org/{data}",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "description": note,
        "curves": curves,
    }


def curve(
    key, label, experiment, x, y, x_label, x_unit, y_label, y_unit, origin, **kwargs
):
    if not len(x) == len(y) or not np.all(np.isfinite(y)) or not np.all(np.diff(x) > 0):
        raise ValueError(key)
    return dict(
        id=key,
        label=label,
        experiment=experiment,
        x_label=x_label,
        x_unit=x_unit,
        y_label=y_label,
        y_unit=y_unit,
        x=numbers(x),
        y=numbers(y),
        provenance=origin,
        **kwargs,
    )


def xiong_traces(folder):
    curves = []
    for path in sorted(folder.glob("RB2Q_*_processed.mat")):
        stamp = path.name.split("_")[1]
        data = loadmat(path, simplify_cells=True)
        for col in range(2):
            origin = (
                f"data.7z/data/{path.name} · x_data, y_data[:,{col}], y_err[:,{col}]"
            )
            curves.append(
                curve(
                    f"xiong-rb-{stamp}-{col}",
                    f"双比特 RB · {stamp} · 第 {col + 1} 列",
                    "rb",
                    data["x_data"],
                    data["y_data"][:, col],
                    "Clifford 序列长度",
                    "Clifford",
                    "存活概率",
                    "1",
                    origin,
                    model_kind="rb_decay",
                    y_error=numbers(data["y_err"][:, col]),
                    raw_sha256=digest(path.read_bytes()),
                )
            )
    path = folder / "bus_4peaks_measurement_241105025045_processed.mat"
    data = loadmat(path, simplify_cells=True)
    for row, signal in enumerate(data["rotated_y"]):
        curves.append(
            curve(
                f"xiong-bus-{row}",
                f"总线双音谱 · 制备序列 {row + 1}",
                "spectroscopy",
                data["x_data2"] / 1e9,
                signal,
                "探测频率",
                "GHz",
                "旋转读出信号",
                "a.u.",
                f"data.7z/data/{path.name} · x_data2 (Hz), rotated_y[{row},:]",
                raw_sha256=digest(path.read_bytes()),
            )
        )
    path = folder / "more_CZ_241126011319_processed.mat"
    data = loadmat(path, simplify_cells=True)
    curves.append(
        curve(
            "xiong-cz-repeat",
            "重复 CZ · 门误差",
            "cz",
            data["gate_num"],
            data["gate_error"],
            "插入 CZ 次数",
            "次",
            "门误差率",
            "1",
            f"data.7z/data/{path.name} · gate_num, gate_error, error_err",
            y_error=numbers(data["error_err"]),
            raw_sha256=digest(path.read_bytes()),
        )
    )
    return source(
        "xiong-nonlocal-coupler",
        "Scalable low-overhead superconducting nonlocal coupler for circuit connectivity enhancement",
        "Haonan Xiong et al.",
        2026,
        "10.1103/kfy3-bwgr",
        "10.5281/zenodo.15661454",
        "两只 fluxonium 的门基准及总线双音谱。保留两次 RB 的作者列序，未给裸列补写参考组或交错组标签。",
        curves,
    )


def sett_traces(path):
    # Published Fig. 1: selected power row, frequency trim, author notebook cell index.
    panels = {
        200: (15, 0, 3),
        163: (-1, 30, 4),
        162: (-1, 30, 5),
        152: (-1, 20, 6),
        159: (-1, 20, 7),
        161: (-1, 35, 8),
    }
    curves = []
    with zipfile.ZipFile(path) as z:
        notes = json.loads(z.read("Figure1/PBB_paper_figures_Figure1.ipynb"))
        for member in sorted(n for n in z.namelist() if n.endswith(".txt")):
            raw = z.read(member)
            run = int(re.search(r"_(\d+)_data_", member)[1])
            row, trim, cell = panels[run]
            lines = raw.decode().splitlines()

            pwr, freq = (np.fromstring(lines[i], sep="\t") for i in (4, 10))
            script = "".join(notes["cells"][cell]["source"])
            params = {
                k: float(v)
                for k, v in re.findall(
                    r"^(f0|ke1|ke2|ki|A0)_\d+\s*=\s*([.\d]+)", script, re.MULTILINE
                )
            }
            k1, k2 = params["ke1"], params["ke2"]
            linewidth = k1 + k2 + params["ki"]
            model = k1 * k2 / ((linewidth / 2) ** 2 + (freq - params["f0"]) ** 2)
            row = row % len(pwr)
            reported_kappa = re.search(r"# kappa = ([.\d]+) MHz", script)[1]
            for i, power in enumerate(pwr):
                ia, qa = 16 + 2 * i, 20 + len(pwr) * 2 + 2 * i
                measured = (
                    np.fromstring(lines[ia], sep="\t") ** 2
                    + np.fromstring(lines[qa], sep="\t") ** 2
                )
                if len(measured) != len(freq):
                    raise ValueError(member)
                select = slice(trim, -trim) if trim and i == row else slice(None)
                obs = "相对传输功率"
                extras = {}
                if i == row:
                    obs = "归一化传输功率"
                    measured = measured / params["A0"] ** 2
                    extras["author_simulation"] = {
                        "x": numbers(freq[select]),
                        "y": numbers(model[select]),
                        "model": "作者同批拟合 · 腔输入输出模型",
                        "provenance": f"Figure1/PBB_paper_figures_Figure1.ipynb · 单元 {cell} 的 Mathematica 拟合参数与单元 9 选行；纵轴除以 A₀²",
                    }
                item = curve(
                    f"sett-s21-{run}-{i:02d}",
                    f"κ≈{reported_kappa} MHz · {power:g} dBm",
                    "spectroscopy",
                    freq[select],
                    measured[select],
                    "探测频率",
                    "GHz",
                    obs,
                    "a.u.",
                    f"Figure1.zip/{member} · R_power_source[{i}]；I/Q 行 {ia + 1}/{qa + 1}；I²+Q²"
                    + (f"；作者图窗两端各裁 {trim} 点，除以 A₀²" if i == row else ""),
                    raw_sha256=digest(raw),
                    **extras,
                )
                curves.append(item)
    curves.sort(key=lambda c: ("author_simulation" not in c, c["id"]))
    return source(
        "sett-cavity-transmission",
        "Emergent Macroscopic Bistability Induced by a Single Superconducting Qubit",
        "Riya Sett, Farshid Hassani, Duc Phan, Shabir Barzanjeh, András Vukics and Johannes M. Fink",
        2024,
        "10.1103/PRXQuantum.5.010327",
        "10.5281/zenodo.10518321",
        "图 1 裸腔表征。六组腔线宽均保留源端功率切线。论文选用的六条按作者参数复现输入输出拟合与归一化，其他切线保留原始线性相对功率。",
        curves,
    )


def singh_members(archive):
    if archive.is_dir():
        for path in sorted(archive.glob("*.h5")):
            yield (
                f"Data from CD 3 for paper/20240921/{path.stem}/dataset.hdf5",
                path.read_bytes(),
            )
    else:
        with zipfile.ZipFile(archive) as z:
            for entry in sorted(z.infolist(), key=lambda it: it.filename):
                if (
                    entry.filename.endswith("/dataset.hdf5")
                    and 5000 < entry.file_size < 70000
                ):
                    yield entry.filename, z.read(entry)


def singh_traces(archive):
    curves = []
    mapping = {
        "Rabi oscillation TMON6": ("幅度 Rabi", "rabi_amplitude", "damped_cosine"),
        "T1 experiment": ("能量弛豫", "t1", "decay"),
        "Ramsey oscillation": ("Ramsey", "ramsey", "damped_cosine"),
        "Echo experiment": ("回波", "echo", "decay"),
        "Conditional oscillation": ("条件振荡", "conditional_phase", None),
        "Pulsed spectroscopy": ("脉冲谱", "spectroscopy", None),
        "AllXY": ("AllXY", "allxy", None),
    }
    for name, raw in singh_members(archive):
        with h5py.File(BytesIO(raw)) as h:
            if "y0" not in h or "x0" not in h:
                continue
            title = str(h.attrs["name"])
            kind = next(
                (
                    value
                    for prefix, value in mapping.items()
                    if title.startswith(prefix)
                ),
                None,
            )
            if not kind:
                continue
            display, experiment, model_kind = kind
            conditional = experiment == "conditional_phase"
            axis = "x1" if conditional else "x0"
            x = h[axis][:]
            unit = str(h[axis].attrs["units"])
            x_label = {
                "tau": "延迟",
                "spec_freq": "探测频率",
                "mw_G_amp": "脉冲幅度",
                "phase": "分析相位",
                "index": "序列编号",
            }[str(h[axis].attrs["name"])]
            if unit == "s":
                x, unit = x * 1e6, "µs"
            if unit == "Hz":
                x, unit = x / 1e9, "GHz"
            tuid = str(h.attrs["tuid"])
            if conditional:
                if h["x0"].attrs["name"] != "spectator_rotation":
                    raise ValueError(name)
                cuts = [
                    (f" · 旁观比特旋转 {value:g}°", h["x0"][:] == value, f"-p{value:g}")
                    for value in np.unique(h["x0"][:])
                ]
            else:
                cuts = [("", np.ones(len(x), dtype=bool), "")]
            for detail, indices, suffix in cuts:
                for key in sorted(n for n in h if n.startswith("y")):
                    channel = h[key]
                    y = channel[:]
                    # Use a single physical phase turn. Subsequent programmer
                    # coordinates can carry readout calibration preparations.
                    physical = indices & (x <= 360) if conditional else indices
                    good = physical & np.isfinite(x) & np.isfinite(y)
                    # Only complete native sweeps; omit aborted/empty runs.
                    if (
                        good.sum() < 5
                        or not np.array_equal(good, physical)
                        or not np.all(np.diff(x[good]) > 0)
                    ):
                        continue
                    y_label = str(channel.attrs["long_name"])
                    kwargs = {"model_kind": model_kind} if model_kind else {}
                    target = (
                        title.split(" ", 2)[-1]
                        if conditional
                        else "TMON6"
                        if "TMON6" in title
                        else "FX4/FX5"
                    )
                    stamp = tuid.split("-")[1]
                    curves.append(
                        curve(
                            f"singh-{tuid.lower()}-{key}{suffix}",
                            f"{display} · {target} · {stamp} · {y_label}{detail}",
                            experiment,
                            x[good],
                            y[good],
                            x_label,
                            unit,
                            y_label,
                            str(channel.attrs["units"]),
                            f"CD3.zip/{name} · {axis}, {key}{detail}"
                            + ("；限一个相位周期（0–360°）" if conditional else ""),
                            raw_sha256=digest(raw),
                            **kwargs,
                        )
                    )
    return source(
        "singh-fluxonium-coupler",
        "Fast microwave-driven two-qubit gates between fluxonium qubits with a transmon coupler",
        "Siddharth Singh et al.",
        2026,
        "10.1103/yxf3-jtx5",
        "10.4121/cec2d36b-c31b-4c70-a66f-65d3ef7bd514.v1",
        "第三次降温，Quantify 原始 HDF5。I、Q、幅度和相位按各测量通道的原始单位显示。条件振荡按旁观比特的旋转角切片。",
        curves,
    )


def gunyho_traces(folder):
    curves = []
    planes = [
        (
            "qubit-bolometer-readout-MC6-I06-176.nc",
            "时间 Rabi",
            "rabi_time",
            "qubit_pulse_description_length",
            "脉宽",
            "µs",
            1e6,
            "qubit_probe_frequency",
            "驱动",
            "GHz",
            1e-9,
            0,
            "damped_cosine",
        ),
        (
            "bolometer-characterization-timetrace-74.nc",
            "Ramsey",
            "ramsey",
            "ramsey_idle_pulse_length",
            "自由演化时间",
            "µs",
            1e6,
            "qubit_drive_frequency",
            "驱动",
            "GHz",
            1e-9,
            1,
            "damped_cosine",
        ),
        (
            "qubit-bolometer-initial-experiments-77.nc",
            "读出谐振谱",
            "spectroscopy",
            "mw_source_heater_frequency",
            "探测频率",
            "GHz",
            1e-9,
            "flux_bias_smu_ch0_voltage",
            "偏置",
            "V",
            1,
            0,
            None,
        ),
        (
            "qubit-bolometer-initial-experiments-79.nc",
            "比特谱",
            "spectroscopy",
            "mw_source_qubit_frequency",
            "驱动频率",
            "GHz",
            1e-9,
            "flux_bias_smu_ch0_voltage",
            "偏置",
            "V",
            1,
            0,
            None,
        ),
    ]
    for (
        file,
        tag,
        exp,
        axis,
        xlabel,
        unit,
        factor,
        fixed,
        flabel,
        funit,
        scale,
        dim,
        model,
    ) in planes:
        path = folder / file
        with h5py.File(path) as h:
            signals = np.moveaxis(h["response_amplitude"][:], dim, 0)
            errors = np.moveaxis(h["response_error"][:], dim, 0)
            x = h[axis][:] * factor
            assert signals.shape == (len(h[fixed]), len(x))
            for i, value in enumerate(h[fixed][:]):
                opts = {"model_kind": model} if model else {}
                curves.append(
                    curve(
                        f"gunyho-{path.stem}-{i}",
                        f"{tag} · {flabel} {value * scale:g} {funit}",
                        exp,
                        x,
                        signals[i],
                        xlabel,
                        unit,
                        "热探测器响应",
                        "V",
                        f"data/{file} · {axis}, response_amplitude；{fixed}[{i}]={value:g}；response_error 原值",
                        raw_sha256=digest(path.read_bytes()),
                        y_error=numbers(errors[i]),
                        **opts,
                    )
                )
    path = folder / "bolometer-characterization-timetrace-5.nc"
    with h5py.File(path) as h:
        curves.append(
            curve(
                "gunyho-thermal-t1",
                "能量弛豫 · 1 V 制备脉冲",
                "t1",
                h["heater_idle_time"][1:] * 1e6,
                h["response_amplitude"][1:, 0],
                "延迟",
                "µs",
                "热探测器响应",
                "V",
                f"data/{path.name} · heater_idle_time[1:], response_amplitude[1:,0]；按作者脚本去除零点",
                model_kind="decay",
                raw_sha256=digest(path.read_bytes()),
                y_error=numbers(h["response_error"][1:, 0]),
            )
        )
    path = folder / "bolometer-characterization-timetrace-77.nc"
    with h5py.File(path) as h:
        for field, label in [
            ("response_amplitude_re", "I"),
            ("response_amplitude_im", "Q"),
        ]:
            samples = h[field][:]
            assert samples.shape == (2, 10000) and np.isfinite(samples).all()
            edges = np.linspace(samples.min(), samples.max(), 81)
            for i, amp in enumerate(h["qubit_pi_pulse_amplitude"][:]):
                counts = np.histogram(samples[i], bins=edges)[0]
                assert counts.sum() == 10000
                curves.append(
                    curve(
                        f"gunyho-shots-{label.lower()}-{i}",
                        f"单次读出 {label} 分布 · 制备脉冲 {amp:g} V",
                        "readout",
                        (edges[:-1] + edges[1:]) / 2,
                        counts,
                        f"{label} 分量分箱中心",
                        "V",
                        "采样次数",
                        "次",
                        f"data/{path.name} · {field}[{i},:]；该分量两组共用 80 个等宽分箱；每组 10000 次",
                        chart_kind="histogram",
                        bin_edges=numbers(edges),
                        raw_sha256=digest(path.read_bytes()),
                    )
                )
    path = folder / "qubit-bolometer-readout-MC6-I06-95.nc"
    with netcdf_file(path, mmap=False) as h:
        var = h.variables
        signal = var["response_amplitude"]
        for t, width in enumerate(var["readout_meta_heat_pulse_duration"][:]):
            for p, power in enumerate(var["mw_source_heater_power_level"][:]):
                for a, amp in enumerate(var["qubit_pulse_description_amplitude"][:]):
                    suffix = f"[0,{t},{p},0,:,{a}]"
                    curves.append(
                        curve(
                            f"gunyho-state-spectrum-{t}-{p}-{a}",
                            f"态相关读出谱 · {width * 1e6:g} µs · {power:g} dBm · 制备 {amp:g} V",
                            "spectroscopy",
                            var["mw_source_heater_frequency"][:] / 1e9,
                            signal[0, t, p, 0, :, a],
                            "读出驱动频率",
                            "GHz",
                            "热探测器响应",
                            "V",
                            f"data/{path.name} · mw_source_heater_frequency, response_amplitude{suffix}；功率为源端设定",
                            raw_sha256=digest(path.read_bytes()),
                            y_error=numbers(var["response_error"][0, t, p, 0, :, a]),
                        )
                    )
    return source(
        "gunyho-thermal-readout",
        "Single-shot readout of a superconducting qubit using a thermal detector",
        "András M. Gunyhó et al.",
        2024,
        "10.1038/s41928-024-01147-7",
        "10.5281/zenodo.10000511",
        "连续 Rabi、Ramsey 频率切线与 T₁、比特谱和读出谱。两组单次读出均保留全部 10000 次采样的 I、Q 边际分布。",
        curves,
    )


def rudinger_traces(path):
    member = "2103.03008/data/PD192v1_QILGST_Q3_ZeroDrive_200515-final.txt"
    with zipfile.ZipFile(path) as z:
        raw = z.read(member)
    lines = raw.decode().splitlines()
    header = lines[0].removeprefix("## Columns = ").split(", ")
    columns = [re.fullmatch(r"delay_(\d+) (\S+) count", h).groups() for h in header]
    delays = sorted({int(d) for d, _ in columns})
    outcomes = ["0", "1", "p0:0", "p0:1", "p1:0", "p1:1"]
    if columns != [(f"{d:04d}", outcome) for d in delays for outcome in outcomes]:
        raise ValueError("Unexpected GST column order")
    curves = []
    for row, line in enumerate(lines[1:], start=2):
        circuit, *counts = line.split()
        table = np.array([float(x) if x != "--" else np.nan for x in counts]).reshape(
            len(delays), len(outcomes)
        )
        measured = np.isfinite(table).all(axis=0)
        if np.any(np.isfinite(table) != measured) or not (
            measured.tolist() == [True, True, False, False, False, False]
            or measured.tolist() == [False, False, True, True, True, True]
        ):
            raise ValueError(circuit)
        shots = table[:, measured].sum(axis=1)
        if not np.all(shots == 1024):
            raise ValueError(circuit)
        # Binary control circuits need only P(1). Keep all four distinguishable
        # joint outcomes for circuits containing the physical instrument Iz.
        choices = [1] if measured[1] else list(range(2, 6))
        for k in choices:
            obs = (
                "P(末次=1)"
                if k == 1
                else f"P(中途={outcomes[k][1]}, 末次={outcomes[k][-1]})"
            )
            curves.append(
                curve(
                    f"rudinger-c{row - 1:03}-{k}",
                    f"{circuit} · {obs}",
                    "readout",
                    delays,
                    table[:, k] / shots,
                    "数据集延迟设定",
                    "ns",
                    obs,
                    "1",
                    f"{member} · 第 {row} 行 · {circuit} · {outcomes[k]} count / 1024",
                    raw_sha256=digest(raw),
                )
            )
    return source(
        "rudinger-midcircuit-gst",
        "Characterizing Midcircuit Measurements on a Superconducting Qubit Using Gate Set Tomography",
        "Kenneth Rudinger et al.",
        2022,
        "10.1103/PhysRevApplied.17.014014",
        "10.5281/zenodo.5146074",
        "Q3 的 39 档延迟，每电路每档 1024 次。含 Iz 的电路显示中途与末次读出的联合频率；对照电路显示末次读到 1 的频率。",
        curves,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument(
        "--xiong", required=True, type=Path, help="Folder data/ extracted from data.7z"
    )
    parser.add_argument(
        "--singh",
        required=True,
        type=Path,
        help="Data from CD 3 for paper.zip; or an equivalent directory of TUID-named .h5 files",
    )
    parser.add_argument("--sett", required=True, type=Path, help="Figure1.zip")
    parser.add_argument("--rudinger", required=True, type=Path, help="2103.03008.zip")
    parser.add_argument(
        "--gunyho",
        required=True,
        type=Path,
        help="Extracted data/ folder from Zenodo 10000511",
    )
    parser.add_argument(
        "--out", type=Path, default=Path(__file__).with_name("manifest.json")
    )
    args = parser.parse_args()
    sources = [
        xiong_traces(args.xiong),
        sett_traces(args.sett),
        singh_traces(args.singh),
        rudinger_traces(args.rudinger),
        gunyho_traces(args.gunyho),
    ]
    references = Path(__file__).with_name("references.json")
    sources.extend(json.loads(references.read_text(encoding="utf-8")))
    args.out.write_text(
        json.dumps(
            {"sources": sources},
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n",
        encoding="utf-8",
    )
    for src in sources:
        print(src["id"], len(src["curves"]), sum(len(c["x"]) for c in src["curves"]))
