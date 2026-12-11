import cmath
from concurrent.futures import ThreadPoolExecutor
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import leeq_station
from backend.common import APIError
from backend.console_runs import ConsoleRuns


@unittest.skipUnless(importlib.util.find_spec("leeq"), "install requirements-leeq.txt")
class ConsoleAcquisitions(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.runs = ConsoleRuns(self.root)
        self.vna = dict(operationId="one", experiment="vna", chip="b", qubit="Q1",
                        controls={"points": 31, "phaseDeg": 37, "probeAmp": 0.4})

    def test_vna_reference_planes_and_reopen_without_solver(self):
        run = self.runs.create(self.vna)
        self.assertEqual(run["engine"]["commit"], leeq_station.REVISION)
        self.assertEqual(run["count"], 31)
        reopened = ConsoleRuns(self.root)
        with patch.object(leeq_station, "runtime", side_effect=AssertionError("replay recomputed")):
            self.assertEqual(reopened.get(run["id"]), run)
            for idx, row in enumerate(run["points"]):
                point = reopened.point(run["id"], idx)["point"]
                a = complex(point["incident"]["i"], point["incident"]["q"])
                b = complex(point["returned"]["i"], point["returned"]["q"])
                self.assertAlmostEqual(a, cmath.rect(0.4, 37 * cmath.pi / 180))
                s21 = complex(row["i"], row["q"])
                self.assertAlmostEqual(b / a, s21)
                cavity = run["cavity"]
                pole = 1 / (1 + 2j * (row["x"] - cavity["groundMHz"]) / cavity["linewidthMHz"])
                self.assertAlmostEqual(s21, 1 - cavity["notchDepth"] * pole)
                self.assertAlmostEqual(row["magnitudeDb"], 20 * cmath.log10(abs(s21)).real)
                self.assertAlmostEqual(row["phaseDeg"], cmath.phase(s21) * 180 / cmath.pi)
        self.assertEqual(run["index"], 15)

    def test_pulse_archive_integrates_each_saved_return(self):
        for method, chip in (("rabi", "a"), ("resonator", "b")):
            run = self.runs.create(dict(operationId=method, experiment=method, chip=chip, qubit="Q0",
                                        controls={"readShape": "gaussian", "gateStartNs": 15, "gateWidthNs": 85}))
            for idx, row in enumerate(run["points"]):
                p = self.runs.point(run["id"], idx)["point"]
                lo, hi = (edge - p["readStartNs"] for edge in p["gateNs"])
                self.assertEqual((lo, hi), (15, 100))
                for key in ("i", "q"):
                    samples = p["readOut"][key][lo:hi]
                    self.assertAlmostEqual(row[key], sum(samples) / len(samples), places=12)
                self.assertAlmostEqual(row["p1"], p["rho"]["real"][1][1])
                self.assertEqual(row["x"], p["x"])
                self.assertNotEqual(p["readIn"], p["readOut"])
            self.assertEqual(run["station"]["profileId"], leeq_station.STATION["profileId"])

    def test_distinct_executions_concurrent_retry_and_failure(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, retry = pool.map(self.runs.create, [self.vna, self.vna])
        self.assertEqual(first["id"], retry["id"])
        second = self.runs.create({**self.vna, "operationId": "two"})
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(first["modelId"], second["modelId"])
        with self.assertRaises(APIError):
            self.runs.create({**self.vna, "qubit": "Q0"})
        with self.assertRaises(APIError):
            self.runs.create({**self.vna, "controls": {"points": 10.5}})
        with self.assertRaises(APIError):
            self.runs.point(second["id"], second["count"])
        with patch("backend.console_runs.vna_sweep", side_effect=RuntimeError("interrupted")):
            with self.assertRaises(RuntimeError):
                self.runs.create({**self.vna, "operationId": "three"})
        self.assertEqual([item["id"] for item in self.runs.list()], [second["id"], first["id"]])

    def test_custom_pulse_axes_drive_the_solver_and_keep_observations_on_source_grid(self):
        for method, start, stop in (("rabi", .12, .72), ("resonator", -2, 8)):
            body = dict(operationId=method, experiment=method, chip="a", qubit="Q0",
                        scan=dict(start=start, stop=stop, points=13))
            run = self.runs.create(body)
            origin = 0 if method == "rabi" else run["cavity"]["groundMHz"]
            self.assertEqual(run["count"], 13)
            self.assertEqual(run["points"][0]["x"], origin + start)
            self.assertEqual(run["points"][-1]["x"], origin + stop)
            self.assertIsNone(run["score"])
            for index, sample in enumerate(run["points"]):
                self.assertNotIn("observedI", sample)
                trace = self.runs.point(run["id"], index)["point"]
                control = "driveAmplitude" if method == "rabi" else "readMHz"
                self.assertEqual(trace[control], sample["x"])
            with self.assertRaises(APIError):
                self.runs.create({**body, "scan": {"start": stop, "stop": start, "points": 13}})
