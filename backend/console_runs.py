"""Persistent virtual acquisitions for the experiment console. Reads never run a solver."""

import cmath
import json
import math
import re
import sqlite3
import time
import zlib
from contextlib import closing

from . import console_blueprint as blueprint, leeq_station as station
from .common import APIError, digest, dumps, ident, now, number

METHODS = {"vna": "网分传输谱", "resonator": "脉冲腔谱", "rabi": "幅度 Rabi"}
VNA_DEFAULTS = {"spanMHz": 40, "offsetMHz": 0, "points": 101, "probeAmp": 1, "phaseDeg": 0}
VNA_LIMITS = {"spanMHz": (1, 120), "offsetMHz": (-60, 60), "points": (9, 401),
              "probeAmp": (0.01, 1.5), "phaseDeg": (-360, 360)}


def catalog():
    result = station.catalog()
    return {**result, "experiments": {**METHODS, **blueprint.methods()}, "blueprint": blueprint.groups(),
            "defaults": {**result["defaults"], "vna": VNA_DEFAULTS, **{m:blueprint.defaults(m) for m in blueprint.methods()}},
            "limits": {**result["limits"], **VNA_LIMITS, **blueprint.EXTRA_LIMITS}}


def recipe_for(body):
    method = body.get("experiment")
    if isinstance(method,str) and method in blueprint.MODELS:
        return blueprint.validate(body)
    if method != "vna":
        recipe = station.validate(body)
        if "scan" not in body:
            return recipe
        scan = body["scan"]
        if not isinstance(scan, dict) or set(scan) != {"start", "stop", "points"}:
            raise APIError("CONSOLE_SCAN", "自定义扫描需要起点、终点与点数。")
        low, high = (-60, 60) if recipe["experiment"] == "resonator" else (0, 1.5)
        a, b, n = scan["start"], scan["stop"], scan["points"]
        if not (number(a) and number(b) and low <= a < b <= high and type(n) is int and 9 <= n <= 401):
            raise APIError("CONSOLE_SCAN", f"扫描须在 {low} 至 {high} 内递增，点数须为 9 至 401 的整数。")
        return {**recipe, "scan": {"start": float(a), "stop": float(b), "points": n}}
    if "scan" in body:
        raise APIError("CONSOLE_SCAN", "网分频率轴由扫频带宽和中心频偏确定。")
    target = station.validate({**body, "experiment": "resonator", "controls": {}})
    changes = body.get("controls", {})
    if not isinstance(changes, dict) or set(changes) - VNA_DEFAULTS.keys():
        raise APIError("CONSOLE_VNA_CONTROL", "网分参数无效。")
    controls = {**VNA_DEFAULTS, **changes}
    for key, (low, high) in VNA_LIMITS.items():
        value = controls[key]
        if not number(value) or not low <= value <= high or (key == "points" and type(value) is not int):
            raise APIError("CONSOLE_VNA_RANGE", f"{key} 须在 {low} 到 {high} 之间，扫描点数须为整数。")
        controls[key] = value if key == "points" else float(value)
    return {**target, "experiment": "vna", "controls": controls}


def phasor(z):
    return {"i": float(z.real), "q": float(z.imag)}


def vna_sweep(recipe, capture):
    import numpy as np

    device, _, _, _ = station.qubit_model(recipe)
    c = recipe["controls"]
    center = device.readout_frequency + c["offsetMHz"]
    frequencies = np.linspace(center - c["spanMHz"] / 2, center + c["spanMHz"] / 2, c["points"])
    a1 = cmath.rect(c["probeAmp"], math.radians(c["phaseDeg"]))
    points = []
    # The ideal two-port reference planes share a unit through path. The chip is in |0>.
    for freq in frequencies:
        ground_pole = device.get_resonator_response(float(freq))[0]
        b2 = a1 * (1 - station.NOTCH_DEPTH * ground_pole)
        s21 = b2 / a1
        sample = {"x": float(freq), **phasor(s21), "magnitudeDb": 20 * math.log10(abs(s21)),
                  "phaseDeg": math.degrees(cmath.phase(s21))}
        points.append(sample)
        capture({**sample, "incident": phasor(a1), "returned": phasor(b2)})
    engine = station.runtime()[2]
    cavity = {"groundMHz": device.readout_frequency, "linewidthMHz": device.readout_linewidth,
              "notchDepth": station.NOTCH_DEPTH}
    return {"recipe": recipe, "station": station.STATION, "engine": engine, "unit": "1",
            "axis": "探测频率 (MHz)", "cavity": cavity, "points": points,
            "index": min(range(len(points)), key=lambda i: points[i]["magnitudeDb"]),
            "runId": digest(["vna-cw/1", engine, recipe, cavity]),
            "record": None, "score": None}


