from closed import *
import unittest


class Tests(unittest.TestCase):
    def setUp(self):
        self.x = list(samples(960, 1140))[:2]

    def test_identity(self):
        o = simulate(self.x, grid([3.5]))
        for k in ["change", "displacement"]:
            self.assertLess(np.max(abs(o[k][:, :, 0])), 1e-11)
        self.assertGreater(np.max(abs(o["change"][:, :, 1])), 0.001)

    def test_feedback(self):
        f = simulate(self.x, grid([3.5])[:1], impulse=0.04)
        z = simulate(self.x, grid([3.5])[:1], feedback=False, impulse=0.04)
        self.assertGreater(
            np.max(abs(f["target"][:, :, 0] - z["target"][:, :, 0])), 0.001
        )
        for p in [[beta[0], 0, 0], [0, 0, beta[2]]]:
            a = simulate(self.x, grid([3.5])[:1], policy=p, impulse=0.04)
            self.assertGreater(
                np.max(abs(a["target"][:, :, 0] - z["target"][:, :, 0])), 0.001
            )

    def test_prefix(self):
        f = simulate(self.x, grid([6])[:2])
        z = simulate([x[:-40] for x in self.x], grid([6])[:2])
        for k in z:
            np.testing.assert_allclose(f[k][..., :-40], z[k], atol=1e-9)

    def test_delay(self):
        z = simulate(self.x, grid([6])[:1])
        self.assertGreater(np.max(abs(z["change"][:, :, 0])), 0.001)
        self.assertTrue(np.all(abs(z["cmd"]) <= 1))


if __name__ == "__main__":
    unittest.main()
