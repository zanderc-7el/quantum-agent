"""Independent observable and archive checks for the complete virtual console catalog."""

import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from backend import console_blueprint as bp
from backend.common import APIError, ROOT
from backend.console_runs import ConsoleRuns, catalog


class BlueprintConsole(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.archive = ConsoleRuns(Path(cls.folder.name))
        cls.runs = {}
        # Short read envelopes keep the full-coverage check light; dynamics and grid sizes are unmodified.
        for method in bp.MODELS:
            cls.runs[method] = cls.archive.create(
                dict(
                    operationId=method,
                    experiment=method,
                    chip="a",
                    qubit="Q0",
                    controls={
                        "shots": 128,
                        "readWidthNs": 64,
                        "gateStartNs": 16,
                        "gateWidthNs": 32,
                    },
                )
            )

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_schematic_reconstructs_the_archived_branch_for_each_blueprint_method(self):
        from backend.console_schematic import model_track

        for method, run in self.runs.items():
            with self.subTest(method=method):
                index = run["count"] - 1
                track = model_track(self.archive, run["id"], index)
                if run.get("kind") == "program":
                    self.assertEqual(track["kind"], "program")
                    self.assertEqual(track["frames"], [])
                    continue
                trace = self.trace(method, index)
                self.assertEqual(track["kind"], "boundaries")
                self.assertEqual(track["frames"][-1][0], trace["readStartNs"])
                populations = trace["populations"]
                for target, (_, _, z, weight) in enumerate(track["frames"][-1][1]):
                    expected = sum(p for label, p in populations.items() if label[target] == "1")
                    self.assertAlmostEqual((weight - z) / 2, expected, places=7)

    def trace(self, m, i):
        return self.archive.point(self.runs[m]["id"], i)["point"]

    def test_every_owned_and_extended_method_is_reachable_and_replayable(self):
        ownership = json.loads(
            (ROOT / "vendor/experience/config/workflow_ownership.json").read_text()
        )["agents"]
        groups = catalog()["blueprint"]
        self.assertEqual([g["id"] for g in groups], [g["id"] for g in ownership])
        for g, canonical in zip(groups, ownership):
            self.assertEqual(
                [p["id"] for p in g["methods"] if p["source"] == "蓝图"],
                canonical["procedure_ids"],
            )
        ids = [p["method"] for g in groups for p in g["methods"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids) | {"vna"}, set(catalog()["experiments"]))
        self.assertEqual(
            (
                len(groups),
                sum(p["source"] == "蓝图" for g in groups for p in g["methods"]),
                len(ids),
            ),
            (15, 44, 57),
        )
        with patch(
            "backend.console_acquisition.acquire",
            side_effect=AssertionError("history invoked solver"),
        ):
            reopened = ConsoleRuns(Path(self.folder.name))
            for m, r in self.runs.items():
                with self.subTest(m=m):
                    self.assertEqual(reopened.get(r["id"])["recipe"], r["recipe"])
                    if m == "tq_cz_setup":
                        self.assertEqual(r["kind"], "program")
                        self.assertTrue(r["program"]["events"])
                        self.assertNotIn("readOut", self.trace(m, 0))
                        continue
                    self.assertEqual(sum(s["count"] for s in r["slices"]), r["count"])
                    for i in {0, r["count"] // 2, r["count"] - 1}:
                        p = self.trace(m, i)
                        self.assertEqual(p["x"], r["points"][i]["x"])
                        self.assertEqual(sum(p["counts"].values()), p["shots"])
                        self.assertAlmostEqual(sum(p["populations"].values()), 1)
                        for lane in [p] + (
                            [p["partnerReadout"]] if "partnerReadout" in p else []
                        ):
                            a, b = [
                                (v - p["readStartNs"]) // p["dtNs"] for v in p["gateNs"]
                            ]
                            for iq in "iq":
                                self.assertAlmostEqual(
                                    np.mean(lane["readOut"][iq][a:b]),
                                    lane[iq],
                                    places=12,
                                )
                                self.assertTrue(np.allclose(lane["readIn"][iq][64:], 0))
                        self.assertEqual(len(p["counts"]), 9 if bp.needs_pair(m) else 3)

    def test_coherence_and_shots_against_independent_relations(self):
        p0 = self.trace("sq_t1", 0)["p1"]
        for i in [1, 7, 16]:
            p = self.trace("sq_t1", i)
            self.assertAlmostEqual(p["p1"] / p0, math.exp(-p["x"] / 50000), delta=0.001)
        ramsey = self.runs["sq_ramsey"]["analysis"]["readings"][0]["value"]
        self.assertAlmostEqual(ramsey, 0.5, delta=0.015)
        rb = self.trace("sq_rb", 7)
        self.assertAlmostEqual(rb["protocol"]["idealReturn"], 1)
        self.assertEqual(len(rb["protocol"]["cliffordWords"]), 8)
        for m, keys, d in [
            ("sq_xeb", ["0", "1"], 2),
            ("tq_xeb", ["00", "01", "10", "11"], 4),
        ]:
            p = self.trace(m, 4)
            ideal = p["protocol"]["idealProbabilities"]
            score = (
                d * sum(p["counts"][k] * v for k, v in zip(keys, ideal)) / p["shots"]
                - 1
            )
            self.assertAlmostEqual(p["value"], score)
        clouds = []
        for i in (0, 1):
            iq = self.trace("ro_iq01", i)["shotIQ"]
            clouds.append(np.array(iq["i"]) + 1j * np.array(iq["q"]))
        centers = [z[:64].mean() for z in clouds]
        expected = []
        for cloud in clouds:
            test = cloud[64:]
            classes = np.array([abs(test - c) for c in centers]).argmin(axis=0)
            expected.append([int(sum(classes == label)) for label in (0, 1)])
        classification = self.runs["ro_iq01"]["analysis"]["classification"][0]
        self.assertEqual(classification["heldoutCounts"], expected)
        self.assertAlmostEqual(
            classification["meanAssignment"], np.trace(expected) / 128
        )
        cm = self.runs["ro_iq012"]["analysis"]["classification"][0]["heldoutCounts"]
        self.assertEqual([sum(row) for row in cm], [64] * 3)
        self.assertTrue(
            all(
                v <= 1
                for v in self.runs["ro_iq012"]["analysis"]["classification"][0][
                    "assignment"
                ]
            )
        )

    def test_joint_outputs_tomography_and_gateoff(self):
        gate_off = self.trace("tq_gateoff_reference", 7)
        self.assertFalse(any(e["channel"] == "Coupler" for e in gate_off["events"]))
        self.assertEqual(gate_off["partnerReadout"]["target"], "Q1")
        r = self.runs["tq_process_tomography"]
        self.assertEqual([s["count"] for s in r["slices"]], [9] * 16)
        result = r["analysis"]["process"]
        self.assertEqual((result["circuits"], result["designRank"]), (144, 16))
        j = np.array(result["choiReal"]) + 1j * np.array(result["choiImag"])
        self.assertEqual(j.shape, (16, 16))
        self.assertTrue(np.allclose(j, j.conj().T))
        self.assertGreater(result["trace"], 3.5)
        c = self.runs["tq_cz_phase_verify"]["analysis"]["conditionalPhases"]
        self.assertEqual({a["target"] for a in c}, {"Q0", "Q1"})
        candidates = self.runs["tq_optimizer"]["analysis"]["candidates"]
        self.assertEqual(len(candidates), 45)
        for candidate in candidates:
            self.assertAlmostEqual(
                candidate["objective"],
                candidate["leakage"]
                + 0.5 * (1 + math.cos(candidate["conditionalPhaseRad"])),
            )
        self.assertEqual(
            min(c["objective"] for c in candidates),
            self.runs["tq_optimizer"]["analysis"]["candidate"]["objective"],
        )

    def test_configuration_binds_physics_and_rejects_invalid_pairs_and_grids(self):
        def run(method, **params):
            return self.archive.create(
                {
                    "operationId": "var-" + method,
                    "experiment": method,
                    "chip": "b",
                    "qubit": "Q1",
                    **params,
                }
            )

        for m, params in [
            ("sq_t1", {"controls": {"t1Us": 10, "t2Us": 22}}),
            ("tq_truth_table", {"partner": "Q1"}),
            ("sq_allxy", {"scan": {"start": 0, "stop": 8, "points": 9}}),
            ("sq_rb", {"scan": {"start": 1, "stop": 3, "points": 4}}),
        ]:
            with self.assertRaises(APIError):
                run(m, **params)
        altered = run(
            "sq_t1",
            controls={"t1Us": 15, "t2Us": 20},
            scan={"start": 0, "stop": 15000, "points": 3},
        )
        self.assertAlmostEqual(
            altered["points"][-1]["p1"] / altered["points"][0]["p1"],
            math.exp(-1),
            delta=0.003,
        )
        r = run(
            "tq_cz_setup", partner="Q0", controls={"couplingMHz": 8, "czWidthNs": 48}
        )
        self.assertEqual(r["recipe"]["partner"], "Q0")
        self.assertEqual(r["program"]["durationNs"], 48)
        self.assertEqual(r["program"]["events"][-1]["levelMHz"], 8)
