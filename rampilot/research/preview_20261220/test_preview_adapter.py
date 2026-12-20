"""Synthetic tests for preview_adapter. No driving data, device or network."""
import unittest
import numpy as np
import preview_adapter as PA
from shadow_preview import compare_preview


def arc_track(k_left, n=400, ds=2.0, heading0=0.0, x0=0.0, y0=0.0):
  """Points along a path of constant LEFT-positive curvature, heading CCW from east."""
  s = np.arange(n) * ds; th = heading0 + k_left * s
  if abs(k_left) < 1e-9:
    x = x0 + s * np.cos(heading0); y = y0 + s * np.sin(heading0)
  else:
    x = x0 + (np.sin(th) - np.sin(heading0)) / k_left; y = y0 - (np.cos(th) - np.cos(heading0)) / k_left
  compass = (90.0 - np.degrees(th)) % 360.0
  return np.c_[x, y], compass, th


class Plan(unittest.TestCase):
  def test_plan_sign_converted_once(self):
    v = np.full(33, 30.0)
    right = PA.from_model_plan(0.0, np.full(33, 0.06), v)          # orientationRate.z + = right turn
    k = PA.curvature_at(right, (0.5, 2.0))
    self.assertAlmostEqual(k[0], -0.002); self.assertAlmostEqual(k[1], -0.002)

  def test_plan_rejects_malformed(self):
    with self.assertRaises(ValueError): PA.from_model_plan(0.0, np.zeros(32), np.ones(33))
    with self.assertRaises(ValueError): PA.from_model_plan(0.0, np.r_[np.nan, np.zeros(32)], np.ones(33))
    with self.assertRaises(ValueError): PA.from_model_plan(np.nan, np.zeros(33), np.ones(33))

  def test_poly_right_turn_is_negative(self):
    t = PA.T_IDXS; v = 30.0; k = 0.002                              # right turn of radius 500 m
    th = v * k * t; x = np.sin(th) / k; y = (1 - np.cos(th)) / k      # y right positive, as logged
    c = np.polynomial.polynomial.polyfit(t, np.c_[x, y], 4)
    smp = PA.from_path_poly(0.0, c[:, 0], c[:, 1])
    ks = PA.curvature_at(smp, (0.5, 1.0, 2.0, 3.0, 5.0))
    for kk in ks:
      self.assertLess(kk, 0); self.assertAlmostEqual(kk, -k, delta=2e-4)

  def test_poly_straight_is_zero(self):
    c = np.polynomial.polynomial.polyfit(PA.T_IDXS, np.c_[30 * PA.T_IDXS, 0 * PA.T_IDXS], 4)
    smp = PA.from_path_poly(0.0, c[:, 0], c[:, 1])
    for kk in PA.curvature_at(smp): self.assertAlmostEqual(kk, 0.0, places=6)

  def test_observation_bounds(self):
    smp = PA.from_model_plan(5.0, np.zeros(33), np.full(33, 30.0))
    obs = PA.observation(smp, 0.9)
    self.assertEqual(obs.stamp, 5.0); self.assertLessEqual(max(obs.seconds), 10.0)
    self.assertIsNone(PA.curvature_at(smp, (11.0,))[0])
    slow = PA.from_model_plan(5.0, np.zeros(33), np.full(33, 0.5))   # stopped: no curvature
    self.assertIsNone(PA.observation(slow, 0.9))


class Road(unittest.TestCase):
  def setUp(self):
    self.k = 0.004                                                  # left bend, radius 250 m
    xy, compass, th = arc_track(self.k)
    v = np.full(len(xy), 30.0)
    self.idx = PA.RoadIndex.build(xy, compass, self.k * v, v)
    self.xy, self.compass = xy, compass

  def test_index_curvature_and_heading(self):
    np.testing.assert_allclose(self.idx.curvature, self.k)
    np.testing.assert_allclose(np.diff(self.idx.path_heading) / np.diff(self.idx.s), self.k, rtol=1e-3)

  def test_same_direction_matches(self):
    m = PA.Matcher(self.idx).match(10.0, self.xy[100] + [0.5, 0.5], self.compass[100], 30.0)
    self.assertIsNotNone(m); self.assertFalse(m.ambiguous); self.assertTrue(m.same_carriageway)
    self.assertAlmostEqual(m.along_m, self.idx.s[100], delta=2.5)

  def test_reversed_trace_rejected(self):
    # driving the same line the other way (the Dec 19 reversed-trace falsification case)
    m = PA.Matcher(self.idx).match(10.0, self.xy[100], (self.compass[100] + 180) % 360, 30.0)
    self.assertIsNone(m)

  def test_parallel_road_rejected(self):
    th = np.deg2rad(90 - self.compass[100]); off = 20.0 * np.array([-np.sin(th), np.cos(th)])
    self.assertIsNone(PA.Matcher(self.idx).match(10.0, self.xy[100] + off, self.compass[100], 30.0))

  def test_loop_is_ambiguous(self):
    xy, compass, _ = arc_track(0.0, n=200)
    xy2 = np.r_[xy, xy + [0.3, 0.0]]; c2 = np.r_[compass, compass]     # the same road driven twice
    v = np.full(len(xy2), 30.0); idx = PA.RoadIndex.build(xy2, c2, 0 * v, v)
    m = PA.Matcher(idx).match(1.0, xy[50], compass[50], 30.0)
    self.assertTrue(m.ambiguous)

  def test_along_track_jump_flagged(self):
    M = PA.Matcher(self.idx)
    self.assertFalse(M.match(10.0, self.xy[100], self.compass[100], 30.0).ambiguous)
    self.assertTrue(M.match(11.0, self.xy[200], self.compass[200], 30.0).ambiguous)   # 200 m in 1 s at 30 m/s

  def test_stale_gap_resets_continuity(self):
    M = PA.Matcher(self.idx)
    M.match(10.0, self.xy[100], self.compass[100], 30.0)
    self.assertFalse(M.match(20.0, self.xy[250], self.compass[250], 30.0).ambiguous)  # 10 s gap: fresh start

  def test_prefix_invariance(self):
    fixes = [(10.0 + i, self.xy[100 + 15 * i], self.compass[100 + 15 * i]) for i in range(10)]
    a = PA.Matcher(self.idx); first = [a.match(t, p, c, 30.0) for t, p, c in fixes]
    b = PA.Matcher(self.idx); changed = fixes[:5] + [(t, p + 50.0, (c + 90) % 360) for t, p, c in fixes[5:]]
    second = [b.match(t, p, c, 30.0) for t, p, c in changed]
    self.assertEqual(first[:5], second[:5])

  def test_compare_preview_left_bend(self):
    M = PA.Matcher(self.idx); m = M.match(10.0, self.xy[100], self.compass[100], 30.0)
    cam = PA.observation(PA.from_model_plan(10.0, np.full(33, -self.k * 30.0), np.full(33, 30.0)), 0.9)
    for r in compare_preview(10.0, 30.0, cam, (m, self.idx.s, self.idx.path_heading)):
      self.assertAlmostEqual(r["prior_curvature"], self.k, delta=1e-4)
      self.assertAlmostEqual(r["camera_curvature"], self.k, delta=1e-9)
      self.assertAlmostEqual(r["disagreement_mps2"], 0.0, delta=0.1)


if __name__ == "__main__":
  unittest.main()
