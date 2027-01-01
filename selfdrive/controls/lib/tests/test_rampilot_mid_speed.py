"""RamPilot mid speed: on straight road at about 45-55 mph none of 2346cfd's three changes (softer push back, 0.78 share,
motion-sensor reading), in bends and from about 65 mph all of them to the last bit. The rule, the three files it scales, and
the real controlsd.state_control on made-up messages (skipped where the compiled messaging library is missing)."""
import math
import random

import pytest

from openpilot.selfdrive.controls.lib import rampilot_mid_speed as rms
from openpilot.selfdrive.controls.lib import rampilot_pose_feedback as rpf
from openpilot.selfdrive.controls.lib import rampilot_soft_pushback as rsp
from openpilot.selfdrive.controls.lib.rampilot_mid_speed import MidSpeed

MID, HWY, TICK = 22.4, 30.0, rms.DT      # 50 and 67 mph


def _run(m, seconds, v=MID, want=0.0, have=0.0, active=True):
  out = None
  for _ in range(int(round(seconds / TICK))):
    out = m.update(active, v, want, have)
  return out


class TestRule:
  def test_settings(self):
    assert (rms.SPEED_V, rms.BEND_A, rms.HOLD_TAU, rms.SHARE_TAU, rms.DT) == ((24.6, 29.0), (0.35, 0.7), 1.0, 0.3, 0.01)
    assert rms.SPEED_V == rsp.HIGH_V and rms.DT == rpf.DT

  @pytest.mark.parametrize("v", [18.0, 20.0, 22.4, 24.6])
  def test_straight_road_below_55_mph_none_from_the_first_cycle(self, v):
    m = MidSpeed()
    assert m.update(True, v, 0.1, -0.1) == 0.0
    assert _run(m, 5.0, v, 0.3, -0.34) == 0.0

  @pytest.mark.parametrize("v", [29.0, 31.0, 40.0])
  def test_from_65_mph_all_to_the_last_bit_whatever_the_road(self, v):
    m, rng = MidSpeed(), random.Random(2)
    assert all(m.update(True, v, rng.uniform(-2, 2), rng.uniform(-2, 2)) == 1.0 for _ in range(3000))

  @pytest.mark.parametrize("want, have", [(0.7, 0.0), (-0.7, 0.0), (0.0, 0.9), (0.1, -1.5)])
  def test_a_bend_is_steered_by_2346cfd(self, want, have):
    m = MidSpeed()
    assert m.update(True, MID, want, have) == 1.0               # switched on in the bend: all of it at once
    m = MidSpeed()
    _run(m, 1.0)
    assert _run(m, 1.5, MID, want, have) > 0.99                 # driven into the bend

  def test_half_way(self):
    assert _run(MidSpeed(), 5.0, 26.8) == pytest.approx(0.5, abs=1e-6)
    assert _run(MidSpeed(), 5.0, MID, 0.525) == pytest.approx(0.5, abs=1e-6)

  @pytest.mark.parametrize("peak, period", [(1.2, 4.0), (2.0, 5.0), (1.5, 3.0)])
  def test_a_swing_through_straight_ahead_stays_a_bend(self, peak, period):
    m, low = MidSpeed(), 1.0
    for k in range(int(4 * period / TICK)):
      s = m.update(True, MID, peak * math.sin(2 * math.pi * k * TICK / period), 0.0)
      if k * TICK > period:
        low = min(low, s)
    assert low > 0.9

  def test_falls_back_on_straight_road(self):
    m = MidSpeed()
    _run(m, 3.0, MID, 1.0)
    assert _run(m, 1.0) < 0.45
    assert _run(m, 3.0) < 1e-3

  @pytest.mark.parametrize("kw", [dict(active=False), dict(v=math.nan), dict(want=math.inf), dict(have=math.nan), dict(want=None),
                                  dict(v="x")])
  def test_off_or_bad_numbers_are_2346cfd(self, kw):
    m = MidSpeed()
    _run(m, 2.0)
    assert _run(m, TICK, **kw) == 1.0 and m.turn is None

  def test_bounded_and_no_steps(self):
    m, rng, prev = MidSpeed(), random.Random(4), None
    v, a = MID, 0.0
    for _ in range(30000):
      v = min(max(v + rng.uniform(-0.04, 0.04), 17.0), 32.0)
      a = min(max(a + rng.uniform(-0.05, 0.05), -2.0), 2.0)     # up to 5 m/s^3, the request's own limit
      s = m.update(True, v, a, rng.uniform(-0.2, 0.2))
      assert 0.0 <= s <= 1.0
      assert prev is None or abs(s - prev) <= TICK / rms.SHARE_TAU
      prev = s