class ConsoleRuns:
    def __init__(self, root):
        self.path = root / "data" / "experiment-console.sqlite"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS console_run (
                    id TEXT PRIMARY KEY, operation TEXT NOT NULL UNIQUE, recipe TEXT NOT NULL,
                    header TEXT NOT NULL, document TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS console_point (
                    run TEXT NOT NULL REFERENCES console_run(id), idx INTEGER NOT NULL,
                    trace BLOB NOT NULL, PRIMARY KEY (run, idx));
            """)

    def connect(self):
        return sqlite3.connect(self.path, timeout=15)

    def list(self):
        with closing(self.connect()) as db:
            return [json.loads(row[0]) for row in db.execute("SELECT header FROM console_run ORDER BY rowid DESC")]

    def get(self, run_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT document FROM console_run WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise APIError("CONSOLE_RUN_UNKNOWN", "找不到该实验记录。", 404)
        return json.loads(row[0])

    def point(self, run_id, index):
        with closing(self.connect()) as db:
            row = db.execute("SELECT trace FROM console_point WHERE run=? AND idx=?", (run_id, index)).fetchone()
        if row is None:
            raise APIError("CONSOLE_POINT_UNKNOWN", "找不到该实验的采样点。", 404)
        return {"id": run_id, "index": index, "point": json.loads(zlib.decompress(row[0]))}

    @staticmethod
    def existing(db, operation, recipe_key):
        row = db.execute("SELECT recipe, document FROM console_run WHERE operation=?", (operation,)).fetchone()
        if row is None:
            return None
        if row[0] != recipe_key:
            raise APIError("CONSOLE_OPERATION_CONFLICT", "同一操作编号已用于其他参数。", 409)
        return json.loads(row[1])

    def create(self, body):
        operation = body.get("operationId")
        if not isinstance(operation, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", operation):
            raise APIError("CONSOLE_OPERATION", "需要有效的实验操作编号。")
        recipe = recipe_for(body)
        recipe_key = dumps(recipe)
        with closing(self.connect()) as db:
            prior = self.existing(db, operation, recipe_key)
            if prior is not None:
                return prior

        started_at, timer = now(), time.monotonic()
        traces = []

        def capture(point):
            traces.append(zlib.compress(dumps(point).encode(), level=3))

        experiment = recipe["experiment"]
        if experiment == "vna":
            result = vna_sweep(recipe, capture)
        elif experiment in blueprint.MODELS:
            from .console_acquisition import acquire
            result = acquire(recipe,capture)
        else:
            result = station.calculate(recipe, capture=capture, scan=recipe.get("scan"))
            del result["point"]  # detailed traces are stored separately, including this point
        header = {"id": ident("lab"), "experiment": experiment, "chip": recipe["chip"], "qubit": recipe["qubit"],
                  "createdAt": started_at, "completedAt": now(), "count": len(traces)}
        if "partner" in recipe: header["partner"] = recipe["partner"]
        model_id = result.pop("runId")
        document = {**result, **header, "schema": 1, "modelId": model_id,
                    "durationMs": round((time.monotonic() - timer) * 1000)}
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            # A concurrent retry may have completed while we were computing.
            prior = self.existing(db, operation, recipe_key)
            if prior is not None:
                return prior
            db.execute("INSERT INTO console_run VALUES (?,?,?,?,?)",
                       (header["id"], operation, recipe_key, dumps(header), dumps(document)))
            db.executemany("INSERT INTO console_point VALUES (?,?,?)",
                           ((header["id"], i, trace) for i, trace in enumerate(traces)))
        return document
