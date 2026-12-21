import csv, unittest
from pathlib import Path
import numpy as np

root = Path(__file__).resolve().parent


def read(name):
    with open(root / (name + ".csv")) as f:
        return list(csv.DictReader(f))


class Results(unittest.TestCase):
    def test_pairs(self):
        r = [x for x in read("pairs") if x["route"] == "46b"]
        self.assertEqual(len(r), 22)
        for k in ["mono", "dec7_mono"]:
            self.assertEqual(len(set(x[k] for x in r)), len(r))
        self.assertTrue(
            all(
                abs(float(x["mph"]) - float(x["dec7_mph"])) <= 2.01
                and x["mono"] != "89824"
                for x in r
            )
        )

    def test_control(self):
        r = [x for x in read("loops") if x["mode"] == "-1"]
        self.assertEqual(len(r), 17)
        for x in r:
            self.assertLess(float(x["ref_rmse"]), 1)
            self.assertEqual(x["span"], x["simspan"])

    def test_failed_runs(self):
        r = read("loops")
        self.assertEqual(len(r), 179)
        for x in r:
            if x["failed"]:
                self.assertEqual(x["simspan"], "")

    def test_terms(self):
        for r in read("attribution"):
            self.assertAlmostEqual(
                sum(float(r[k]) for k in "PIF"), float(r["added_inward"]), places=3
            )

    def test_speed_scan(self):
        for name in ["46b", "433", "466"]:
            a = read("straight" + name)
            self.assertTrue(all(np.diff([int(r["mono"]) for r in a]) >= 30))
