"""RamPilot motion-sensor feedback: from about 45 to 70 mph the truck's quick turn from livePose, the slow part from the
wheel reading and a softer push back that moves with the sensor's share; both ease back to 48cb508 from 70 to 78 mph, during
lane changes and whenever livePose is not good.
The rule itself, the real torque controller built for the Ram 1500, the wiring in controlsd, and the real
controlsd.state_control on made-up messages (skipped where the compiled messaging library is missing)."""
import math
import random
from pathlib import Path

import pytest

from openpilot.selfdrive.controls.lib import rampilot_pose_feedback as rpf
from openpilot.selfdrive.controls.lib.rampilot_pose_feedback import PoseFeedback, age_s, motion_share, pose_usable, received_age_s

ROOT = Path(__file__).resolve().parents[4]
HWY = 24.0   # m/s, about 54 mph: in the motion sensor's band
TICK = rpf.DT


def _run(pf, seconds, v=HWY, wheel=0.0, yaw=0.0, ok=True, lc=False, active=True):
  out = 0.0
  for _ in range(int(round(seconds / TICK))):
    out = pf.update(active, v, wheel, yaw, ok, lc)
  return out


class TestSettings:
  def test_values(self):
    from openpilot.selfdrive.controls.lib import rampilot_soft_pushback as rsp
    assert rpf.BLEND_V == rsp.BLEND_V == (18.0, 20.0)
    assert (rpf.SLOW_TAU, rpf.LC_TAU, rpf.MAX_SHIFT, rpf.STALE_S, rpf.DT, rpf.REENTRY_S) == (3.0, 0.5, 0.5, 0.2, 0.01, 1.0)
    assert (rpf.REENTRY_SAMPLES, rpf.HELD_TAU) == (5, 0.1)
    assert rpf.FADE_V == (31.3, 34.9) and rpf.MOTION_MAX == 1.0 and rpf.AHEAD_S == 0.02 and rpf.PUSH_SHARE == 0.78

  @pytest.mark.parametrize("gone", ["OFF_BELOW", "PUSH_V", "speed_shares", "push_share"])
  def test_one_share_for_both(self, gone):
    assert not hasattr(rpf, gone)                                     # no speed rule of its own for the push back
    assert not hasattr(PoseFeedback(), "share") and not hasattr(PoseFeedback(), "soft")

  def test_same_car_as_the_bend_strength(self):
    from openpilot.selfdrive.controls.lib import rampilot_bend_strength
    assert rpf.applies is rampilot_bend_strength.applies


class TestMotionShare:
  @pytest.mark.parametrize("v", [0.0, 5.0, 12.0, 17.9, 18.0])
  def test_none_below_40_mph(self, v):
    assert motion_share(v) == 0.0

  @pytest.mark.parametrize("v", [20.0, 24.0, 27.7, 31.3])
  def test_motion_sensor_from_45_to_70_mph(self, v):
    assert motion_share(v) == rpf.MOTION_MAX

  def test_straight_line_on(self):
    assert motion_share(19.0) == pytest.approx(0.5 * rpf.MOTION_MAX)

  def test_fades_out_from_70_to_78_mph_48cb508_above(self):
    assert motion_share(33.1) == pytest.approx(0.5 * rpf.MOTION_MAX)
    assert motion_share(32.2) == pytest.approx(0.75 * rpf.MOTION_MAX)
    for v in (34.9, 36.0, 38.4, 60.0):
      assert motion_share(v) == 0.0

  @pytest.mark.parametrize("v", [float("nan"), float("inf"), None, "x"])
  def test_bad_numbers_are_none(self, v):
    assert motion_share(v) == 0.0


class TestAge:
  def test_seconds_between_the_messages(self):
    assert age_s(10_000_000_000, 9_700_000_000) == pytest.approx(0.3)

  def test_pose_a_little_newer_than_now_is_fresh(self):
    assert age_s(10_000_000_000, 10_002_000_000) == 0.0
    assert age_s(10_000_000_000, 10_020_000_000) == 0.0

  @pytest.mark.parametrize("ahead_ns", [20_000_001, 100_000_000, 1_000_000_000])
  def test_pose_stamped_ahead_is_not_fresh(self, ahead_ns):
    assert age_s(10_000_000_000, 10_000_000_000 + ahead_ns) == math.inf

  @pytest.mark.parametrize("now,then", [(0, 5), (5, 0), (-1, 5), (None, 5), ("x", 5)])
  def test_never_seen_or_bad_is_not_fresh(self, now, then):
    assert age_s(now, then) == math.inf


class TestReceivedAge:
  def test_seconds_since_it_arrived(self):
    assert received_age_s(105.3, 105.0) == pytest.approx(0.3)
    assert received_age_s(105.0, 105.0) == 0.0

  @pytest.mark.parametrize("now,then", [(105.0, 0.0), (105.0, -1.0), (105.0, 105.1), (math.nan, 1.0), (105.0, math.inf),
                                        (None, 1.0), ("x", 1.0)])
  def test_never_arrived_ahead_or_bad_is_not_fresh(self, now, then):
    assert received_age_s(now, then) == math.inf


class TestPoseUsable:
  GOOD = dict(fresh_s=0.0, checks_ok=True, inputs_ok=True, sensors_ok=True, posenet_ok=True, yaw_valid=True, calibrated=True)

  def test_all_good(self):
    assert pose_usable(**self.GOOD) is True
    assert pose_usable(**{**self.GOOD, "fresh_s": rpf.STALE_S}) is True

  @pytest.mark.parametrize("field", ["checks_ok", "inputs_ok", "sensors_ok", "posenet_ok", "yaw_valid", "calibrated"])
  def test_any_flag_down_is_not_usable(self, field):
    assert pose_usable(**{**self.GOOD, field: False}) is False

  @pytest.mark.parametrize("age", [0.21, 1.0, math.inf, math.nan])
  def test_late_is_not_usable(self, age):
    assert pose_usable(**{**self.GOOD, "fresh_s": age}) is False


