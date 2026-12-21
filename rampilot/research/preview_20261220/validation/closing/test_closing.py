"""Check published offline results without private logs."""

import csv
from pathlib import Path
from statistics import median
import unittest


def read(name):
    with Path(__file__).with_name(name + ".csv").open(newline="") as f:
        return list(csv.DictReader(f))


class Check(unittest.TestCase):
    def test_medians(self):
        for name, expected in (
            ("older", (4.46, 4.43, 3.09)),
            ("recent", (5.23, 5.47, 3.91)),
        ):
            rows = [
                r
                for r in read("crosscheck")
                if r["name"] == name and r["variant"] == "exact" and r["lag"] == "22"
            ]
            for arm, value in zip("124", expected, strict=True):
                self.assertAlmostEqual(
                    median(float(r["slow"]) for r in rows if r["arm"] == arm), value, 2
                )

    def test_bend_tail(self):
        rows = [r for r in read("crosscheck") if r["name"] == "bends"]

        def scores(arm):
            return {r["clip"]: float(r["exit"]) for r in rows if r["arm"] == arm}

        a, b = scores("2"), scores("4")
        self.assertEqual(len(a), 11)
        self.assertEqual(a.keys(), b.keys())
        self.assertGreater(max(b[k] - a[k] for k in a), 6)

    def test_common_score(self):
        for lag, wins in [("22", 4), ("45", 3)]:
            rows = [
                r
                for r in read("crosscheck")
                if r["name"] == "matched" and r["clip"] != "89764" and r["lag"] == lag
            ]
            base = {r["clip"]: float(r["delta100"]) for r in rows if r["arm"] == "1"}
            recorded = {
                r["case"]: float(r["slow_cm"])
                for r in read("paired")
                if r["mode"] == "current" and r["stress"] == "warm_" + lag
            }
            self.assertLess(max(abs(base[k] - recorded[k]) for k in base), 0.03)
            self.assertEqual(
                sum(
                    float(r["delta100"]) < base[r["clip"]]
                    for r in rows
                    if r["arm"] == "4"
                ),
                wins,
            )

    def test_model_split(self):
        for lag, expected in [("22", 2), ("45", 0)]:
            a = [
                r
                for r in read("crosscheck")
                if r["name"] == "matched" and r["clip"] != "89764" and r["lag"] == lag
            ]
            b = [
                r
                for r in read("paired")
                if r["stress"] == "warm_" + lag
                and r["case"] in {"89734", "91114", "91300", "91360"}
            ]
            for rows, key, mode, cur, nxt, metric, count in [
                (a, "clip", "arm", "1", "4", "slow", 4),
                (b, "case", "mode", "current", "next", "slow_cm", expected),
            ]:
                base = {r[key]: float(r[metric]) for r in rows if r[mode] == cur}
                candidate = {r[key]: float(r[metric]) for r in rows if r[mode] == nxt}
                self.assertEqual(len(base), 4)
                self.assertEqual(base.keys(), candidate.keys())
                self.assertEqual(sum(candidate[k] < base[k] for k in base), count)


if __name__ == "__main__":
    unittest.main()
