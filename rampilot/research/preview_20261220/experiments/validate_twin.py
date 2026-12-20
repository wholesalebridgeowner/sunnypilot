import unittest
import numpy as np
from physics import dynamics, segments, main, record, reference
from twin import simulate, grid


class TwinTests(unittest.TestCase):
    def test_physics(self):
        A, b = dynamics(27.8, 0.2)
        self.assertTrue(np.max(abs(np.linalg.eigvals(A[:5, :5]))) < 1)
        straight = np.zeros(7)
        for i in range(100):
            straight = A @ straight
        self.assertTrue(np.allclose(straight, 0))
        state = np.zeros(7)
        for i in range(100):
            state = A @ state + b * 0.01
        self.assertGreater(state[1], 0)
        self.assertGreater(state[6], 0)
        self.assertAlmostEqual((state[3] + state[4]) / 2629, 27.8 * state[1], places=5)
        self.assertAlmostEqual(state[3] * 1.7072, state[4] * 2.1728, places=4)

    def test_replay(self):
        w = segments(main)[:2]
        spec = grid()[:3]
        o = simulate(w, spec)
        self.assertEqual(np.max(abs(o["change"][:, :, 0])), 0)
        self.assertEqual(np.max(abs(o["displacement"][:, :, 0])), 0)
        self.assertGreater(
            np.max(abs(o["target"][:, :, 1] - o["target"][:, :, 0])), 0.00001
        )
        self.assertTrue(np.isfinite(o["cmd"]).all())
        self.assertLessEqual(abs(o["cmd"]).max(), 1)

    def test_delay(self):
        z = simulate(segments(main)[:2], grid()[:1])
        self.assertTrue(np.allclose(z["change"][0, :, 2, :8], 0))
        self.assertGreater(abs(z["change"][0, :, 2, 8:]).max(), 1e-6)

    def test_splits(self):
        from physics import train, later, lower

        a = segments(train)[:, 95:, 0].flatten()
        b = segments(main + later + lower)[:, 95:, 0].flatten()
        self.assertFalse(np.intersect1d(a, b).size)
        self.assertEqual(len(np.unique(b)), len(b))
        self.assertEqual(len(reference()), 2)


if __name__ == "__main__":
    unittest.main()
