import unittest
import numpy as np
from detector import WeaveDetector, detect
import replay as r
from evaluate import lanes


class Checks(unittest.TestCase):
    def setUp(self):
        self.a = r.a[(r.a[:, 0] >= 950) & (r.a[:, 0] < 1140)]

    def test_detector(self):
        d = WeaveDetector()
        for i in range(500):
            self.assertEqual(d.step(i * 0.1, 0.06, -0.2, -10, True), 0)
        self.assertEqual(d.step(50.0, np.nan, 0.0, 0.0, True), 0.0)
        self.assertIsNone(d.last)

    def test_fail_closed(self):
        d = WeaveDetector()
        for t in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7):
            d.step(t, 0.1, 0.1, 0, True)
        d.strength = 1
        self.assertEqual(d.step(0.8, 0.0, 0.0, 0.0, False), 0)
        self.assertEqual(len(d.events), 0)
        d.step(0.9, 0, 0.1, 0, True)
        d.strength = 1
        self.assertEqual(d.step(1.4, 0.2, 0.3, 1, True), 0)
        bad = lanes.copy()
        bad[:, 2] = 0
        self.assertFalse(detect(self.a, bad).any())

    def test_prefix_and_null(self):
        def run(x):
            g = detect(x, lanes)
            return g, *r.run(x, [(2, 0.55, 1, 3)] * 2, np.column_stack([g, g * 0]))

        g, b, z = run(self.a)
        self.assertGreater(g.max(), 0.9)
        self.assertEqual(np.max(abs(b[:, 1])), 0)
        self.assertEqual(np.max(abs(z[:, 1])), 0)
        for out, expected in zip(run(self.a[:790]), (g, b, z)):
            np.testing.assert_allclose(out, expected[..., :790], atol=1e-10)

    def test_reference(self):
        for k, s, e in [("ref", 47994, 48032), ("today", 960, 1140)]:
            x = r.d[k]
            x = x[(x[:, 0] >= s - 10) & (x[:, 0] < e)]
            m = detect(x, np.load(k + ".npz")["lane"])[100:]
            print(k, "average detector weight", m.mean().round(3))
            self.assertTrue(np.all((m >= 0) & (m <= 1)))


if __name__ == "__main__":
    unittest.main()