class TestRule:
  def test_starts_on_the_wheel_reading_exactly(self):
    pf = PoseFeedback()
    assert abs(pf.update(True, HWY, 0.001, 0.05, True, False)) < 1e-15  # any steady gap between the two is the slow part

  def test_steady_gap_between_the_readings_changes_nothing(self):
    pf = PoseFeedback()
    assert abs(_run(pf, 20.0, wheel=2e-4, yaw=0.004)) < 1e-12        # wheel and sensor disagree by a steady 0.1 m/s^2

  def test_quick_turn_comes_from_the_motion_sensor(self):
    pf = PoseFeedback()
    _run(pf, 5.0)                                                     # weight up, both readings straight
    step = 0.2 / HWY ** 2                                             # the truck turns 0.2 m/s^2 more; the wheel has not moved
    change = _run(pf, 0.1, yaw=step * HWY)
    assert change == pytest.approx(rpf.MOTION_MAX * step, rel=0.05)   # MOTION_MAX of it; the rest stays the wheel reading

  def test_slow_part_goes_back_to_the_wheel_reading(self):
    pf = PoseFeedback()
    _run(pf, 5.0)
    step = 0.2 / HWY ** 2
    assert abs(_run(pf, 3 * rpf.SLOW_TAU, yaw=step * HWY)) < 0.06 * step

  @pytest.mark.parametrize("v", [5.0, 12.0, 17.9, 18.0])
  def test_stock_below_40_mph(self, v):
    pf = PoseFeedback()
    for k in range(600):
      assert pf.update(True, v, 1e-4 * math.sin(k / 30), 0.003 * math.cos(k / 7), True, False) == 0.0

  def test_comes_on_gently_in_a_straight_line_over_lc_tau(self):
    pf = PoseFeedback()
    _run(pf, rpf.REENTRY_S - TICK)
    assert pf.weight == 0.0                                           # waits REENTRY_S of good livePose first
    pf.update(True, HWY, 0.0, 0.0, True, False)
    assert pf.weight == pytest.approx(TICK / rpf.LC_TAU)
    _run(pf, rpf.LC_TAU / 2 - TICK)
    assert pf.weight == pytest.approx(0.5)
    _run(pf, rpf.LC_TAU / 2)
    assert pf.weight == rpf.MOTION_MAX

  def test_lane_change_hands_back_to_the_wheel_reading_and_returns(self):
    pf = PoseFeedback()
    _run(pf, 5.0)
    _run(pf, rpf.LC_TAU / 2, lc=True)
    assert pf.weight == pytest.approx(max(rpf.MOTION_MAX - 0.5, 0.0))
    _run(pf, rpf.LC_TAU / 2, lc=True)
    assert pf.weight == 0.0
    step = 0.3 / HWY ** 2
    assert abs(_run(pf, 0.05, yaw=step * HWY, lc=True)) < 0.01 * step
    _run(pf, 4.0)
    assert pf.weight == rpf.MOTION_MAX

  @pytest.mark.parametrize("bad", [dict(ok=False), dict(yaw=float("nan")), dict(yaw=float("inf"))])
  def test_bad_motion_sensor_fades_its_last_good_part_out_without_a_step(self, bad):
    pf = PoseFeedback()
    _run(pf, 5.0)
    last = _run(pf, 0.2, yaw=0.3 / HWY)                               # a quick turn: a real part from the sensor
    held = pf.held
    assert abs(last) > 0.5 * abs(held) > 0.0
    for k in range(1, int(round(rpf.LC_TAU / TICK)) + 1):
      change = _run(pf, TICK, yaw=0.3 / HWY, **bad) if "yaw" not in bad else _run(pf, TICK, **bad)
      assert pf.bias is None
      fade = max(1.0 - k * TICK / rpf.HELD_TAU, 0.0)
      assert change == pytest.approx(pf.weight * held * fade, abs=1e-15)   # nothing new from the sensor
      assert abs(change - last) <= abs(held) * (TICK / rpf.HELD_TAU + TICK / rpf.LC_TAU) + 1e-15
      if k * TICK >= rpf.HELD_TAU - 1e-9:
        assert change == 0.0 and pf.shift == 0.0                      # the wheel reading after HELD_TAU
      last = change
    assert pf.weight == 0.0 and pf.push_share == 1.0                  # share and push out within LC_TAU

  def test_a_stale_part_never_works_against_a_reversed_wheel_reading_for_long(self):
    pf = PoseFeedback()
    _run(pf, 5.0)
    _run(pf, 0.3, yaw=3.0 / HWY)                                      # held at the cap, +0.5 m/s^2
    assert pf.shift == pytest.approx(rpf.MAX_SHIFT, rel=1e-6)
    wheel = -0.2                                                      # the truck reverses as livePose goes bad
    for k in range(1, 30):
      pf.update(True, HWY, wheel / HWY ** 2, 3.0 / HWY, False, False)
      seen = wheel + pf.shift                                         # what the controller works from
      if k * TICK >= 0.06 - 1e-9:
        assert seen < 0.0                                             # the wheel reading's direction by 60 ms
      if k * TICK >= rpf.HELD_TAU - 1e-9:
        assert pf.shift == 0.0

  @pytest.mark.parametrize("bad", [dict(ok=False), dict(yaw=float("nan"))])
  def test_bad_motion_sensor_walks_out_and_back_in(self, bad):
    pf = PoseFeedback()
    _run(pf, 5.0)
    _run(pf, TICK, **bad)
    assert pf.weight == pytest.approx(rpf.MOTION_MAX - TICK / rpf.LC_TAU)
    _run(pf, rpf.LC_TAU - TICK, **bad)
    assert pf.weight == 0.0 and pf.bias is None                       # 48cb508 within LC_TAU, not 3.5 s
    _run(pf, rpf.REENTRY_S - TICK)
    assert pf.weight == 0.0                                           # back in only after REENTRY_S unbroken
    _run(pf, rpf.LC_TAU)
    assert pf.weight == rpf.MOTION_MAX

  def test_lane_change_returns_to_48cb508_exactly_and_comes_back(self):
    pf = PoseFeedback()
    _run(pf, 5.0)
    _run(pf, rpf.LC_TAU, lc=True)
    assert pf.weight == 0.0
    _run(pf, rpf.LC_TAU)
    assert pf.weight == rpf.MOTION_MAX

  @pytest.mark.parametrize("v", [20.0, 25.0, 27.7, 31.3])
  def test_motion_sensor_at_45_to_70_mph(self, v):
    pf = PoseFeedback()
    _run(pf, 5.0, v=v)
    assert pf.weight == rpf.MOTION_MAX

  @pytest.mark.parametrize("v", [34.9, 36.0, 37.0, 38.4])
  def test_above_78_mph_it_is_48cb508(self, v):
    pf = PoseFeedback()
    _run(pf, 5.0, v=v)
    assert pf.weight == 0.0
    assert _run(pf, 0.2, v=v, yaw=0.3 / v) == 0.0                     # a quick turn: the wheel reading only

  def test_fades_with_speed_without_a_jump(self):
    pf = PoseFeedback()
    _run(pf, 5.0, v=30.0)
    assert pf.weight == rpf.MOTION_MAX
    _run(pf, 5.0, v=33.1)
    assert pf.weight == pytest.approx(0.5 * rpf.MOTION_MAX)
    last = pf.weight
    for k in range(300):
      pf.update(True, 30.0 + 5.0 * k / 300, 0.0, 0.0, True, False)
      assert abs(pf.weight - last) <= TICK / rpf.LC_TAU + 1e-12
      last = pf.weight
    assert pf.weight == 0.0

  @pytest.mark.parametrize("kw", [dict(active=False), dict(v=float("nan")), dict(wheel=float("nan")), dict(v=0.5)])
  def test_off_or_bad_numbers_reset_to_stock(self, kw):
    pf = PoseFeedback()
    _run(pf, 5.0)
    _run(pf, 0.2, yaw=0.3 / HWY)
    assert _run(pf, TICK, **kw) == 0.0
    assert pf.weight == 0.0 and pf.bias is None

  def test_not_numbers_reset_to_stock(self):
    pf = PoseFeedback()
    _run(pf, 5.0)
    assert pf.update(True, "x", 0.0, 0.0, True, False) == 0.0 and pf.bias is None

  @pytest.mark.parametrize("sign", [1.0, -1.0])
  def test_never_more_than_max_shift(self, sign):
    pf = PoseFeedback()
    _run(pf, 5.0)
    change = _run(pf, 0.5, yaw=sign * 3.0 / HWY)                    # a 3 m/s^2 jump in the sensor
    assert change * HWY ** 2 == pytest.approx(sign * rpf.MOTION_MAX * rpf.MAX_SHIFT, rel=1e-3)
    assert pf.shift == pytest.approx(sign * rpf.MOTION_MAX * rpf.MAX_SHIFT, rel=1e-3)

  def test_flickering_sensor_never_steps_the_weight(self):
    pf = PoseFeedback()
    _run(pf, 5.0)
    last = pf.weight
    for k in range(2000):                                             # good and bad every few ticks, and lane changes
      pf.update(True, HWY, 0.0, 0.002 * math.sin(k / 9), k % 7 > 2, k % 300 < 40)
      assert abs(pf.weight - last) <= TICK / rpf.LC_TAU + 1e-12
      assert 0.0 <= pf.weight <= rpf.MOTION_MAX
      last = pf.weight

  def test_random_drive_stays_bounded_and_finite(self):
    rng = random.Random(7)
    pf = PoseFeedback()
    for _ in range(20000):
      v = rng.choice([rng.uniform(0, 40), HWY])
      change = pf.update(rng.random() > 0.01, v, rng.uniform(-0.003, 0.003), rng.uniform(-0.2, 0.2), rng.random() > 0.02,
                         rng.random() < 0.1)
      assert math.isfinite(change)
      assert abs(change) * max(v, 1.0) ** 2 <= rpf.MAX_SHIFT + 1e-9
      assert 0.0 <= pf.weight <= 1.0


