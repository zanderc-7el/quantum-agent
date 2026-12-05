"""A single-qubit calibration replay. Each handoff is reduced from a saved acquisition."""

import json
import math
import re
from contextlib import closing

from . import console_blueprint as blueprint
from .common import APIError, dumps, ident, now

# The canonical first owner accepts VNA S21 as its survey observable.
METHODS = (
    "vna",
    "sq_spectroscopy",
    "rabi",
    "ro_iq01",
    "ro_optimize",
    "sq_t1",
    "sq_cpmg",
    "sq_rb",
)


def plan():
    owners = [g for g in blueprint.groups() if g["id"].startswith("s")]
    return [
        {
            "owner": g["id"],
            "label": g["label"],
            "procedure": next(m["id"] for m in g["methods"] if m["primary"]),
            "method": m,
        }
        for g, m in zip(owners, METHODS, strict=True)
    ]


def link(step, label, value, unit, setting):
    return dict(fromStep=step, label=label, value=value, unit=unit, setting=setting)


def recipe_for_step(doc, n):
    cfg = doc["calibration"]
    recipe = dict(
        chip=doc["chip"], qubit=doc["qubit"], experiment=METHODS[n], controls={}
    )
    c = recipe["controls"]
    sources = []
    if n == 0:
        return recipe, sources
    c.update(
        readDetuningMHz=cfg["readOffset"],
        readAmp=cfg["readAmp"],
        readWidthNs=320,
        gateStartNs=112,
        gateWidthNs=160,
    )
    sources.append(
        link(cfg["readSource"], "读出载频", cfg["readMHz"], "MHz", "Read in 载频")
    )
    if n >= 5:
        sources.append(
            link(cfg["readSource"], "读出幅度", cfg["readAmp"], "a.u.", "Read in 幅度")
        )
    if n != 2:
        c.update(shots=1024, seed=doc["seed"] + n)
    if n >= 2:
        c.update(driveDetuningMHz=cfg["driveOffset"])
        sources.append(link(1, "比特频率", cfg["driveMHz"], "MHz", "XY 载频"))
    if n == 2:
        recipe["scan"] = {"start": 0, "stop": 1.5, "points": 61}
    if n >= 3:
        c.update(piAmplitude=cfg["piAmp"])
        sources.append(link(2, "π 脉冲幅度", cfg["piAmp"], "a.u.", "XY 制备 / 旋转门"))
    if n == 4:
        sources.append(
            link(3, "原工作点留出保真度", cfg["assignment"], "1", "候选点替换门槛")
        )
    if n >= 5:
        recipe["classifier"] = {
            "centers": cfg["centers"],
            "sourceRun": cfg["classifierRun"],
        }
        sources.append(
            link(
                cfg["classifierStep"],
                "二态 IQ 中心",
                cfg["centers"],
                cfg["unit"],
                "每个 shot 最近中心判读",
            )
        )
    if n == 6:
        stop = min(500000, max(32, round(2 * cfg["t1Us"] * 1000)))
        recipe["scan"] = {"start": 0, "stop": stop, "points": 33}
        sources.append(
            link(
                5,
                "T₁",
                cfg["t1Us"],
                "μs",
                f"CPMG 总等待扫描至 {stop} ns（2T₁，上限 500 μs）",
            )
        )
    if n == 7:
        from .console_dynamics import cliffords

        # A declared planning budget, not a device constant or a change to its coherence.
        mean_gates = sum(len(word) for _, word in cliffords()) / len(cliffords())
        depth = min(
            32, max(4, math.floor(0.10 * cfg["t2Us"] * 1000 / (40 * mean_gates)))
        )
        recipe["scan"] = {"start": 1, "stop": depth, "points": depth}
        sources.append(
            link(
                6,
                "CPMG T₂",
                cfg["t2Us"],
                "μs",
                f"以 0.1T₂ 和每 Clifford 平均 {mean_gates:.2f} 个 40 ns 脉冲选扫描上限 {depth} 层（限 4–32）",
            )
        )
    return recipe, sources


