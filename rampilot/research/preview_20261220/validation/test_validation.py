"""Public deterministic checks. Raw route access is unnecessary."""

import csv
import unittest
from pathlib import Path

import numpy as np
from identify import back, design, fit, windows


def data(name):
    with open(Path(__file__).with_name(name + ".csv"), newline="") as f:
        return list(csv.DictReader(f))


class Validation(unittest.TestCase):
    def test_no_preload(self):
        with self.assertRaises(ValueError):
            back(np.array([0]), np.array([0.01, 0.02]))
        np.testing.assert_array_equal(
            back([0.01, 0.015, 0.02], [0.01, 0.02]), [0, 0, 1]
        )

    def test_gap(self):
        d = {"ok": np.array([1, 1, 1, 0, 1, 1, 1], bool)}
        np.testing.assert_array_equal(windows(d, 3), [0, 4])

    def test_future_mutation(self):
        rng = np.random.default_rng(7)
        d = {
            k: rng.normal(size=200)
            for k in [
                "v",
                "yaw",
                "wheel",
                "roll",
                "acc",
                "s",
                "u",
                "i",
                "y",
                "head",
                "plan",
                "des",
            ]
        }
        d["ok"] = np.ones(200, bool)
        a, y, _, j = design(d, 20)
        for k, series in d.items():
            if k != "ok":
                series[j[0] + 1 :] += 20
        b, z, _, _ = design(d, 20)
        self.assertFalse(np.allclose(y[0], z[0]))
        for x, w in zip(a, b):
            np.testing.assert_array_equal(x[0], w[0])

    def test_training_only(self):
        a = np.arange(20.0).reshape(10, 2)
        f = fit(a, a[:, 0])
        self.assertAlmostEqual(f(a[:1])[0], f(np.vstack((a[:1], a * 1e6)))[0])

    def test_identity(self):
        rows = data("stress")
        self.assertEqual(len({(r["case"], r["mode"], r["stress"]) for r in rows}), 396)
        base = {"433": "dec7", "462": "dec18", "46b": "current"}
        ref = [
            r
            for r in rows
            if r["stress"] == "nominal" and r["mode"] == base[r["route"]]
        ]
        self.assertEqual(len(ref), 16)
        for r in ref:
            self.assertFalse(r["failed"])
            self.assertAlmostEqual(float(r["rms_cm"]), float(r["raw_cm"]), places=7)
            self.assertAlmostEqual(float(r["heading_delta_deg"]), 0)

    def test_failures_not_scored(self):
        failed = [r for r in data("stress") if r["failed"]]
        self.assertGreater(len(failed), 0)
        for r in failed:
            self.assertFalse(r["rms_cm"])

    def test_reset_factors(self):
        rows = data("history")
        self.assertEqual(len(rows), 24)
        self.assertEqual(
            [float(r["inward"]) for r in rows if r["case"] == "56256"],
            [22.4312, 22.1458, 10.3029, 10.0083, 12.0321, 11.7466, -0.0963, -0.3908],
        )

    def test_boundary(self):
        rows = data("boundary")
        end = next(r for r in rows if r["route"] == "462" and r["which"] == "last")
        start = next(r for r in rows if r["route"] == "463" and r["which"] == "valid")
        self.assertGreater(float(end["stiff"]), 1.37)
        self.assertEqual(float(start["stiff"]), 1.0)
        self.assertEqual(start["ratio"], end["ratio"])

    def test_matched(self):
        rows = data("sway")
        self.assertEqual(sum(r["group"] == "original" for r in rows), 22)
        road = [r for r in rows if r["group"] == "road"]
        self.assertEqual(len(road), 1)
        self.assertLess(abs(float(road[0]["speed"]) - float(road[0]["ref_speed"])), 2)

    def test_forecast_holdouts(self):
        self.assertEqual({r["route"] for r in data("forecast")}, {"462", "46b"})


if __name__ == "__main__":
    unittest.main()