class TestWhatItScales:
  def test_all_of_it_is_the_truck_build_to_the_last_bit(self):
    rng = random.Random(1)
    for _ in range(3000):
      e, v = rng.uniform(-1.2, 1.2), rng.uniform(0, 42)
      assert rsp.p_scale(e, v, 1.0) == rsp.p_scale(e, v)
      assert rpf.push_share(v, 1.0) == rpf.push_share(v) == 1.0 - rpf._speed_share(v) * (1.0 - rpf.PUSH_SHARE)

  def test_none_of_it_is_stock_to_the_last_bit(self):
    rng, pf = random.Random(3), rpf.PoseFeedback()
    for _ in range(3000):
      e, v = rng.uniform(-1.2, 1.2), rng.uniform(1, 42)
      assert rsp.p_scale(e, v, 0.0) == rpf.push_share(v, 0.0) == 1.0
      assert pf.update(True, v, rng.uniform(-.002, .002), rng.uniform(-.1, .1), True, False, 0.0) == 0.0


def _controls(monkeypatch, name="RAM_1500_5TH_GEN"):
  from openpilot.selfdrive.controls.lib.tests.test_rampilot_bend_strength import _controls as controls
  return controls(monkeypatch, name)


def _two(monkeypatch, old):
  """The build, and next to it the truck build 2346cfd (old=False) or the 12/16-12/18 steering (old=True)."""
  c, d = _controls(monkeypatch), _controls(monkeypatch)
  if old:
    d.pose_feedback, d.LaC.rampilot_soft = None, False
  else:
    d.mid_speed.update = lambda *a: 1.0
  return c, d


def _tick(c, v, want, wheel_deg=0.0, yaw=0.0, lc=None, pose=True):
  from cereal import log
  from openpilot.selfdrive.controls.lib.tests.test_rampilot_pose_feedback import _good_pose
  if pose:
    _good_pose(c, yaw)
  c.sm["carState"].vEgo = v
  c.sm["carState"].steeringAngleDeg = wheel_deg
  c.sm["modelV2"].action.desiredCurvature = want / v ** 2
  c.sm["modelV2"].meta.laneChangeState = lc if lc is not None else log.LaneChangeState.off
  cc, lac = c.state_control()
  return cc.actuators.torque, lac.p, lac.i, lac.f


def _wheel(c, v, turn):
  """Wheel angle that reads this turn, so wheel and motion sensor agree."""
  return math.degrees(c.VM.get_steer_from_curvature(-turn / v ** 2, v, 0.0))