def scalar(label, value, unit):
    return {"label": label, "value": value, "unit": unit}


def reduce_run(runs, doc, n, run):
    cfg = {**doc["calibration"]}
    pts = run["points"]
    point = run["index"]

    def detail(i):
        return runs.point(run["id"], i)["point"]

    def z(p):
        return complex(p["i"], p["q"])

    def interior(i, length, quantity):
        if i in (0, length - 1):
            raise APIError(
                "CONSOLE_SWEEP_EDGE",
                quantity
                + "的极值在扫描边界，无法定标。请用覆盖共振的网分扫描重新开始。"
                if n == 0
                else quantity + "的极值在扫描边界，本次无法定标。",
                422,
            )

    def fit(key):
        fits = run["analysis"].get("decays", [])
        value = fits[0].get(key) if fits else None
        if value is None or not math.isfinite(value) or value <= 0:
            raise APIError("CONSOLE_DECAY", "归档计数未给出可用的衰减拟合。", 422)
        return value

    if n == 0:
        point = min(range(len(pts)), key=lambda i: abs(z(pts[i])))
        interior(point, len(pts), "腔频")
        f = pts[point]["x"]
        cfg.update(
            readMHz=f,
            readOffset=f - run["cavity"]["groundMHz"],
            readSource=0,
            readAmp=1.0,
        )
        readings = [
            scalar("腔频", f, "MHz"),
            scalar("谷底 S₂₁", pts[point]["magnitudeDb"], "dB"),
        ]
        rule = "逐频点计算 b₂/a₁，在本次扫频范围取 |S₂₁| 的最小值。"
        handoff = f"把 {f:g} MHz 写入第二步的读出源；XY 源独立扫比特频率。"
    elif n == 1:
        on, off = (
            next(s for s in run["slices"] if s["parameters"]["enabled"] == v)
            for v in (1, 0)
        )
        delta = [
            abs(z(pts[on["start"] + i]) - z(pts[off["start"] + i]))
            for i in range(on["count"])
        ]
        pos = max(range(len(delta)), key=delta.__getitem__)
        interior(pos, len(delta), "比特频率")
        point = on["start"] + pos
        f = detail(point)["driveMHz"]
        cfg.update(
            driveMHz=f,
            driveOffset=pts[point]["x"] + run["recipe"]["controls"]["driveDetuningMHz"],
        )
        readings = [
            scalar("比特频率 f₀₁", f, "MHz"),
            scalar("驱动开关的最大复读数差", delta[pos], run["unit"]),
        ]
        rule = "同一频率分别测量有、无 XY 驱动时的积分 I/Q，取复数差的模最大处。"
        handoff = f"第三步将 XY 载频固定在 {f:g} MHz，仅扫描驱动幅度。"
    elif n == 2:
        contrast = [abs(z(p) - z(pts[0])) for p in pts]
        point = next(
            (
                i
                for i in range(1, len(pts) - 1)
                if contrast[i] > contrast[i - 1] and contrast[i] >= contrast[i + 1]
            ),
            len(pts) - 1,
        )
        interior(point, len(pts), "Rabi 幅度")
        a = detail(point)["driveAmplitude"]
        cfg["piAmp"] = a
        readings = [
            scalar("π 幅度", a, "a.u."),
            scalar("相对零驱动的复读数差", contrast[point], run["unit"]),
        ]
        rule = (
            "以零驱动读数为基线，取复数差模的第一个局部最大点，记录该点实际发出的幅度。"
        )
        handoff = f"第四步用 {a:g} a.u. 的 40 ns π 脉冲制备 |1⟩，与 |0⟩ 建立 IQ 参考。"
    elif n == 3:
        point = 1
        result = run["analysis"]["classification"][0]
        cfg.update(
            centers=result["trainingCenters"],
            assignment=result["meanAssignment"],
            unit=run["unit"],
            classifierRun=run["id"],
            classifierStep=n,
        )
        readings = [
            scalar("留出分配保真度", cfg["assignment"], "1"),
            scalar("两个训练中心", cfg["centers"], run["unit"]),
        ]
        rule = "各态前半 shots 求 I/Q 中心，后半独立按最近中心分类，平均两态的正确率。"
        handoff = "第五步以这个保真度为基线，仅在候选频率和幅度的留出得分更高时替换工作点与判读中心。"
    elif n == 4:
        winner = run["analysis"]["candidate"]
        improved = winner["meanAssignment"] > cfg["assignment"]
        offset, power = (
            (winner["offsetMHz"], winner["powerScale"]) if improved else (0.0, 1.0)
        )
        part = next(
            s for s in run["slices"] if s["parameters"] == {"prep": 1, "power": power}
        )
        point = min(
            range(part["start"], part["start"] + part["count"]),
            key=lambda i: abs(pts[i]["x"] - offset),
        )
        if improved:
            cfg.update(
                readOffset=cfg["readOffset"] + offset,
                readMHz=detail(point)["readMHz"],
                readAmp=cfg["readAmp"] * power,
                readSource=n,
                centers=winner["trainingCenters"],
                assignment=winner["meanAssignment"],
                classifierRun=run["id"],
                classifierStep=n,
            )
        cfg["readSource"] = (
            n  # This step publishes the selected pulse operating point, including retention.
        )
        readings = [
            scalar("使用的读出频率", cfg["readMHz"], "MHz"),
            scalar("使用的读出幅度", cfg["readAmp"], "a.u."),
            scalar("选中留出保真度", cfg["assignment"], "1"),
        ]
        rule = "对每个频率×幅度组合分别制备 0/1、训练并在留出 shots 上比较。" + (
            "本次采用得分更高的候选。"
            if improved
            else "本次候选未超过第四步，保留原工作点。"
        )
        handoff = (
            "T₁、CPMG 和 RB 共同使用选中的读出频率、幅度和两态 IQ 中心，逐 shot 判读。"
        )
    elif n in (5, 6):
        t = fit("t1Us" if n == 5 else "t2Us")
        cfg["t1Us" if n == 5 else "t2Us"] = t
        point = min(range(len(pts)), key=lambda i: abs(pts[i]["x"] - 1000 * t))
        readings = [
            scalar("T₁" if n == 5 else "CPMG T₂", t, "μs"),
            scalar("拟合扫描点", len(pts), "点"),
        ]
        rule = "用冻结的 IQ 中心将每个 shot 判为 0 或 1，以 P(1) 随总等待时间拟合 A·exp(−t/T)+B。"
        handoff = (
            f"以 2T₁ 设置下一步的 CPMG 等待窗，本次上限 {min(500000, max(32, round(2 * t * 1000)))} ns。"
            if n == 5
            else "把 0.1T₂ 作为平均 Clifford 脉冲时长的规划预算，选择下一步 RB 扫描深度。"
        )
    else:
        deepest = max(run["analysis"]["depthMeans"], key=lambda p: p["depth"])
        point = next(i for i, p in enumerate(pts) if p["x"] == deepest["depth"])
        readings = [
            scalar("最深线路平均 P(0)", deepest["mean"], "1"),
            scalar("深度", deepest["depth"], "层"),
            scalar("独立线路", deepest["circuits"], "条"),
        ]
        rule = "各深度执行随机 Clifford 和理想逆门，用冻结的 IQ 中心计算返回 |0⟩ 的频率，再对独立线路取平均。"
        handoff = "流程终点。保存各深度的回归概率，以及对应的随机门串、逆门和计数。"
    return {
        "runId": run["id"],
        "point": point,
        "readings": readings,
        "rule": rule,
        "handoff": handoff,
    }, cfg