class TestPushShare:
  def test_48cb508_to_start_with(self):
    assert PoseFeedback().push_share == 1.0

  @pytest.mark.parametrize("v", [20.0, HWY, 27.7, 31.3])
  def test_softer_with_the_sensor_fully_in(self, v):
    pf = PoseFeedback()
    _run(pf, 5.0, v=v)
    assert pf.push_share == pytest.approx(rpf.PUSH_SHARE)

  @pytest.mark.parametrize("v,want", [(5.0, 1.0), (17.9, 1.0), (19.0, 0.89), (33.1, 0.89), (34.9, 1.0), (40.0, 1.0)])
  def test_by_speed(self, v, want):
    pf = PoseFeedback()
    _run(pf, 5.0, v=v)
    assert pf.push_share == pytest.approx(want)

  def test_always_moves_with_the_sensor_share(self):
    rng = random.Random(11)
    pf = PoseFeedback()
    last = pf.push_share
    for _ in range(20000):
      v = rng.choice([rng.uniform(15, 40), HWY, 33.0])
      active = rng.random() > 0.01
      pf.update(active, v, rng.uniform(-0.003, 0.003), rng.uniform(-0.2, 0.2), rng.random() > 0.02, rng.random() < 0.05)
      share = pf.push_share
      assert share == pytest.approx(1.0 - pf.weight / rpf.MOTION_MAX * (1.0 - rpf.PUSH_SHARE))
      assert rpf.PUSH_SHARE - 1e-12 <= share <= 1.0
      if active:                                                      # steering off: 48cb508 at once, nothing to step
        assert abs(share - last) <= (1.0 - rpf.PUSH_SHARE) * TICK / rpf.LC_TAU + 1e-12   # never a step
      else:
        assert share == 1.0
      last = share

  def test_lane_change_walks_back_to_48cb508_and_returns(self):
    pf = PoseFeedback()
    _run(pf, 5.0)
    _run(pf, rpf.LC_TAU / 2, lc=True)
    assert pf.push_share == pytest.approx(1.0 - 0.5 * (1.0 - rpf.PUSH_SHARE))
    _run(pf, rpf.LC_TAU / 2, lc=True)
    assert pf.push_share == 1.0
    _run(pf, rpf.LC_TAU)
    assert pf.push_share == pytest.approx(rpf.PUSH_SHARE)

  @pytest.mark.parametrize("bad", [dict(ok=False), dict(yaw=float("nan"))])
  def test_bad_motion_sensor_walks_the_push_back_too(self, bad):
    pf = PoseFeedback()
    _run(pf, 5.0)
    assert _run(pf, TICK, **bad) == 0.0                               # the sensor part at once
    assert pf.push_share == pytest.approx(rpf.PUSH_SHARE + (1.0 - rpf.PUSH_SHARE) * TICK / rpf.LC_TAU)
    _run(pf, rpf.LC_TAU - TICK, **bad)
    assert pf.push_share == 1.0                                       # 48cb508 within LC_TAU: no softer push without the sensor
    _run(pf, rpf.REENTRY_S + rpf.LC_TAU - TICK)
    assert pf.push_share == pytest.approx(rpf.PUSH_SHARE)

  @pytest.mark.parametrize("kw", [dict(active=False), dict(v=float("nan")), dict(v=0.5)])
  def test_off_is_48cb508_at_once(self, kw):
    pf = PoseFeedback()
    _run(pf, 5.0)
    _run(pf, TICK, **kw)
    assert pf.push_share == 1.0

  def test_easing_out_from_70_to_78_mph_has_no_jump(self):
    pf = PoseFeedback()
    _run(pf, 5.0, v=30.0)
    last = pf.push_share
    for k in range(400):
      pf.update(True, 30.0 + 6.0 * k / 400, 0.0, 0.0, True, False)
      assert abs(pf.push_share - last) <= (1.0 - rpf.PUSH_SHARE) * TICK / rpf.LC_TAU + 1e-12
      last = pf.push_share
    assert pf.push_share == 1.0


