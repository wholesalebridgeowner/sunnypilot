import unittest
import csv
import hashlib
from pathlib import Path
from diagnostic import trim_only

HERE = Path(__file__).resolve().parent


class TestHybrid(unittest.TestCase):
    def test_direction(self):
        for v in range(-350, 351, 7):
            for p in range(-350, 351, 11):
                for d in (-1, 0, 1):
                    x = trim_only(v, p, d)
                    self.assertLessEqual(abs(x), abs(v))
                    self.assertGreaterEqual(x * v, 0)
                    if v * d <= 0 or v * p <= 0:
                        self.assertEqual(x, v)
                    self.assertEqual(x, -trim_only(-v, -p, -d))

    def test_trim(self):
        self.assertEqual(trim_only(15, 10, 1), 10)
        self.assertEqual(trim_only(-15, -10, 1), -15)

    def test_missing(self):
        with self.assertRaises(ValueError):
            trim_only(15, float("nan"), 1)

    def test_pinned_sources(self):
        for row in (
            (HERE.parent / "star_review" / "SHA256SUMS").read_text().splitlines()
        ):
            sha, file = row.split()
            src = (HERE / "upstream" / file).read_text().rstrip() + "\n"
            self.assertEqual(hashlib.sha256(src.encode()).hexdigest(), sha)

    def test_results(self):
        with (HERE / "hybrid.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 159)
        ref = [r for r in rows if r["mode"] == "reference"]
        self.assertEqual(len(ref), 33)
        self.assertLess(max(float(r["rmse"]) for r in ref), 1)
        self.assertTrue(
            all(int(r["count"]) == 120 for r in rows if r["phase"] == "entry")
        )
        self.assertTrue(
            all(
                float(r["delta_same"]) == 0
                for r in rows
                if r["phase"] == "entry" and r["mode"] == "no_boost"
            )
        )
        self.assertTrue(
            all(not r["replay"] for r in rows if r["mode"] == "trim_diagnostic")
        )
