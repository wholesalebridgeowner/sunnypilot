"""RamPilot highway fade (12/23 research candidate): from about 70 to 78 mph the motion-sensor part and the softer push
back ease out together, so from about 78 mph the controller reads the wheel with the stock push back share. Below 70 mph
nothing changes. The soft push-back's small-error scale (rampilot_soft_pushback.py) is not touched."""
import math

import pytest

from openpilot.selfdrive.controls.lib import rampilot_pose_feedback as rpf
from openpilot.selfdrive.controls.lib import rampilot_soft_pushback as rsp
from openpilot.selfdrive.controls.lib.rampilot_pose_feedback import PoseFeedback, push_share

MPH = 0.44704


def _settle(v, seconds=5.0, wheel=0.0, yaw=0.001, lc=False):
  pf = PoseFeedback(); out = 0.0
  for _ in range(int(round(seconds / rpf.DT))):
    out = pf.update(True, v, wheel, yaw, True, lc)
  return pf, out


class TestFadeSettings:
  def test_values(self):
    assert rpf.FADE_V == (31.3, 34.9)
    assert rpf.FADE_V[0] / MPH == pytest.approx(70.0, abs=0.1) and rpf.FADE_V[1] / MPH == pytest.approx(78.1, abs=0.1)
    assert rpf.BLEND_V[1] < rpf.FADE_V[0] < rpf.FADE_V[1]

  def test_soft_pushback_untouched(self):
    assert rsp.BLEND_V == (18.0, 20.0)


class TestMotionShare:
  @pytest.mark.parametrize("v", [0.0, 10.0, 18.0])
  def test_off_below_40_mph(self, v):
    assert rpf._motion_share(v) == 0.0

  @pytest.mark.parametrize("v", [20.0, 25.0, 29.0, 31.3])
  def test_full_from_45_to_70_mph(self, v):
    assert rpf._motion_share(v) == 1.0

  @pytest.mark.parametrize("v", [34.9, 36.0, 40.0])
  def test_off_from_78_mph(self, v):
    assert rpf._motion_share(v) == 0.0

  def test_straight_line_between(self):
    mid = (rpf.FADE_V[0] + rpf.FADE_V[1]) / 2
    assert rpf._motion_share(mid) == pytest.approx(0.5)
    xs = [rpf.FADE_V[0] + i * 0.1 for i in range(37)]
    ys = [rpf._motion_share(x) for x in xs]
    assert all(b <= a + 1e-12 for a, b in zip(ys, ys[1:]))


class TestPushShareFade:
  @pytest.mark.parametrize("v", [20.0, 27.0, 31.3])
  def test_soft_share_45_to_70_mph(self, v):
    assert push_share(v) == pytest.approx(rpf.PUSH_SHARE)

  @pytest.mark.parametrize("v", [34.9, 36.0, 40.0])
  def test_stock_share_from_78_mph(self, v):
    assert push_share(v) == 1.0

  def test_straight_line_between(self):
    mid = (rpf.FADE_V[0] + rpf.FADE_V[1]) / 2
    assert push_share(mid) == pytest.approx(1.0 - 0.5 * (1.0 - rpf.PUSH_SHARE))

  def test_never_outside_soft_and_stock(self):
    for i in range(0, 450):
      s = push_share(i * 0.1)
      assert rpf.PUSH_SHARE - 1e-12 <= s <= 1.0

  @pytest.mark.parametrize("v", [float("nan"), float("inf"), None, "x"])
  def test_bad_numbers_still_stock(self, v):
    assert push_share(v) == 1.0


class TestPoseFeedbackFade:
  def test_unchanged_at_60_mph(self):
    pf, _ = _settle(60 * MPH)
    assert pf.weight == pytest.approx(1.0, abs=1e-3)
    assert pf.update(True, 60 * MPH, 0.0, 0.01, True, False) != 0.0   # a quick turn reaches the controller

  def test_wheel_only_at_80_mph(self):
    pf, _ = _settle(80 * MPH)
    assert abs(pf.weight) < 1e-6
    assert abs(pf.update(True, 80 * MPH, 0.0, 0.01, True, False)) < 1e-9   # the same quick turn does not

  def test_half_at_74_mph(self):
    v = (rpf.FADE_V[0] + rpf.FADE_V[1]) / 2
    pf, _ = _settle(v)
    assert pf.weight == pytest.approx(0.5, abs=1e-3)

  def test_shift_never_exceeds_limit_in_the_fade(self):
    for mph in (70, 72, 74, 76, 78):
      v = mph * MPH
      pf, out = _settle(v, wheel=0.0, yaw=0.5)
      assert abs(out) <= rpf.MAX_SHIFT / v ** 2 + 1e-12 and math.isfinite(out)

  def test_slowing_from_80_to_65_brings_the_sensor_back_smoothly(self):
    pf = PoseFeedback(); prev = None
    for i in range(1500):
      v = (80 - 15 * i / 1499) * MPH
      pf.update(True, v, 0.0, 0.001, True, False)
      if prev is not None:
        assert abs(pf.weight - prev) <= rpf.DT / (rpf.LC_TAU + rpf.DT) + 1e-12
      prev = pf.weight
    assert pf.weight > 0.9

  def test_lane_change_still_hands_to_the_wheel(self):
    pf, _ = _settle(60 * MPH)
    for _ in range(300):
      pf.update(True, 60 * MPH, 0.0, 0.001, True, True)
    assert pf.weight < 0.01

  def test_bad_pose_still_drops_at_once_in_the_fade(self):
    pf, _ = _settle(72 * MPH)
    assert pf.weight > 0.5
    assert pf.update(True, 72 * MPH, 0.0, 0.001, False, False) == 0.0 and pf.weight == 0.0
