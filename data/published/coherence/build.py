"""Rebuild from four versioned Zenodo archives after unpacking into separate folders.

Requires Python, numpy and h5py offline. Usage:
  python build.py --kono <Zenodo.zip tree> --liu <All Device Data.zip tree> \
      --hassani <Source Data _ full_version.zip tree> --tuokkola <Zenodo_files.zip tree>
Pass the extraction roots, including the archive's top-level folder underneath.
Archive URLs, MD5 and per-trace transformations are recorded in the manifest.
"""
import argparse
import json
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote

import h5py
import numpy as np

LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"


def source(key, year, title, authors, doi, record, archive, md5, description):
    return dict(id=key, year=year, title=title, authors=authors, paper_url=f"https://doi.org/{doi}",
                data_url=f"https://zenodo.org/records/{record}", license="CC BY 4.0",
                license_url=LICENSE_URL, description=description, archive_md5=md5,
                raw_url=f"https://zenodo.org/records/{record}/files/{quote(archive)}", curves=[])


def series(id_, label, experiment, model, x, y, x_label, x_unit, y_label, y_unit, provenance):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if len(x) != len(y) or len(y) < 3 or not np.all(np.isfinite([x, y])) or np.any(np.diff(x) <= 0):
        raise ValueError(f"Invalid points for {id_}")
    # Nine significant digits preserve substantially more precision than the measurements.
    to_list = lambda axis: [float(format(value, ".9g")) for value in axis]
    entry = dict(id=id_, label=label, experiment=experiment, x=to_list(x), y=to_list(y),
                 x_label=x_label, x_unit=x_unit, y_label=y_label, y_unit=y_unit, provenance=provenance)
    if model:
        entry["model_kind"] = model
    return entry


def kono_condition(group):
    """Compare all recorded hardware settings, sequence steps and the sampled axis.

    Use structured field values, since bytes for variable-length HDF5 fields can
    contain process-local pointers. Acquisition timestamps are checked separately.
    """
    digest = sha256()

    def add(value):
        digest.update(repr(value).encode("utf8") + b"\0")

    def visit(name, obj):
        add(name)
        for key in sorted(obj.attrs):
            add(key)
            value = obj.attrs[key]
            add(value.tolist() if isinstance(value, np.ndarray) else value)
        if isinstance(obj, h5py.Dataset):
            add(obj[()].tolist())

    for name in ("Instrument config", "Step config", "Channels", "Step list", "Log list", "Data/Channel names"):
        obj = group[name]
        visit(name, obj)
        if isinstance(obj, h5py.Group):
            obj.visititems(visit)
    add(group["Data/Data"][:, 0, 0].tolist())
    return digest.digest()


def kono(root):
    s = source("kono2024-correlated", 2024, "Mechanically induced correlated errors on superconducting qubits with relaxation times exceeding 0.4 ms",
               "Shingo Kono, Jiahe Pan, Mahdi Chegnizadeh 等；数据存档 Shingo Kono", "10.1038/s41467-024-48230-3",
               11034817, "Zenodo.zip", "24f16c6f981e069d1b915ffb11342dbd",
               "图 1 的固定频率 transmon。保留各次重复采集的解调 I 分量，μs 和 mV 分别由秒和伏换算。档案设备名 qubit3 对应论文图 1 的 Q₀。")
    folder = root / "Zenodo/Fig1"
    experiments = {
        "00200_T1_qubit3.hdf5": ("T₁", "t1", "decay"),
        "00201_Ramsey_qubit3.hdf5": ("Ramsey", "ramsey", "damped_cosine"),
        "00202_Echo_qubit3.hdf5": ("Hahn Echo", "echo", "decay"),
        "00195_Rabi_amp_qubit3.hdf5": ("幅度 Rabi", "rabi_amplitude", None),
    }
    for name, (kind, experiment, model) in experiments.items():
        is_rabi = experiment == "rabi_amplitude"
        with h5py.File(folder / name) as h:
            logs = [""] + [k + "/" for k in sorted((k for k in h if k.startswith("Log_")), key=lambda k: int(k[4:]))]
            calibrations = {}
            last_time = float("-inf")
            for repeat, group in enumerate(logs, 1):
                dset = group + "Data/Data"
                data = h[dset][:, :, 0]
                x, y = data[:, 0], data[:, 1] * 1000
                if not is_rabi:
                    x = x * 1e6
                c = series(f"kono24-{experiment}-{repeat}", f"Q₀ · {kind} · 第 {repeat} 次", experiment, model,
                           x, y, "驱动幅度" if is_rabi else "延迟", "a.u." if is_rabi else "μs",
                           "解调 I", "mV", f"Zenodo/Fig1/{name} /{dset}[:,0:2,0]；原始实部，保留全部采样点。")
                if model:
                    log = h[group.rstrip("/")] if group else h
                    recorded = float(log.attrs["creation_time"])
                    assert recorded > last_time
                    last_time = recorded
                    key = kono_condition(log)
                    calibrator = calibrations.setdefault(key, c["id"])
                    c["condition_id"] = calibrator
                    if calibrator != c["id"]:
                        c["calibration_curve_id"] = calibrator
                s["curves"].append(c)
    return s


