"""Acceptance against receiver data, real SDK outputs and point-level scope traces."""

import importlib.util
import math
import unittest

from backend import leeq_station as station
from backend.common import APIError


def recipe(chip="a", qubit="Q0", experiment="rabi", **controls):
    return {
        "chip": chip,
        "qubit": qubit,
        "experiment": experiment,
        "controls": controls,
    }


class StationContract(unittest.TestCase):
    def test_catalog_and_input_validation(self):
        fixed = station.catalog()["station"]
        self.assertEqual(fixed["sampleRateMSps"], 1000)
        self.assertEqual(fixed["profileId"], "arclight-private-f8-q11-v3")
        self.assertEqual(
            fixed["ports"], {"XY": [0, 0], "Read in": [8, 0], "Read out": [0, 0]}
        )
        for args in [
            recipe("x"),
            recipe(qubit="Q5"),
            recipe(xyWidthNs=4.5),
            recipe(xyPhaseDeg=True),
            recipe(readShape="unknown"),
            recipe(gateWidthNs=300),
            recipe(xyScale=float("nan")),
            recipe(arbitrary=1),
        ]:
            with self.subTest(args=args), self.assertRaises(APIError):
                station.validate(args)


@unittest.skipUnless(importlib.util.find_spec("leeq"), "install requirements-leeq.txt")
class StationScience(unittest.TestCase):
    def test_reference_points_match_waveforms_and_held_out_errors(self):
        import numpy as np

        for chip, experiment, train, test, limits in [
            ("a", "rabi", 16, 5, [0.028]),
            ("b", "resonator", 46, 15, [3.5e-5, 3.4e-5]),
        ]:
            run = station.calculate(recipe(chip, "Q0", experiment))
            self.assertEqual(run["engine"]["commit"], station.REVISION)
            self.assertEqual(run["score"]["count"], test)
            self.assertEqual(run["score"]["train"], train)
            errors = [[] for _ in limits]
            for idx, p in enumerate(run["points"]):
                result = station.calculate(
                    dict(run["recipe"], runId=run["runId"], index=idx), detail=True
                )
                self.assertEqual(
                    (result["runId"], result["index"]), (run["runId"], idx)
                )
                trace = result["point"]
                lo, hi = (t - trace["readStartNs"] for t in trace["gateNs"])
                for key in ["i", "q"]:
                    self.assertAlmostEqual(trace[key], p[key], places=12)
                    self.assertAlmostEqual(
                        np.mean(trace["readOut"][key][lo:hi]), p[key], places=12
                    )
                self.assertEqual(len(trace["xy"]["i"]), 40)
                self.assertAlmostEqual(trace["rho"]["real"][1][1], p["p1"], places=12)
                if idx % 4 == 2:
                    self.assertEqual(p["role"], "holdout")
                    for j, key in enumerate(["i", "q"][: len(limits)]):
                        errors[j].append(p[key] - p["observed" + key.upper()])
                else:
                    self.assertEqual(p["role"], "calibration")
                self.assertEqual("observedQ" in p, chip == "b")
            for j, limit in enumerate(limits):
                rmse = math.sqrt(sum(v * v for v in errors[j]) / test)
                self.assertAlmostEqual(
                    rmse, run["score"][["rmseI", "rmseQ"][j]], places=13
                )
                self.assertLess(rmse, limit)

    def test_changed_pulses_state_and_measurement(self):
        import numpy as np

        default = station.calculate(recipe())
        phase = station.calculate(recipe(xyPhaseDeg=90))
        p = phase["point"]
        np.testing.assert_allclose(p["xy"]["i"], 0, atol=1e-12)
        np.testing.assert_allclose(p["xy"]["q"], default["point"]["xy"]["i"])
        self.assertIsNone(phase["score"])
        np.testing.assert_allclose(p["p1"], default["point"]["p1"])
        self.assertFalse(np.allclose(p["rho"]["real"], default["point"]["rho"]["real"]))
        run = station.calculate(
            recipe(
                xyScale=0.71,
                xyWidthNs=64,
                xyShape="gaussian",
                driveDetuningMHz=4,
                readShape="blackman",
                readWidthNs=120,
                readPhaseDeg=32,
                gateStartNs=20,
                gateWidthNs=70,
            )
        )
        self.assertNotEqual(run["runId"], default["runId"])
        self.assertNotAlmostEqual(run["point"]["i"], default["point"]["i"])
        p = run["point"]
        self.assertEqual(len(p["xy"]["i"]), 64)
        self.assertEqual(p["gateNs"], [108, 178])
        rho = np.array(p["rho"]["real"]) + 1j * np.array(p["rho"]["imag"])
        np.testing.assert_allclose(rho, rho.conj().T, atol=1e-12)
        self.assertAlmostEqual(np.trace(rho).real, 1)
        self.assertGreaterEqual(np.linalg.eigvalsh(rho).min(), -1e-12)
        for key in ["i", "q"]:
            self.assertAlmostEqual(np.mean(p["readOut"][key][20:90]), p[key])
        self.assertNotEqual(p["readIn"], p["readOut"])
        self.assertEqual(station.calculate(recipe())["runId"], default["runId"])
        with self.assertRaisesRegex(APIError, "运行参数"):
            station.calculate(
                dict(run["recipe"], runId=default["runId"], index=0), detail=True
            )
        with self.assertRaisesRegex(APIError, "扫描点"):
            station.calculate(
                dict(run["recipe"], runId=run["runId"], index=-1), detail=True
            )

    def test_all_virtual_targets_use_the_same_station_and_procedures(self):
        for chip in station.catalog()["chips"]:
            for qubit in chip["qubits"]:
                for experiment in station.EXPERIMENTS:
                    with self.subTest(
                        chip=chip["id"], qubit=qubit, experiment=experiment
                    ):
                        run = station.calculate(recipe(chip["id"], qubit, experiment))
                        self.assertEqual(run["station"], station.STATION)
                        self.assertEqual(len(run["points"]), run["index"] * 2 + 1)
                        if qubit == "Q1":
                            self.assertIsNone(run["record"])
                            self.assertIsNone(run["score"])
                        self.assertTrue(math.isfinite(run["point"]["i"]))
