import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from backend import leeq_station
from backend.console_runs import ConsoleRuns
from backend.console_schematic import local_components, model_track


class LocalBlochState(unittest.TestCase):
    def test_partial_trace_retains_leakage_and_imaginary_sign(self):
        left = np.array([1, 1j, 0]) / np.sqrt(2)
        right = np.array([0, 1, 1]) / np.sqrt(2)
        psi = np.kron(left, right)
        rho = np.outer(psi, psi.conj())
        np.testing.assert_allclose(
            local_components(rho), [[0, 1, 0, 1], [0, 0, -0.5, 0.5]], atol=1e-12
        )
        bell = np.zeros(9)
        bell[[0, 4]] = 1 / np.sqrt(2)
        np.testing.assert_allclose(
            local_components(np.outer(bell, bell)), [[0, 0, 0, 1]] * 2, atol=1e-12
        )


@unittest.skipUnless(importlib.util.find_spec("leeq"), "install requirements-leeq.txt")
class ArchivedBlochTrajectory(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.runs = ConsoleRuns(Path(folder.name))

    def create(self, method, **controls):
        return self.runs.create(
            dict(
                operationId=method,
                experiment=method,
                chip="a",
                qubit="Q0",
                controls=controls,
            )
        )

    def test_rabi_samples_and_detuned_guard_end_at_archived_state(self):
        for method, offset in (("rabi", 0), ("resonator", 3.5)):
            run = self.create(method, driveDetuningMHz=offset, xyPhaseDeg=29, xyScale=0.7)
            i = run["index"]
            before = self.runs.point(run["id"], i)
            p = before["point"]
            track = model_track(self.runs, run["id"], i)
            self.assertEqual(track["kind"], "samples")
            last = p["readStartNs"] if offset else len(p["xy"]["i"])
            self.assertEqual([t for t, _ in track["frames"]], list(range(last + 1)))
            self.assertEqual(track["frames"][0][1], [[0, 0, 1, 1]])
            self.assertGreater(
                np.linalg.norm(track["frames"][len(p["xy"]["i"]) // 2][1][0][:2]), 0.01
            )
            x, y, z, weight = track["frames"][-1][1][0]
            self.assertAlmostEqual(x, 2 * p["rho"]["real"][0][1], places=7)
            self.assertAlmostEqual(y, -2 * p["rho"]["imag"][0][1], places=7)
            self.assertAlmostEqual((weight - z) / 2, p["p1"], places=7)
            self.assertEqual(self.runs.point(run["id"], i), before)

    def test_undriven_resonator_keeps_the_ground_state(self):
        run = self.create("resonator")
        track = model_track(self.runs, run["id"], run["index"])
        self.assertEqual(track["kind"], "samples")
        for _, systems in track["frames"]:
            np.testing.assert_allclose(systems, [[0, 0, 1, 1]], atol=1e-12)

    def test_model_or_sequence_mismatch_shows_only_the_archived_state(self):
        run = self.create("sq_ramsey", shots=128)
        p = self.runs.point(run["id"], 2)["point"]
        args = self.runs, run["id"], 2
        with patch.object(
            self.runs, "get", return_value={**run, "modelId": "historical"}
        ):
            mismatch = model_track(*args)
        self.assertEqual(mismatch["kind"], "snapshot")
        self.assertEqual([t for t, _ in mismatch["frames"]], [p["readStartNs"]])
        changed = {
            **p,
            "events": [{**p["events"][0], "label": "different"}, *p["events"][1:]],
        }
        with patch.object(self.runs, "point", return_value={"point": changed}):
            self.assertEqual(model_track(*args), mismatch)

    def test_cw_and_compile_only_work_without_a_solver(self):
        vna = self.create("vna", points=31)
        program = self.create("tq_cz_setup")
        with patch.object(
            leeq_station, "runtime", side_effect=AssertionError("unexpected dynamics")
        ):
            self.assertEqual(model_track(self.runs, vna["id"], 3)["kind"], "ground")
            self.assertEqual(model_track(self.runs, program["id"], 0)["frames"], [])
