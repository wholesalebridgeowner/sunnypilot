import json
import unittest
from history import History


class Tests(unittest.TestCase):
    def test_short_trips_do_not_promote_partial(self):
        h = History("ram")
        for _ in range(99):
            h = History.restore(h.accept(.45).snapshot(), "ram")
        self.assertEqual(h.summary(), (0, None, None, 99))
        self.assertAlmostEqual(h.accept(.25).summary()[1], .448)

    def test_restart_invariance_and_rollover(self):
        a = b = History("ram")
        for i in range(7313):
            x = .2 + (i // 100)*.005
            a, b = a.accept(x), b.accept(x)
            if i % 37 == 0:
                b = History.restore(b.snapshot(), "ram")
        self.assertEqual(a, b)
        self.assertEqual(a.summary()[::3], (49, 13))
        self.assertAlmostEqual(a.completed[0], .32)
        self.assertAlmostEqual(a.completed[-1], .56)

    def test_same_mean_distinct_spread(self):
        a, b = History("ram", (.2, .4)), History("ram", (.3, .3))
        self.assertAlmostEqual(a.summary()[1], b.summary()[1])
        self.assertAlmostEqual(History.restore(a.snapshot(), "ram").summary()[2], .1)
        self.assertEqual(b.summary()[2], 0)

    def test_no_legacy_promotion_or_incompatible_restore(self):
        for bad in [.366, [1, "other", [], 0, 0], [2, "ram", [], 0, 0],
                    [1, "ram", [.3]*50, 0, 0], [1, "ram", [], 100, .2],
                    [1, "ram", [], 0, .3], [1, "ram", [float("nan")], 0, 0]]:
            with self.assertRaises(ValueError):
                History.restore(json.dumps(bad), "ram")

    def test_invalid_input(self):
        for x in [-1, True, float("inf"), 1.1, None]:
            with self.assertRaises(ValueError):
                History("ram").accept(x)