def liu(root):
    s = source("liu2026-gatemon", 2026, "Strongly anharmonic flux-tunable transmon based on InAs-Al 2D heterostructure",
               "Shukai Liu 等；数据存档 Shukai Liu", "10.1038/s41467-025-67420-1", 17654710, "All Device Data.zip",
               "5debf4d2bfceadeb9a3d2db9a20c6047",
               "InAs–Al 器件 I。按文件中的微波源功率逐列提取时间 Rabi，保留原始解调 I；功率指微波源设置。")
    name = "All Device Data/Device I/timeRabi_6.0GHz/0112_Rabi6.0GHz_B_9.17_PowerSwp.hdf5"
    with h5py.File(root / name) as h:
        data = h["Data/Data"][:]
        for col in range(data.shape[2]):
            power = data[0, 1, col]
            assert np.allclose(data[:, 1, col], power)
            s["curves"].append(series(f"liu26-rabi-{col+1}", f"器件 I · 时间 Rabi · {power:g} dBm", "rabi_time",
                                      "damped_cosine", data[:, 0, col] * 1e9, data[:, 2, col] * 1000,
                                      "脉冲平台时长", "ns", "解调 I", "mV", f"{name} /Data/Data[:,:,{col}]；plateau 秒 → ns，Alazar 实部 V → mV。"))
            s["curves"][-1].update(grid_id="liu26-rabi-power", grid_coordinate=float(power),
                                   grid_axis_label="驱动功率", grid_axis_unit="dBm")
    return s


def hassani(root):
    s = source("hassani2023-ist", 2023, "Inductively shunted transmons exhibit noise insensitive plasmon states and a fluxon decay exceeding 3 hours",
               "Farid Hassani, Matilda Peruzzo, Lucky Kapoor, Andrea Trioni, Martin Zemlicka, Johannes M. Fink",
               "10.1038/s41467-023-39656-2", 8004359, "Source Data _ full_version.zip",
               "ced1ed4af893ad064045900903e19a17",
               "图 6 中 A、B、C 三种电感分流器件的等离激元弛豫及 Ramsey 扫描。每个偏置文件展示一条曲线，按延迟对重复读出的 I 分量取均值。")
    folder = root / "Source Data _ full_version/Fig6"
    by_digest = {}
    for path in sorted(folder.glob("Device */T* Vs Flux/*.txt")):
        digest = sha256(path.read_bytes()).hexdigest()
        if digest in by_digest:
            by_digest[digest]["provenance"] += f" 同一原文件的另一存档名为 {path.name}。"
            continue
        device = path.parents[1].name[-1]
        sections = []
        for line in path.read_text().splitlines():
            if line.startswith("%"):
                sections.append([])
            elif line.strip():
                sections[-1].append(np.fromstring(line, sep=" "))
        delay = sections[1][0]
        assert [len(row) for row in sections[2]] == [len(row) for row in sections[3]]
        complete = [row for row in sections[2] if len(row) == len(delay)]
        quadrature = np.stack(complete)
        omitted = len(sections[2]) - len(complete)
        experiment, label, model = ("t1", "T₁", "decay") if path.name.startswith("T1") else ("ramsey", "Ramsey", "damped_cosine")
        qualifier = path.stem.split("_", 1)[1]
        s["curves"].append(series(f"hassani23-{device.lower()}-{path.stem.lower().replace('_','-')}", f"器件 {device} · {label} · {qualifier}",
                                  experiment, model, delay / 1000, quadrature.mean(axis=0),
                                  "延迟", "μs", "平均 I 分量", "a.u.",
                                  f"{path.relative_to(root).as_posix()}；第 2 段为 ns，第 3 段 {len(quadrature)} 次完整同相采集逐列平均，略去 {omitted} 次未完成重复。偏置沿用作者文件编号。"))
        by_digest[digest] = s["curves"][-1]
    return s


