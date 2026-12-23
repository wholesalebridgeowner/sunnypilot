import math
import unittest

from openpilot.selfdrive.controls.lib import rampilot_pose_feedback as pose


class TestSensorFade(unittest.TestCase):
  def test_schedule(self):
    for speed, target in [(18, 0), (19, .5), (20, 1), (31.3, 1), (33.1, .5), (34.9, 0), (36, 0)]:
      self.assertAlmostEqual(pose._motion_share(speed), target)
      self.assertAlmostEqual(pose.push_share(speed), 1 - .22 * min(max((speed - 18) / 2, 0), 1))

  def test_crossings(self):
    ctl = pose.PoseFeedback()
    for v in ([30.] * 300 + [36.] * 600) * 3:
      prev = ctl.weight
      ctl.update(True, v, .001, .02, True, False)
      self.assertLessEqual(abs(ctl.weight - prev), pose.DT / (pose.LC_TAU + pose.DT))
    self.assertLess(ctl.weight, .00001)

  def test_fallback(self):
    ctl = pose.PoseFeedback()
    for _ in range(100):
      ctl.update(True, 32., .001, .02, True, False)
    prev = ctl.weight
    ctl.update(True, 32., .001, .02, True, True)
    self.assertLess(ctl.weight, prev)
    for active, valid, yaw in [(True, False, .02), (True, True, math.nan), (False, True, .02)]:
      ctl.update(True, 32., .001, .02, True, False)
      self.assertEqual(ctl.update(active, 32., .001, yaw, valid, False), 0.)
      self.assertEqual(ctl.weight, 0.)