class SingleQubitReplays:
    def __init__(self, runs):
        self.runs = runs
        with closing(runs.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS console_journey (id TEXT PRIMARY KEY, op TEXT UNIQUE NOT NULL, request TEXT NOT NULL, document TEXT NOT NULL)"
            )

    def list(self):
        with closing(self.runs.connect()) as db:
            docs = [
                json.loads(row[0])
                for row in db.execute(
                    "SELECT document FROM console_journey ORDER BY rowid DESC"
                )
            ]
        return [
            {k: d[k] for k in ("id", "chip", "qubit", "createdAt", "sourceRun")}
            | {"count": len(d["steps"])}
            for d in docs
            if d["steps"]
        ]

    def get(self, uid):
        with closing(self.runs.connect()) as db:
            row = db.execute(
                "SELECT document FROM console_journey WHERE id=?", (uid,)
            ).fetchone()
        if row is None:
            raise APIError("CONSOLE_JOURNEY", "找不到这次单比特蓝图回放。", 404)
        return json.loads(row[0])

    def create(self, body):
        op = body.get("operationId")
        if not isinstance(op, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", op):
            raise APIError("CONSOLE_OPERATION", "需要有效的操作编号。")
        chip, qubit = body.get("chip"), body.get("qubit")
        from .console_runs import recipe_for

        recipe_for({"experiment": "vna", "chip": chip, "qubit": qubit})
        seed = body.get("seed", 31)
        if type(seed) is not int or not 0 <= seed <= 2147483600:
            raise APIError("CONSOLE_SEED", "随机种子应为非负整数。")
        source = body.get("sourceRun")
        if source is not None:
            if not isinstance(source, str):
                raise APIError("CONSOLE_SOURCE", "请选择网分归档。")
            first = self.runs.get(source)
            if (first["experiment"], first["chip"], first["qubit"]) != (
                "vna",
                chip,
                qubit,
            ):
                raise APIError("CONSOLE_SOURCE", "起点必须是同一芯片和比特的网分归档。")
            reduce_run(self.runs, {"calibration": {}}, 0, first)
        key = dumps([chip, qubit, seed, source])
        with closing(self.runs.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute(
                "SELECT request,document FROM console_journey WHERE op=?", (op,)
            ).fetchone()
            if old:
                if old[0] != key:
                    raise APIError(
                        "CONSOLE_OPERATION_CONFLICT", "同一操作号已用于其他回放。", 409
                    )
                doc = json.loads(old[1])
            else:
                doc = {
                    "id": ident("seq"),
                    "schema": 1,
                    "chip": chip,
                    "qubit": qubit,
                    "seed": seed,
                    "createdAt": now(),
                    "sourceRun": source,
                    "plan": plan(),
                    "steps": [],
                    "calibration": {},
                }
                db.execute(
                    "INSERT INTO console_journey VALUES(?,?,?,?)",
                    (doc["id"], op, key, dumps(doc)),
                )
        return doc if doc["steps"] else self.advance(doc["id"], 0)

    def advance(self, uid, index):
        doc = self.get(uid)
        if (
            type(index) is not int
            or not 0 <= index < len(METHODS)
            or index > len(doc["steps"])
        ):
            raise APIError("CONSOLE_SEQUENCE", "必须先完成前一步。", 409)
        if index < len(doc["steps"]):
            return doc
        recipe, used = recipe_for_step(doc, index)
        if index == 0 and doc["sourceRun"]:
            run = self.runs.get(doc["sourceRun"])
        else:
            run = self.runs.create({**recipe, "operationId": uid + "-" + str(index)})
        step, calibration = reduce_run(self.runs, doc, index, run)
        step.update(inputs=used, **doc["plan"][index])
        with closing(self.runs.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            latest = json.loads(
                db.execute(
                    "SELECT document FROM console_journey WHERE id=?", (uid,)
                ).fetchone()[0]
            )
            if len(latest["steps"]) == index:
                latest["steps"].append(step)
                latest["calibration"] = calibration
                db.execute(
                    "UPDATE console_journey SET document=? WHERE id=?",
                    (dumps(latest), uid),
                )
        return latest