def tuokkola(root):
    s = source("tuokkola2025-millisecond", 2025, "Methods to achieve near-millisecond energy relaxation and dephasing times for a superconducting transmon qubit",
               "Mikko Tuokkola, Yoshiki Sunada, Heidi Kivijärvi, Jonatan Albanese, Leif Grönberg, Jukka-Pekka Kaikkonen, Visa Vesterinen, Joonas Govenius, Mikko Möttönen",
               "10.1038/s41467-025-61126-0", 14651787, "Zenodo_files.zip", "c04d9d064a9c2c10b0f3306448be4c6f",
               "两次冷却、四个 transmon；第二次冷却还区分 TWPA 接入状态。每条记录保留作者发布的 |S₁₂| 与对应延迟，含低信噪比或明显偏离单指数的序列。")
    data_folder = root / "Zenodo_files/data"
    for folder in sorted(data_folder.glob("Cooldown*/*_results*/*_results")):
        cooldown, device, kind = folder.relative_to(data_folder).parts
        experiment = "t1" if kind == "T1_results" else "echo"
        assert kind in {"T1_results", "T2echo_results"}
        qubit, _, twpa = device.partition("_results")
        cryo = cooldown[-1]
        key = device.replace("_results","").replace("_","-").lower()
        config = {"_without_TWPA": " · 无 TWPA", "_with_TWPA": " · 有 TWPA", "": ""}[twpa]
        exp = "T₁" if experiment == "t1" else "Hahn Echo"
        for path in sorted(folder.glob("iq_data_index_*_.txt"), key=lambda p: int(p.stem.split("_")[-2])):
            idx = int(path.stem.split("_")[-2])
            time_file = path.with_name(f"times_index_{idx}_.txt")
            x = np.loadtxt(time_file) * 1e6
            y = np.loadtxt(path)
            s["curves"].append(series(f"tuokkola25-c{cryo}-{key}-{experiment}-{idx}", f"{qubit} · 冷却 {cryo}{config} · {exp} · 记录 {idx}",
                                      experiment, "decay", x, y, "延迟", "μs", "|S₁₂|", "a.u.",
                                      f"{path.relative_to(root).as_posix()} 和同目录 {time_file.name}；存档 README 定义纵轴，秒换算为 μs，首尾点均保留。"))
    return s


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    builders = [kono, liu, hassani, tuokkola]
    for builder in builders:
        parser.add_argument("--" + builder.__name__, type=Path, required=True)
    args = parser.parse_args()
    sources = [builder(getattr(args, builder.__name__)) for builder in builders]
    for s in sources:
        print(s["id"], len(s["curves"]), sum(len(c["x"]) for c in s["curves"]))
        assert s["curves"], s["id"]
    sources.append({
        "id": "zhu2025-lifetime-statistics",
        "year": 2025,
        "title": "Disentangling the impact of quasiparticles and two-level systems on the statistics of superconducting-qubit lifetime",
        "authors": "Shaojiang Zhu, Xinyuan You, Ugur Alyanak 等；数据存档 Shaojiang Zhu",
        "paper_url": "https://doi.org/10.1103/x4ny-17lk",
        "data_url": "https://zenodo.org/records/16754512",
        "license": "CC BY 4.0",
        "license_url": LICENSE_URL,
        "description": "三个比特 B7Q1、B7Q5、B8Q5 各有 11 个温度条件（7–153 mK），共 33 个 MAT 文件，记录 T₁ 的时间涨落。尚待核验文件内时间轴与寿命单位。",
        "curves": [],
    })
    output = Path(__file__).with_name("manifest.json")
    output.write_text(json.dumps({"sources": sources}, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n", encoding="utf8")
    print("SHA-256", sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