def _pattern(pf, seconds, bad_ticks, good_ticks, v=28.0, start=0):
  """livePose good and bad in a repeating pattern (Codex #89), yaw held per 20 Hz sample, wheel straight; per tick
  (good, change, weight, push share)."""
  out = []
  for k in range(start, start + int(round(seconds / TICK))):
    good = (k % (bad_ticks + good_ticks)) >= bad_ticks
    yaw = 0.01 * math.sin((k // 5) * 0.7)                             # a new sample every 5 ticks
    out.append((good, pf.update(True, v, 0.0, yaw, good, False), pf.weight, pf.push_share))
  return out


PATTERNS = [(5, 5), (1, 1), (2, 8), (9, 1), (1, 30), (1, 99), (20, 60)]


class TestFlickeringPose:
  @pytest.mark.parametrize("bad,good", PATTERNS)
  def test_warm_flicker_is_48cb508_within_lc_tau_and_stays(self, bad, good):
    pf = PoseFeedback()
    _run(pf, 5.0, v=28.0)
    assert pf.weight == rpf.MOTION_MAX and pf.push_share == pytest.approx(rpf.PUSH_SHARE)
    rows = _pattern(pf, 10.0, bad, good)
    settle = int(round(rpf.LC_TAU / TICK))
    for (_, c0, _, s0), (_, c1, _, s1) in zip(rows, rows[1:settle + 1]):   # walking out: no steps
      assert abs(c1 - c0) <= rpf.MAX_SHIFT / 28.0 ** 2 * (TICK / rpf.HELD_TAU + TICK / rpf.LC_TAU) + 1e-15
      assert abs(s1 - s0) <= (1.0 - rpf.PUSH_SHARE) * TICK / rpf.LC_TAU + 1e-12
    for g, change, w, share in rows[settle:]:
      assert w == 0.0 and share == 1.0 and change == 0.0              # wheel reading and 48cb508's push, every tick

  @pytest.mark.parametrize("bad,good", PATTERNS)
  def test_cold_flicker_never_softens(self, bad, good):
    pf = PoseFeedback()
    for g, change, w, share in _pattern(pf, 10.0, bad, good):
      assert w == 0.0 and share == 1.0 and change == 0.0

  @pytest.mark.parametrize("bad,good", PATTERNS)
  def test_recovers_after_sustained_good_data(self, bad, good):
    pf = PoseFeedback()
    _run(pf, 5.0, v=28.0)
    _pattern(pf, 3.0, bad, good)
    _run(pf, TICK, v=28.0, ok=False)                                  # the last fault
    _run(pf, rpf.REENTRY_S - TICK, v=28.0)
    assert pf.weight == 0.0 and pf.push_share == 1.0
    _run(pf, rpf.LC_TAU, v=28.0)
    assert pf.weight == rpf.MOTION_MAX and pf.push_share == pytest.approx(rpf.PUSH_SHARE)

  def test_random_faults_soft_push_only_with_the_sensor_ready_or_walking_out(self):
    rng = random.Random(89)
    pf = PoseFeedback()
    since_bad, good_run = 10_000, 0
    last = 0.0
    for k in range(60_000):
      good = rng.random() > (0.3 if (k // 3000) % 2 else 0.002)       # stretches of heavy and light flicker
      lc = rng.random() < 0.002
      v = 28.0 + 4.0 * math.sin(k / 3000)
      change = pf.update(True, v, 0.0, 0.01 * math.sin(k / 37), good, lc)
      if (good_run + 1 if good else 0) < rpf.REENTRY_S / TICK:        # waiting after a fault: only the held part, fading
        assert abs(change - last) <= rpf.MAX_SHIFT / v ** 2 * (TICK / rpf.HELD_TAU + TICK / rpf.LC_TAU) * 1.01 + 1e-12
      last = change
      since_bad = 0 if not good else since_bad + 1
      good_run = good_run + 1 if good else 0
      if pf.push_share < 1.0:
        assert good_run >= rpf.REENTRY_S / TICK or since_bad < rpf.LC_TAU / TICK + 1e-9
      assert abs(pf.shift) <= pf.weight * rpf.MAX_SHIFT + 1e-9

  def test_steady_pose_after_reentry_follows_the_sensor_again(self):
    pf = PoseFeedback()
    _run(pf, 5.0)
    _pattern(pf, 2.0, 5, 5, v=HWY)
    _run(pf, 15.0)                                                    # the slow part settles again (SLOW_TAU)
    step = 0.2 / HWY ** 2
    assert _run(pf, 0.1, yaw=step * HWY) == pytest.approx(rpf.MOTION_MAX * step, rel=0.05)


class TestStamps:
  """Coming back after a fault by livePose's own send times too (Codex #91): a backlog run through quickly, or copies
  of one message, must not count as 1 s of good data."""
  @staticmethod
  def _feed(pf, seconds, every_ns, start_ns, v=HWY, ok=True):
    ns = start_ns
    for k in range(int(round(seconds / TICK))):
      if k % 5 == 0:
        ns = ns + every_ns
      pf.update(True, v, 0.0, 0.0, ok, False, ns)
    return ns

  def test_normal_20_hz_comes_back_after_1_s(self):
    pf = PoseFeedback()
    ns = self._feed(pf, rpf.REENTRY_S - TICK, 50_000_000, 1_000_000_000)
    assert pf.weight == 0.0
    self._feed(pf, rpf.LC_TAU + 0.06, 50_000_000, ns)
    assert pf.weight == rpf.MOTION_MAX

  def test_one_message_repeated_never_counts(self):
    pf = PoseFeedback()
    for _ in range(1000):
      pf.update(True, HWY, 0.0, 0.0, True, False, 5_000_000_000)
    assert pf.weight == 0.0 and pf.push_share == 1.0 and pf.samples == 1

  def test_a_backlog_spanning_half_a_second_does_not_count_as_1_s(self):
    pf = PoseFeedback()
    ns = 1_000_000_000
    for k in range(300):                                              # 3 s of cycles, but the stamps cover 0.5 s
      if k % 5 == 0 and k < 100:
        ns += 25_000_000
      pf.update(True, HWY, 0.0, 0.0, True, False, ns)
    assert pf.weight == 0.0

  def test_fewer_than_five_messages_in_the_second_do_not_count(self):
    pf = PoseFeedback()
    stamps = [1_000_000_000 + i * 334_000_000 for i in range(5)]      # 4 messages span 1.0 s, the 5th 1.34 s
    for k in range(200):
      pf.update(True, HWY, 0.0, 0.0, True, False, stamps[min(k // 34, 3)])
    assert pf.samples == 4 and pf.weight == 0.0
    pf.update(True, HWY, 0.0, 0.0, True, False, stamps[4])
    assert pf.samples == 5 and pf.weight > 0.0

  @pytest.mark.parametrize("bad", [0, -5, None, "x"])
  def test_a_missing_or_bad_stamp_is_a_fault(self, bad):
    pf = PoseFeedback()
    ns = self._feed(pf, 5.0, 50_000_000, 1_000_000_000)
    assert pf.weight == rpf.MOTION_MAX
    if bad is None:
      return                                                          # None means no stamps given at all: cycles only
    pf.update(True, HWY, 0.0, 0.0, True, False, bad)
    assert pf.good_ticks == 0 and pf.samples == 0 and pf.weight < rpf.MOTION_MAX

  def test_a_stamp_going_backwards_is_a_fault(self):
    pf = PoseFeedback()
    ns = self._feed(pf, 5.0, 50_000_000, 1_000_000_000)
    pf.update(True, HWY, 0.0, 0.0, True, False, ns - 100_000_000)
    assert pf.good_ticks == 0 and pf.weight < rpf.MOTION_MAX
    self._feed(pf, rpf.REENTRY_S - 0.1, 50_000_000, ns)
    assert pf.weight == 0.0


class TestElapsedTime:
  """The last good part ends HELD_TAU after the last cycle that used the sensor on controlsd's clock as well as by
  cycles, so a late or irregular loop cannot keep a stale part longer (Codex #93)."""
  @staticmethod
  def _warm(pf, until_s, yaw=0.0):
    """100 Hz, livePose at 20 Hz, the clock from 0.01 s; then a quick turn so a real part is in use."""
    t, ns, k = 0.0, 1_000_000_000, 0
    while t < until_s - 1e-9:
      t = round(t + TICK, 6)
      if k % 5 == 0:
        ns += 50_000_000
      pf.update(True, HWY, 0.0, yaw if t > until_s - 0.3 else 0.0, True, False, ns, t)
      k += 1
    return t, ns

  def test_codex_93_delayed_loop(self):
    pf = PoseFeedback()
    t, ns = self._warm(pf, 3.0, yaw=3.0 / HWY)                        # held at the cap, +0.5 m/s^2
    assert pf.weight == rpf.MOTION_MAX and pf.shift == pytest.approx(rpf.MAX_SHIFT, rel=1e-6)
    assert pf.update(True, HWY, -0.2 / HWY ** 2, 3.0 / HWY, False, False, ns, 3.210) == 0.0   # first late cycle: 210 ms
    assert pf.shift == 0.0
    assert pf.update(True, HWY, -0.2 / HWY ** 2, 3.0 / HWY, False, False, ns, 3.370) == 0.0
    assert pf.shift == 0.0

  @pytest.mark.parametrize("late_ms, part", [(10, 0.9), (30, 0.7), (50, 0.5), (90, 0.1), (100, 0.0), (160, 0.0)])
  def test_first_fault_cycle_after_a_gap(self, late_ms, part):
    pf = PoseFeedback()
    self._warm(pf, 3.0, yaw=3.0 / HWY)
    w = pf.weight - TICK / rpf.LC_TAU
    pf.update(True, HWY, 0.0, 3.0 / HWY, False, False, None, 3.0 + late_ms / 1000)
    assert pf.shift == pytest.approx(w * rpf.MAX_SHIFT * part, abs=1e-9)

  def test_nominal_cadence_is_the_same_as_cycles_only(self):
    a, b = PoseFeedback(), PoseFeedback()
    self._warm(a, 3.0, yaw=3.0 / HWY)
    _run(b, 3.0 - 0.3); _run(b, 0.3, yaw=3.0 / HWY)
    t = 3.0
    for k in range(60):
      t = round(t + TICK, 6)
      ca = a.update(True, HWY, 0.0, 3.0 / HWY, False, False, None, t)
      cb = b.update(True, HWY, 0.0, 3.0 / HWY, False, False)
      assert ca == pytest.approx(cb, abs=1e-12)

  def test_irregular_cycles_never_keep_a_part_past_held_tau(self):
    rng = random.Random(93)
    pf = PoseFeedback()
    t, ns, used = 0.0, 1_000_000_000, None
    for k in range(40_000):
      t = round(t + rng.choice([0.005, 0.01, 0.01, 0.01, 0.02, 0.04, 0.06, 0.16]), 6)
      if rng.random() < 0.5:
        ns += 50_000_000
      good = rng.random() > (0.2 if (k // 2000) % 2 else 0.002)
      v = 28.0 + 4.0 * math.sin(k / 2000)
      yaw = 0.3 * math.sin(k / 23) / v
      pf.update(True, v, 0.0, yaw, good, False, ns, t)
      if pf.fade_ticks == 0:
        used = t
      elif used is not None:
        left = max(1.0 - (t - used) / rpf.HELD_TAU, 0.0)
        assert abs(pf.shift) <= pf.weight * rpf.MAX_SHIFT * left + 1e-9
        if t - used >= rpf.HELD_TAU - 1e-9:
          assert pf.shift == 0.0

  def test_a_clock_that_stops_coming_is_a_fault_not_cycles_only(self):
    pf = PoseFeedback()
    t, ns = self._warm(pf, 3.0, yaw=3.0 / HWY)
    pf.update(True, HWY, 0.0, 3.0 / HWY, True, False, ns + 50_000_000, None)
    assert pf.good_ticks == 0 and pf.shift == 0.0 and pf.weight < rpf.MOTION_MAX

  def test_no_clock_from_the_start_runs_on_cycles(self):
    pf = PoseFeedback()
    _run(pf, 5.0)
    assert pf.weight == rpf.MOTION_MAX and pf.call_s is None

  def test_the_part_ends_held_tau_after_the_last_use_not_the_stamp(self):
    """Codex #95: a stamp repeated at 100 Hz stays usable until STALE_S (the age gate is controlsd's); the part then
    fades from the last cycle that used it, so it is gone by STALE_S + HELD_TAU after the stamp."""
    pf = PoseFeedback()
    t, ns = self._warm(pf, 3.0, yaw=3.0 / HWY)
    last_use = t
    while t < 3.0 + rpf.STALE_S - 1e-9:                                # the same stamp, still fresh by the age gate
      t = round(t + TICK, 6)
      pf.update(True, HWY, 0.0, 3.0 / HWY, True, False, ns, t)
      last_use = t
    while t < 3.0 + rpf.STALE_S + rpf.HELD_TAU + 0.05:                 # older than STALE_S: controlsd says bad
      t = round(t + TICK, 6)
      pf.update(True, HWY, 0.0, 3.0 / HWY, False, False, ns, t)
      if t - last_use >= rpf.HELD_TAU - 1e-9:
        assert pf.shift == 0.0
    assert last_use - 3.0 == pytest.approx(rpf.STALE_S, abs=TICK)

  @pytest.mark.parametrize("bad", [2.9, float("nan"), float("inf"), "x"])
  def test_a_clock_going_backwards_or_bad_is_a_fault(self, bad):
    pf = PoseFeedback()
    t, ns = self._warm(pf, 3.0, yaw=3.0 / HWY)
    pf.update(True, HWY, 0.0, 3.0 / HWY, True, False, ns + 50_000_000, bad)
    assert pf.good_ticks == 0 and pf.shift == 0.0 and pf.weight < rpf.MOTION_MAX

  def test_recovery_under_irregular_cycles_never_steps(self):
    rng = random.Random(7)
    pf = PoseFeedback()
    t, ns = self._warm(pf, 3.0)
    pf.update(True, HWY, 0.0, 0.0, False, False, ns, round(t + TICK, 6))   # a fault
    t = round(t + TICK, 6)
    first_ns, w_last, share_last = None, pf.weight, pf.push_share
    for k in range(600):
      t = round(t + rng.choice([0.005, 0.01, 0.03, 0.07]), 6)
      ns += 25_000_000                                                 # livePose keeps coming
      first_ns = first_ns or ns
      pf.update(True, HWY, 0.0, 0.0, True, False, ns, t)
      assert abs(pf.weight - w_last) <= TICK / rpf.LC_TAU + 1e-12      # per cycle, however late
      assert abs(pf.push_share - share_last) <= (1.0 - rpf.PUSH_SHARE) * TICK / rpf.LC_TAU + 1e-12
      if ns - first_ns < rpf.REENTRY_S * 1e9 and w_last == 0.0:
        assert pf.weight == 0.0                                        # not back before 1 s of livePose stamps
      w_last, share_last = pf.weight, pf.push_share
    assert pf.weight == rpf.MOTION_MAX


def _car(name):
  from openpilot.selfdrive.controls.lib.tests.test_rampilot_bend_strength import _car as car
  return car(name)


@pytest.fixture
def pair():
  """The real controller for the Ram 1500 twice, both stock to start with."""
  from cereal import car, log
  from opendbc.car.vehicle_model import VehicleModel
  from openpilot.selfdrive.controls.lib.latcontrol_torque import LatControlTorque
  CP, CP_SP, CI = _car("RAM_1500_5TH_GEN")
  a = LatControlTorque(CP.as_reader(), CP_SP.as_reader(), CI)
  b = LatControlTorque(CP.as_reader(), CP_SP.as_reader(), CI)
  return a, b, VehicleModel(CP), log.LiveParametersData.new_message(), car.CarState.new_message()


def _step(lac, VM, params, CS, v, want, have):
  CS.vEgo = v
  CS.steeringAngleDeg = math.degrees(VM.get_steer_from_curvature(-have / v ** 2, v, 0.0))
  torque, _, log = lac.update(True, CS, VM, params, False, want / v ** 2, None, False)
  return -torque, log


class TestController:
  def test_stock_by_default(self, pair):
    assert (pair[0].rampilot_curvature_shift, pair[0].rampilot_push_share) == (0.0, 1.0)

  def test_defaults_are_stock_to_the_last_bit(self, pair):
    a, b, VM, params, CS = pair
    b.rampilot_curvature_shift, b.rampilot_push_share = 0.0, 1.0
    rng = random.Random(5)
    for _ in range(300):
      want, have = rng.uniform(-1, 1), rng.uniform(-1, 1)
      ta, la = _step(a, VM, params, CS, HWY, want, have)
      tb, lb = _step(b, VM, params, CS, HWY, want, have)
      assert (ta, la.p, la.i, la.error) == (tb, lb.p, lb.i, lb.error)

  @pytest.mark.parametrize("shift", [0.15, -0.3])
  def test_shift_works_like_the_truck_turning_that_much_more(self, pair, shift):
    a, b, VM, params, CS = pair
    b.rampilot_curvature_shift = shift / HWY ** 2
    ta, la = _step(a, VM, params, CS, HWY, 0.4, 0.1 + shift)       # stock, the wheel reading moved
    tb, lb = _step(b, VM, params, CS, HWY, 0.4, 0.1)               # wheel reading still, the sensor says it moved
    assert tb == pytest.approx(ta, abs=1e-5)
    assert (lb.p, lb.i, lb.f) == pytest.approx((la.p, la.i, la.f), abs=1e-5)
    assert lb.actualLateralAccel == pytest.approx(0.1, abs=1e-4)    # the log keeps the wheel reading (hand-off, reviewer)
    assert la.actualLateralAccel == pytest.approx(0.1 + shift, abs=1e-4)

  def test_push_share_scales_proportional_and_integral_only(self, pair):
    a, b, VM, params, CS = pair
    b.rampilot_push_share = 0.78
    for _ in range(50):
      ta, la = _step(a, VM, params, CS, HWY, 0.5, 0.1)
      tb, lb = _step(b, VM, params, CS, HWY, 0.5, 0.1)
    assert lb.p == pytest.approx(0.78 * la.p, rel=1e-5)
    assert lb.i == pytest.approx(0.78 * la.i, rel=1e-5)
    assert (lb.f, lb.error) == (la.f, la.error)                     # feed-forward and logged error as stock

  def test_hand_back_has_no_jump_in_torque_or_integral(self, pair):
    a, b, VM, params, CS = pair
    pf = PoseFeedback()
    for _ in range(500):                                              # settled on the motion sensor, steady error
      b.rampilot_curvature_shift = pf.update(True, HWY, 0.1 / HWY ** 2, 0.1 / HWY, True, False)
      tb, lb = _step(b, VM, params, CS, HWY, 0.3, 0.1)
    last_t, last_i = tb, lb.i
    for k in range(100):                                              # the sensor goes bad: the wheel reading at once
      b.rampilot_curvature_shift = pf.update(True, HWY, 0.1 / HWY ** 2, 0.1 / HWY, False, False)
      tb, lb = _step(b, VM, params, CS, HWY, 0.3, 0.1)
      assert abs(tb - last_t) < 0.01 and abs(lb.i - last_i) < 0.01
      last_t, last_i = tb, lb.i
    assert (b.rampilot_curvature_shift, b.rampilot_push_share) == (0.0, 1.0)

  def test_sensor_drop_is_no_bigger_than_the_same_jump_in_the_wheel_reading(self, pair):
    a, b, VM, params, CS = pair
    pf = PoseFeedback()
    for _ in range(500):                                              # settled on the motion sensor, steady error
      b.rampilot_curvature_shift = pf.update(True, HWY, 0.1 / HWY ** 2, 0.1 / HWY, True, False)
      b.rampilot_push_share = pf.push_share
      _step(b, VM, params, CS, HWY, 0.3, 0.1)
    for _ in range(30):                                               # a quick turn the wheel has not shown: shift ~0.2
      b.rampilot_curvature_shift = pf.update(True, HWY, 0.1 / HWY ** 2, 0.3 / HWY, True, False)
      b.rampilot_push_share = pf.push_share
      tb0, _ = _step(b, VM, params, CS, HWY, 0.3, 0.1)
    shift = pf.shift
    assert shift > 0.15
    b.rampilot_curvature_shift = pf.update(True, HWY, 0.1 / HWY ** 2, 0.3 / HWY, False, False)   # the sensor goes bad
    b.rampilot_push_share = pf.push_share
    tb1, _ = _step(b, VM, params, CS, HWY, 0.3, 0.1)
    for _ in range(500):                                              # stock: settled, then the wheel reading jumps by the same
      ta0, _ = _step(a, VM, params, CS, HWY, 0.3, 0.1 + shift)
    ta1, _ = _step(a, VM, params, CS, HWY, 0.3, 0.1)
    assert abs(ta1 - ta0) > 0.05                                      # the same jump in the wheel reading: a step
    assert abs(tb1 - tb0) < 0.015                                     # the sensor's part fades over HELD_TAU
    last = tb1
    for _ in range(20):                                               # and the rest of the way, never a step
      b.rampilot_curvature_shift = pf.update(True, HWY, 0.1 / HWY ** 2, 0.3 / HWY, False, False)
      b.rampilot_push_share = pf.push_share
      tb, _ = _step(b, VM, params, CS, HWY, 0.3, 0.1)
      assert abs(tb - last) < 0.015
      last = tb
    assert b.rampilot_curvature_shift == 0.0

  def test_driver_takeover_during_the_fallback(self, pair):
    a, b, VM, params, CS = pair
    pf = PoseFeedback()
    for _ in range(500):
      b.rampilot_curvature_shift = pf.update(True, HWY, 0.0, 0.0, True, False)
      b.rampilot_push_share = pf.push_share
      _step(b, VM, params, CS, HWY, 0.0, 0.0)
    for _ in range(30):                                               # a quick turn one way in the sensor: shift at the cap
      b.rampilot_curvature_shift = pf.update(True, HWY, 0.0, 3.0 / HWY, True, False)
      b.rampilot_push_share = pf.push_share
      _step(b, VM, params, CS, HWY, 0.0, 0.0)
    assert pf.shift > 0.4
    CS.steeringPressed = True                                         # the driver turns the other way as livePose goes bad
    for k in range(1, 60):
      b.rampilot_curvature_shift = pf.update(True, HWY, -0.3 / HWY ** 2, 3.0 / HWY, False, False)
      b.rampilot_push_share = pf.push_share
      a.rampilot_push_share = pf.push_share                           # same push, no sensor part
      tb, _ = _step(b, VM, params, CS, HWY, 0.0, -0.3)
      ta, _ = _step(a, VM, params, CS, HWY, 0.0, -0.3)
      if k * TICK >= rpf.HELD_TAU - 1e-9:
        assert b.rampilot_curvature_shift == 0.0
        assert math.copysign(1.0, tb) == math.copysign(1.0, ta)        # pushing the way the wheel reading says
    CS.steeringPressed = False

  @pytest.mark.parametrize("cause", ["lane change", "bad pose", "interrupted lane change"])
  def test_push_walks_back_with_a_carried_integral_and_no_jump(self, pair, cause):
    a, b, VM, params, CS = pair
    pf = PoseFeedback()
    for _ in range(600):                                              # soft push, integral built on a steady error
      b.rampilot_curvature_shift = pf.update(True, HWY, 0.1 / HWY ** 2, 0.1 / HWY, True, False)
      b.rampilot_push_share = pf.push_share
      tb, lb = _step(b, VM, params, CS, HWY, 0.3, 0.1)
    assert pf.push_share == pytest.approx(rpf.PUSH_SHARE) and abs(lb.i) > 0.01
    last_t, last_i, shares = tb, lb.i, []
    for k in range(200):
      lc = cause == "lane change" or (cause == "interrupted lane change" and k < 20)
      ok = cause != "bad pose"
      b.rampilot_curvature_shift = pf.update(True, HWY, 0.1 / HWY ** 2, 0.1 / HWY, ok, lc)
      b.rampilot_push_share = pf.push_share
      tb, lb = _step(b, VM, params, CS, HWY, 0.3, 0.1)
      assert abs(tb - last_t) < 0.005 and abs(lb.i - last_i) < 0.005
      last_t, last_i = tb, lb.i
      shares.append(pf.push_share)
    assert max(abs(x - y) for x, y in zip(shares, shares[1:])) <= (1.0 - rpf.PUSH_SHARE) * TICK / rpf.LC_TAU + 1e-12
    if cause == "interrupted lane change":
      assert shares[-1] == pytest.approx(rpf.PUSH_SHARE)              # back to the soft push once it ends, no wait
    else:
      assert shares[-1] == 1.0

  def test_with_the_soft_push_back(self, pair):
    a, b, VM, params, CS = pair
    a.rampilot_soft = b.rampilot_soft = True
    b.rampilot_push_share = 0.78
    _, la = _step(a, VM, params, CS, HWY, 0.2, 0.0)
    _, lb = _step(b, VM, params, CS, HWY, 0.2, 0.0)
    assert lb.p == pytest.approx(0.78 * la.p, rel=1e-5)             # 0.78 on top of the soft half

  def test_ignored_with_nnlc(self):
    body = (ROOT / "selfdrive/controls/lib/latcontrol_torque.py").read_text(encoding="utf-8")
    assert "rampilot_on = not self.extension._nnlc_enabled" in body
    assert "if rampilot_on and self.rampilot_curvature_shift else actual_curvature" in body
    assert "if rampilot_on and self.rampilot_push_share != 1.0 else pid_log.error" in body

  @pytest.mark.parametrize("want", [6.0, -6.0])
  def test_full_torque_limit_and_warning_unchanged(self, pair, want):
    a, b, VM, params, CS = pair
    b.rampilot_curvature_shift, b.rampilot_push_share = 0.3 / HWY ** 2, 0.78
    for _ in range(400):
      tb, _ = _step(b, VM, params, CS, HWY, want, 0.0)
    assert abs(tb) == pytest.approx(b.steer_max) and abs(tb) <= b.steer_max + 1e-9
    assert b.sat_count > 0.0

  def test_inactive_is_zero(self, pair):
    a, b, VM, params, CS = pair
    b.rampilot_curvature_shift, b.rampilot_push_share = 0.3 / HWY ** 2, 0.78
    torque, _, log = b.update(False, CS, VM, params, False, 0.001, None, False)
    assert torque == 0.0 and not log.active


def _controls(monkeypatch, name="RAM_1500_5TH_GEN"):
  from openpilot.selfdrive.controls.lib.tests.test_rampilot_bend_strength import _controls as controls
  return controls(monkeypatch, name)


def _good_pose(c, yaw):
  """livePose as it comes on the truck at speed: every flag good, calibrated, fresh. The calibrated pose is built
  directly (the camera calibration math is compiled code, missing on the PC)."""
  import numpy as np
  from openpilot.selfdrive.locationd.helpers import Measurement, Pose
  lp = c.sm["livePose"]
  lp.inputsOK = lp.sensorsOK = lp.posenetOK = True
  lp.angularVelocityDevice.valid = True
  c.pose_calibrator.calib_valid = True
  still = Measurement(np.zeros(3), np.zeros(3))
  c.calibrated_pose = Pose(still, still, still, Measurement(np.array([0.0, 0.0, yaw]), np.zeros(3)))
  c.pose_age = 0.0


def _hold(c, seconds, lat_accel=0.0, v=HWY, lc=None):
  from cereal import log
  cc = lac_log = None
  lm = c.sm.logMonoTime
  for k in range(int(seconds * 100)):
    if k % 5 == 0:                                                    # livePose arrives 20 times a second
      lm["livePose"] = max(lm.get("livePose", 0), 1_000_000_000) + 50_000_000
    c.sm["carState"].vEgo = v
    c.sm["carState"].steeringAngleDeg = 0.0
    c.sm["modelV2"].action.desiredCurvature = lat_accel / v ** 2
    c.sm["modelV2"].meta.laneChangeState = lc if lc is not None else log.LaneChangeState.off
    cc, lac_log = c.state_control()
  return cc, lac_log


class TestRunsInControlsd:
  def test_on_for_the_ram_1500(self, monkeypatch):
    c = _controls(monkeypatch)
    assert isinstance(c.pose_feedback, PoseFeedback)
    assert c.pose_age == math.inf

  @pytest.mark.parametrize("name", ["RAM_HD_5TH_GEN", "TOYOTA_RAV4", "HONDA_CIVIC"])
  def test_off_for_every_other_car(self, monkeypatch, name):
    c = _controls(monkeypatch, name)
    assert c.pose_feedback is None
    _hold(c, 0.5, 0.2)
    assert getattr(c.LaC, "rampilot_curvature_shift", 0.0) == 0.0 and getattr(c.LaC, "rampilot_push_share", 1.0) == 1.0

  def test_without_a_good_pose_it_is_48cb508(self, monkeypatch):
    c = _controls(monkeypatch)
    _hold(c, 1.0, 0.2)
    assert (c.LaC.rampilot_curvature_shift, c.LaC.rampilot_push_share) == (0.0, 1.0)

  @pytest.mark.parametrize("v,want", [(HWY, 0.78), (31.0, 0.78), (33.1, 0.89), (36.0, 1.0)])
  def test_push_back_with_a_good_pose(self, monkeypatch, v, want):
    c = _controls(monkeypatch)
    _good_pose(c, 0.0)
    _hold(c, 4.0, 0.2, v=v)
    assert c.LaC.rampilot_push_share == pytest.approx(want)
    assert c.LaC.rampilot_push_share == c.pose_feedback.push_share

  def test_update_ages_the_pose_from_the_messages_times(self, monkeypatch):
    c = _controls(monkeypatch)
    import openpilot.selfdrive.controls.controlsd as cd
    c.sm.update = lambda *a: None
    monkeypatch.setattr(cd.time, "monotonic", lambda: 10.0)
    c.sm.recv_time = {"livePose": 9.99}
    c.sm.logMonoTime = {"selfdriveState": 10_000_000_000, "carState": 9_990_000_000, "livePose": 9_700_000_000}
    c.update()
    assert c.pose_age == pytest.approx(0.3)
    c.sm.logMonoTime["livePose"] = 9_950_000_000
    c.update()
    assert c.pose_age == pytest.approx(0.05)
    c.sm.logMonoTime["livePose"] = 0
    c.update()
    assert c.pose_age == math.inf

  def test_update_catches_a_pose_that_stopped_arriving_with_everything_else(self, monkeypatch):
    import openpilot.selfdrive.controls.controlsd as cd
    c = _controls(monkeypatch)
    c.sm.update = lambda *a: None
    c.sm.logMonoTime = {"selfdriveState": 10_000_000_000, "carState": 10_000_000_000, "livePose": 9_990_000_000}
    c.sm.recv_time = {"livePose": 9.0}
    monkeypatch.setattr(cd.time, "monotonic", lambda: 10.0)           # the stamps look fresh, but it last arrived 1 s ago
    c.update()
    assert c.pose_age == pytest.approx(1.0)
    c.sm.logMonoTime["livePose"] = 11_000_000_000                     # stamped 1 s ahead of the other inputs
    c.sm.recv_time["livePose"] = 10.0
    c.update()
    assert c.pose_age == math.inf

  def test_update_catches_a_backlog_that_arrives_all_at_once(self, monkeypatch):
    import openpilot.selfdrive.controls.controlsd as cd
    c = _controls(monkeypatch)
    c.sm.update = lambda *a: None
    c.sm.logMonoTime = {"selfdriveState": 9_000_000_000, "carState": 9_000_000_000, "livePose": 9_000_000_000}
    c.sm.recv_time = {"livePose": 10.0}                                 # every message 1 s old, all just received
    monkeypatch.setattr(cd.time, "monotonic", lambda: 10.0)
    c.update()
    assert c.pose_age == pytest.approx(1.0)
    assert not rpf.pose_usable(c.pose_age, True, True, True, True, True, True)

  @pytest.mark.parametrize("mono", [5.0, 1000.0])
  def test_update_off_when_this_clock_disagrees_with_the_stamps(self, monkeypatch, mono):
    import openpilot.selfdrive.controls.controlsd as cd                # e.g. a replay of an old drive: never used
    c = _controls(monkeypatch)
    c.sm.update = lambda *a: None
    c.sm.logMonoTime = {"selfdriveState": 10_000_000_000, "carState": 10_000_000_000, "livePose": 9_990_000_000}
    c.sm.recv_time = {"livePose": mono}
    monkeypatch.setattr(cd.time, "monotonic", lambda: mono)
    c.update()
    assert c.pose_age > rpf.STALE_S

  def test_stock_share_at_city_speed(self, monkeypatch):
    c = _controls(monkeypatch)
    _good_pose(c, 0.0)
    _hold(c, 1.0, 0.2, v=12.0)
    assert (c.LaC.rampilot_curvature_shift, c.LaC.rampilot_push_share) == (0.0, 1.0)

  def test_quick_turn_from_the_motion_sensor_in_the_real_loop(self, monkeypatch):
    c = _controls(monkeypatch)
    _good_pose(c, 0.0)
    _hold(c, 4.0)
    _good_pose(c, 0.2 / HWY)                                         # the truck turns 0.2 m/s^2; the wheel reading has not moved
    _, lac_log = _hold(c, 0.1)
    assert c.LaC.rampilot_curvature_shift * HWY ** 2 == pytest.approx(0.2 * rpf.MOTION_MAX, rel=0.1)
    assert lac_log.actualLateralAccel == pytest.approx(0.0, abs=1e-6)

  def test_lane_change_hands_back_to_the_wheel_reading(self, monkeypatch):
    from cereal import log
    c = _controls(monkeypatch)
    _good_pose(c, 0.0)
    _hold(c, 4.0)
    _good_pose(c, 0.2 / HWY)
    _hold(c, 3.0, lc=log.LaneChangeState.laneChangeStarting)
    assert abs(c.LaC.rampilot_curvature_shift) * HWY ** 2 < 0.01
    assert c.LaC.rampilot_push_share == 1.0

  def test_late_pose_drops_to_the_wheel_reading(self, monkeypatch):
    c = _controls(monkeypatch)
    _good_pose(c, 0.0)
    _hold(c, 4.0)
    _good_pose(c, 0.2 / HWY)
    c.pose_age = rpf.STALE_S + 0.01
    _hold(c, 0.01)
    assert c.LaC.rampilot_curvature_shift == 0.0
    assert rpf.PUSH_SHARE < c.LaC.rampilot_push_share < 1.0           # walking back, not a step

  def test_a_late_cycle_ends_the_part_by_controlsds_clock(self, monkeypatch):
    c = _controls(monkeypatch)
    _good_pose(c, 0.0)
    c.pose_mono = 100.0
    for _ in range(400):
      c.pose_mono = round(c.pose_mono + TICK, 6)
      _hold(c, 0.01)
    _good_pose(c, 3.0 / HWY)
    for _ in range(30):
      c.pose_mono = round(c.pose_mono + TICK, 6)
      _hold(c, 0.01)
    assert c.pose_feedback.shift > 0.4
    c.pose_age = rpf.STALE_S + 0.01                                   # livePose late, and the cycle 160 ms late
    c.pose_mono = round(c.pose_mono + 0.16, 6)
    _hold(c, 0.01)
    assert c.LaC.rampilot_curvature_shift == 0.0
    assert rpf.PUSH_SHARE < c.LaC.rampilot_push_share < 1.0           # the push still walks, one step a cycle

  def test_off_when_steering_is_off(self, monkeypatch):
    c = _controls(monkeypatch)
    _good_pose(c, 0.3 / HWY)
    c.sm["selfdriveState"].active = False
    _hold(c, 1.0, 0.2)
    assert (c.LaC.rampilot_curvature_shift, c.LaC.rampilot_push_share) == (0.0, 1.0)


class TestWiring:
  src = (ROOT / "selfdrive/controls/controlsd.py").read_text(encoding="utf-8").replace("\r\n", "\n")
  lac = (ROOT / "selfdrive/controls/lib/latcontrol_torque.py").read_text(encoding="utf-8").replace("\r\n", "\n")

  def test_built_once_for_the_ram_only(self):
    assert self.src.count("self.pose_feedback = rampilot_pose_feedback.PoseFeedback() if rampilot_pose_feedback.applies(self.CP) else None") == 1

  def test_age_from_the_messages_monotonic_times(self):
    body = self.src.split("  def update(self):")[1].split("  def state_control(self):")[0]
    assert "now_ns = max(self.sm.logMonoTime['selfdriveState'], self.sm.logMonoTime['carState'])" in body
    assert "self.pose_age = max(rampilot_pose_feedback.age_s(now_ns, self.sm.logMonoTime['livePose'])," in body
    assert "mono = time.monotonic()" in body
    assert "rampilot_pose_feedback.age_s(int(mono * 1e9), self.sm.logMonoTime['livePose'])," in body
    assert "rampilot_pose_feedback.received_age_s(mono, self.sm.recv_time['livePose']))" in body
    assert "self.pose_age += " not in self.src and "self.pose_age = 0.0" not in self.src

  def test_set_right_before_the_controller_runs(self):
    body = self.src.split("  def state_control(self):")[1]
    i = body.index("self.LaC.rampilot_curvature_shift = self.pose_feedback.update(")
    assert i < body.index("steer, steeringAngleDeg, lac_log = self.LaC.update(") < i + 600
    assert "pose_on = CC.latActive and not self.LaC.extension._nnlc_enabled" in body
    assert self.src.count("rampilot_push_share") == 1
    assert "in_lane_change,\n                                                                    self.sm.logMonoTime['livePose'], self.pose_mono)" in body
    assert self.src.count("self.pose_mono = mono\n") == 1 and "      mono = time.monotonic()" in self.src
    j = body.index("self.LaC.rampilot_push_share = self.pose_feedback.push_share if pose_on else 1.0")
    assert i < j < body.index("steer, steeringAngleDeg, lac_log = self.LaC.update(")

  def test_controller_logs_the_wheel_reading_and_works_from_the_measured_turn(self):
    assert "pid_log.actualLateralAccel = float(actual_lateral_accel)" in self.lac
    assert "measurement = measured_lateral_accel + low_speed_factor * measured_curvature" in self.lac
    assert "get_friction(desired_lateral_accel - measured_lateral_accel," in self.lac
    assert "soft_error = desired_lateral_accel - measured_lateral_accel" in self.lac        # soft push back sized on the measured turn,
    assert "p_share = rampilot_closing_share(rampilot_p_scale(soft_error, CS.vEgo), closing)" in self.lac  # gated by what it is closing
    assert "output_lataccel = self.pid.update(pid_error," in self.lac
