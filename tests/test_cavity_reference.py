import json
import math
import re
from importlib.util import find_spec
from pathlib import Path
import unittest

SCIENCE_AVAILABLE = all(find_spec(name) is not None for name in ("numpy", "scipy"))
if SCIENCE_AVAILABLE:
    from scripts.build_cavity_reference import MANIFEST, SOURCE_ID, CURVE_ID, build_reference, match_spectrum


@unittest.skipUnless(SCIENCE_AVAILABLE, "requires NumPy and SciPy")
class CavityReferenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sources = json.loads(MANIFEST.read_text(encoding="utf-8"))["sources"]
        source = next(s for s in sources if s["id"] == SOURCE_ID)
        cls.trace = next(t for t in source["curves"] if t["id"] == CURVE_ID)

    def test_scoring_uses_reserved_frequencies_and_measured_power(self):
        reference = build_reference()
        points = reference["series"][0]["points"]
        self.assertEqual([p["y"] for p in points], self.trace["y"])
        held = [p for p in points if p["role"] == "holdout"]
        self.assertEqual(len(held), 15)
        self.assertEqual(len(points) - len(held), 46)
        score = math.sqrt(sum((p["predicted"] - p["y"]) ** 2 for p in held) / len(held))
        self.assertAlmostEqual(score, reference["validation"]["rmse"])
        self.assertTrue(10.468 < reference["parameters"]["resonanceGHz"] < 10.473)
        self.assertTrue(5 < reference["parameters"]["linewidthMHz"] < 11)

    def test_perturbing_held_points_preserves_all_fitted_predictions(self):
        original = match_spectrum(self.trace["x"], self.trace["y"])
        changed = [p["y"] + (0.1 if p["role"] == "holdout" else 0) for p in original["points"]]
        perturbed = match_spectrum(self.trace["x"], changed)
        self.assertEqual(original["parameters"], perturbed["parameters"])
        self.assertEqual([p["predicted"] for p in original["points"]], [p["predicted"] for p in perturbed["points"]])
        self.assertGreater(perturbed["validation"]["rmse"], original["validation"]["rmse"] * 5)


@unittest.skipUnless(SCIENCE_AVAILABLE and find_spec("qutip"), "requires the QuTiP environment")
class PublishedQuadratureTest(unittest.TestCase):
    def test_frozen_predictions_match_the_display_and_do_not_use_holdout_iq(self):
        import numpy as np
        from scripts.build_cavity_iq_reference import match_iq

        page = Path(__file__).resolve().parents[1] / "frontend/public/rabi-prototype.html"
        source = re.search(r'<script type="application/json" id="twin-reference-data">(.*?)</script>',
                           page.read_text(encoding="utf-8"), re.S)
        self.assertIsNotNone(source)
        dataset = json.loads(source.group(1))["iq"]
        i_points, q_points = (series["points"] for series in dataset["series"])
        x = [p["x"] for p in i_points]
        self.assertEqual(x, [p["x"] for p in q_points])
        observed = np.array([complex(i["y"], q["y"]) for i, q in zip(i_points, q_points)])
        fitted = match_iq(x, observed)
        expected = [complex(i["predicted"], q["predicted"]) for i, q in zip(i_points, q_points)]
        np.testing.assert_allclose(fitted["predicted"], expected, rtol=1e-5, atol=1e-8)
        self.assertEqual(int(fitted["holdout"].sum()), 15)
        observed[fitted["holdout"]] += 0.05 + 0.09j
        perturbed = match_iq(x, observed)
        np.testing.assert_array_equal(perturbed["predicted"], fitted["predicted"])
        self.assertGreater(perturbed["rmseI"], fitted["rmseI"])


if __name__ == "__main__":
    unittest.main()
