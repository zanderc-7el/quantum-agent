import cmath
import math
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import numpy as np

from backend.common import APIError
from backend.console_runs import ConsoleRuns
from backend.console_journey import SingleQubitReplays


class SingleJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.archive = ConsoleRuns(Path(cls.folder.name))
        cls.service = SingleQubitReplays(cls.archive)
        cls.source = cls.archive.create(
            dict(
                chip="a",
                qubit="Q0",
                experiment="vna",
                operationId="offset-vna",
                controls=dict(
                    points=31, spanMHz=21, offsetMHz=0.2, probeAmp=0.8, phaseDeg=28
                ),
            )
        )
        cls.request = dict(
            chip="a",
            qubit="Q0",
            sourceRun=cls.source["id"],
            seed=67,
            operationId="all-eight",
        )
        cls.doc = cls.service.create(cls.request)
        for i in range(1, 8):
            cls.doc = cls.service.advance(cls.doc["id"], i)
        cls.steps = cls.doc["steps"]
        cls.runs = [cls.archive.get(step["runId"]) for step in cls.steps]

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def trace(self, i, idx=None):
        return self.archive.point(
            self.steps[i]["runId"], self.steps[i]["point"] if idx is None else idx
        )["point"]

    def test_archive_path_and_retries_never_recompute(self):
        self.assertEqual(
            [s["owner"][:3] for s in self.steps], [f"s{i:02d}" for i in range(1, 9)]
        )
        self.assertEqual(
            [s["procedure"] for s in self.steps],
            [
                "ro_resonator_survey",
                "sq_spectroscopy",
                "sq_rabi_amplitude",
                "ro_iq01",
                "ro_optimize",
                "sq_t1",
                "sq_cpmg",
                "sq_rb",
            ],
        )
        service = SingleQubitReplays(ConsoleRuns(Path(self.folder.name)))
        with patch.object(
            service.runs,
            "create",
            side_effect=AssertionError("a replay performed acquisition"),
        ):
            self.assertEqual(service.get(self.doc["id"]), self.doc)
            self.assertEqual(service.create(self.request), self.doc)
            self.assertEqual(service.advance(self.doc["id"], 4), self.doc)
        source = self.trace(0)
        self.assertEqual(self.source["id"], self.steps[0]["runId"])
        self.assertAlmostEqual(
            complex(source["i"], source["q"]),
            complex(source["returned"]["i"], source["returned"]["q"])
            / cmath.rect(0.8, math.radians(28)),
        )
        for i, s in enumerate(self.steps):
            self.assertTrue(all(x["fromStep"] < i for x in s["inputs"]))
            with self.subTest(step=i):
                if i == 0:
                    continue
                p = self.trace(i)
                a, b = [v - p["readStartNs"] for v in p["gateNs"]]
                for k in "iq":
                    self.assertAlmostEqual(
                        np.mean(p["readOut"][k][a:b]), p[k], places=12
                    )

    def test_upstream_readings_reach_applied_waveforms(self):
        pts = self.source["points"]
        f = min(pts, key=lambda p: abs(complex(p["i"], p["q"])))["x"]
        self.assertNotEqual(f, self.source["cavity"]["groundMHz"])
        self.assertEqual(self.trace(1)["readMHz"], f)
        rows = self.runs[1]["points"]
        on, off = self.runs[1]["slices"]

        def z(p):
            return complex(p["i"], p["q"])

        idx = max(
            range(on["count"]),
            key=lambda i: abs(z(rows[on["start"] + i]) - z(rows[off["start"] + i])),
        )
        self.assertEqual(self.trace(2)["driveMHz"], self.trace(1, idx)["driveMHz"])
        a_pi = self.trace(2)["driveAmplitude"]
        pi = self.trace(3, 1)["events"][0]
        self.assertTrue(pi["channel"].startswith("XY"))
        self.assertAlmostEqual(max(np.hypot(pi["wave"]["i"], pi["wave"]["q"])), a_pi)
        self.assertEqual(
            self.trace(5)["readMHz"], self.steps[4]["readings"][0]["value"]
        )
        self.assertAlmostEqual(
            max(np.hypot(self.trace(5)["readIn"]["i"], self.trace(5)["readIn"]["q"])),
            self.steps[4]["readings"][1]["value"],
        )
        prior = self.runs[3]["analysis"]["classification"][0]
        candidate = self.runs[4]["analysis"]["candidate"]
        best = (
            candidate
            if candidate["meanAssignment"] > prior["meanAssignment"]
            else prior
        )
        for i in (5, 6, 7):
            run, p = self.runs[i], self.trace(i)
            self.assertEqual(
                run["recipe"]["classifier"]["centers"], best["trainingCenters"]
            )
            z_shot = np.array(p["shotIQ"]["i"]) + 1j * np.array(p["shotIQ"]["q"])
            center = np.array([complex(*v) for v in best["trainingCenters"]])
            assigned = (abs(z_shot - center[1]) < abs(z_shot - center[0])).sum()
            self.assertEqual(int(assigned), p["assignedCounts"]["1"])
            self.assertAlmostEqual(
                p["value"], (assigned if i < 7 else p["shots"] - assigned) / p["shots"]
            )
        self.assertAlmostEqual(
            self.runs[6]["recipe"]["scan"]["stop"],
            round(2000 * self.steps[5]["readings"][0]["value"]),
        )
        self.assertGreater(self.steps[6]["readings"][0]["value"], 25)
        self.assertLess(self.steps[6]["readings"][0]["value"], 60)
        from backend.console_dynamics import cliffords

        mean = sum(len(word) for _, word in cliffords()) / 24
        depth = min(
            32,
            max(
                4, math.floor(100 * self.steps[6]["readings"][0]["value"] / (40 * mean))
            ),
        )
        self.assertEqual(self.runs[7]["recipe"]["scan"]["stop"], depth)
        last = [p["value"] for p in self.runs[7]["points"] if p["x"] == depth]
        self.assertAlmostEqual(np.mean(last), self.steps[7]["readings"][0]["value"])

    def test_concurrent_next_and_out_of_order(self):
        doc = self.service.create({**self.request, "operationId": "race"})
        with self.assertRaises(APIError):
            self.service.advance(doc["id"], 2)
        with ThreadPoolExecutor(2) as pool:
            copies = list(
                pool.map(lambda _: self.service.advance(doc["id"], 1), range(2))
            )
        self.assertEqual(copies[0]["steps"], copies[1]["steps"])
        self.assertEqual(len(self.service.get(doc["id"])["steps"]), 2)
        with self.assertRaises(APIError):
            self.service.create({**self.request, "seed": 79})
        with self.assertRaises(APIError):
            self.service.create({**self.request, "sourceRun": self.steps[2]["runId"]})