class TestRunsInControlsd:
  def test_built_for_the_ram_1500_only(self, monkeypatch):
    assert isinstance(_controls(monkeypatch).mid_speed, MidSpeed)
    for name in ("RAM_HD_5TH_GEN", "TOYOTA_RAV4", "HONDA_CIVIC"):
      c = _controls(monkeypatch, name)
      assert c.mid_speed is None and getattr(c.LaC, "rampilot_soft_share", 1.0) == 1.0

  @pytest.mark.parametrize("v", [20.1, 22.4, 24.5])
  def test_straight_road_45_to_55_mph_is_the_dec_16_steering(self, monkeypatch, v):
    c, d = _two(monkeypatch, old=True)
    for k in range(500):
      x = dict(want=0.25 * math.sin(k / 40), wheel_deg=0.4 * math.sin(k / 25), yaw=0.01 * math.sin(k / 15))
      assert _tick(c, v, **x) == _tick(d, v, **x)
    assert (c.LaC.rampilot_curvature_shift, c.LaC.rampilot_push_share, c.LaC.rampilot_soft_share) == (0.0, 1.0, 0.0)

  @pytest.mark.parametrize("v, want", [(29.5, 0.0), (33.0, 0.3), (33.0, 1.2), (12.0, 0.1)])
  def test_highway_and_city_are_the_truck_build(self, monkeypatch, v, want):
    c, d = _two(monkeypatch, old=False)
    for k in range(500):
      x = dict(want=want + 0.05 * math.sin(k / 40), wheel_deg=0.4 * math.sin(k / 25), yaw=0.01 * math.sin(k / 15))
      assert _tick(c, v, **x) == _tick(d, v, **x)

  @pytest.mark.parametrize("v, want", [(22.4, 1.0), (21.0, -1.2), (24.0, 0.9)])
  def test_a_bend_is_steered_like_the_truck_build(self, monkeypatch, v, want):
    """Driven into from a straight: 1.5 s later the three changes are all back; only the integrator remembers the straight."""
    c, d = _two(monkeypatch, old=False)
    for k in range(700):
      turn = want * min(max((k - 200) / 150, 0.0), 1.0)
      x = dict(want=turn + 0.1, wheel_deg=_wheel(c, v, turn), yaw=turn / v)
      a, b = _tick(c, v, **x), _tick(d, v, **x)
      if k >= 500:
        assert a[1] == pytest.approx(b[1], abs=2e-3) and a[3] == pytest.approx(b[3], abs=2e-3)
    assert c.LaC.rampilot_soft_share > 0.99 and c.LaC.rampilot_push_share == pytest.approx(d.LaC.rampilot_push_share, abs=2e-3)

  @pytest.mark.parametrize("turn", [0.0, 0.5, -0.5, 1.0])
  @pytest.mark.parametrize("lo, hi", [(17.0, 25.0), (23.0, 31.0)])
  def test_repeated_speed_crossings_while_turning_make_no_step(self, monkeypatch, turn, lo, hi):
    """38-56 and 51-69 mph, up and down three times at 1 m/s^2, the truck 0.15 m/s^2 short of the request."""
    c, d = _two(monkeypatch, old=False)
    n = int((hi - lo) / TICK)
    prev, worst = None, 0.0
    for _ in range(300):                                        # the request and the bend are in
      x = dict(want=turn + 0.15, wheel_deg=_wheel(c, lo, turn), yaw=turn / lo)
      _tick(c, lo, **x), _tick(d, lo, **x)
    for v in ([lo + TICK * k for k in range(n)] + [hi - TICK * k for k in range(n)]) * 3:
      x = dict(want=turn + 0.15, wheel_deg=_wheel(c, v, turn), yaw=turn / v)
      a, b = _tick(c, v, **x), _tick(d, v, **x)
      diff = (a[1] + a[3]) - (b[1] + b[3])                    # the integrators differ by design (0.78 share)
      if prev is not None:
        worst = max(worst, abs(diff - prev))
      prev = diff
    assert worst < 1e-3                                         # m/s^2 per 10 ms; the torque step limit is about 0.017

  @pytest.mark.parametrize("sign", [1.0, -1.0])
  def test_through_a_lane_change_and_out_of_it(self, monkeypatch, sign):
    from cereal import log
    S = log.LaneChangeState
    c, d = _two(monkeypatch, old=False)
    worst, prev = 0.0, None
    for k in range(1200):
      lc = S.laneChangeStarting if 200 <= k < 800 else S.off
      want = sign * 0.6 * math.sin(2 * math.pi * (k - 200) / 600) if 200 <= k < 800 else 0.0
      x = dict(want=want, wheel_deg=_wheel(c, MID, want), yaw=want / MID, lc=lc)
      a, b = _tick(c, MID, **x), _tick(d, MID, **x)
      diff = (a[1] + a[3]) - (b[1] + b[3])
      if prev is not None:
        worst = max(worst, abs(diff - prev))
      prev = diff
    assert worst < 0.01

  def test_a_dead_motion_sensor_on_straight_road_changes_nothing(self, monkeypatch):
    c, d = _two(monkeypatch, old=True)
    for k in range(300):
      x = dict(want=0.2 * math.sin(k / 40), pose=k < 100)
      if k >= 100:
        c.pose_age = d.pose_age = 9.0
      assert _tick(c, MID, **x) == _tick(d, MID, **x)

  def test_steering_off_resets_it(self, monkeypatch):
    c = _controls(monkeypatch)
    for _ in range(100):
      _tick(c, MID, 0.1)
    assert c.LaC.rampilot_soft_share == 0.0
    c.sm["selfdriveState"].active = False
    _tick(c, MID, 0.1)
    assert c.LaC.rampilot_soft_share == 1.0 and c.mid_speed.turn is None and c.LaC.rampilot_push_share == 1.0

  def test_full_torque_stays_the_limit(self, monkeypatch):
    c = _controls(monkeypatch)
    for _ in range(600):
      torque = _tick(c, MID, 6.0)[0]
    assert abs(torque) <= 1.0
