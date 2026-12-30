"""RamPilot look-ahead on straight road at 40-62 mph: the path arithmetic, when it comes and goes, its size limit, and the
real controlsd.state_control on made-up messages (skipped where the compiled messaging library is missing)."""
import math
import random
import time
from pathlib import Path

import pytest

from openpilot.selfdrive.controls.lib import rampilot_look_ahead as rla
from openpilot.selfdrive.controls.lib import rampilot_soft_pushback as rsp
from openpilot.selfdrive.controls.lib.rampilot_look_ahead import LookAhead, path_fresh, path_shift

ROOT = Path(__file__).resolve().parents[4]
MID = 23.0                                   # about 51 mph
IDXS = [10.0 * (i / 32) ** 2 for i in range(33)]


def _path(curv_at, v=MID):
  return [curv_at(t) * v for t in IDXS], [v] * 33


def _run(la, seconds, v=MID, request=0.0, shift=1e-5, hands_on=False, lane_change=False, active=True):
  out = 0.0
  for _ in range(round(seconds * 100)):
    out = la.update(active, v, request, shift, hands_on, lane_change)
  return out


class TestPath:
  @pytest.mark.parametrize("c", [0.0, 0.001, -0.004])
  def test_steady_bend_wants_nothing(self, c):
    assert path_shift(*_path(lambda t: c)) == pytest.approx(0.0, abs=1e-12)

  @pytest.mark.parametrize("rate", [0.0002, -0.0002])
  def test_growing_turn(self, rate):         # curvature rate * t: turn = rate t^2 / 2, so 2 turn / t = rate * t
    assert path_shift(*_path(lambda t: rate * t)) == pytest.approx(rate * (rla.SOON - rla.NOW_T), rel=0.02)

  def test_same_as_the_stock_request_further_ahead(self):
    dh = pytest.importorskip("openpilot.selfdrive.controls.lib.drive_helpers")
    f = lambda t: 0.0003 * math.sin(1.3 * t + 0.4)
    yaw = [MID * 0.0003 * (math.cos(0.4) - math.cos(1.3 * t + 0.4)) / 1.3 for t in IDXS]
    rates = [f(t) * MID for t in IDXS]
    want = [dh.curv_from_psis(sum(yaw[i] + (yaw[i+1] - yaw[i]) * (T - IDXS[i]) / (IDXS[i+1] - IDXS[i])
                                  for i in range(32) if IDXS[i] <= T < IDXS[i+1]), rates[0], MID, T) for T in (rla.NOW_T, rla.SOON)]
    assert path_shift(rates, [MID] * 33) == pytest.approx(want[1] - want[0], abs=2e-6)

  @pytest.mark.parametrize("rates, speeds", [([], []), ([0.0] * 10, [20.0] * 10), (None, None), ([math.nan] * 33, [20.0] * 33),
                                             ([0.0] * 33, [math.inf] * 5 + [math.nan] * 28), (["x"] * 33, [20.0] * 33)])
  def test_unusable_paths(self, rates, speeds):
    assert path_shift(rates, speeds) is None

  @pytest.mark.parametrize("where", [0, 5, 9, 10])
  @pytest.mark.parametrize("bad", [math.inf, -math.inf, math.nan, 0.0, -1.0, 4.9])
  def test_one_bad_speed_or_rate_makes_it_unusable(self, where, bad):      # Codex review, 12/30
    v = [22.0] * 11; v[where] = bad
    assert path_shift([0.01] * 11, v) is None
    if not math.isfinite(bad):
      r = [0.01] * 11; r[where] = bad
      assert path_shift(r, [22.0] * 11) is None

  @pytest.mark.parametrize("age, ok", [(0.0, True), (0.05, True), (0.149, True), (0.151, False), (5.0, False), (-0.01, False)])
  def test_age(self, age, ok):
    now = 10 ** 12
    assert path_fresh(now, now - round(age * 1e9)) is ok
    assert path_fresh(now, 0) is False


class TestRule:
  @pytest.mark.parametrize("sign", [1, -1])
  def test_adds_the_difference_up_to_the_cap(self, sign):
    small, big = 0.02 / MID ** 2, 1.0 / MID ** 2
    assert _run(LookAhead(), 1.0, shift=sign * small) == pytest.approx(sign * small)
    assert _run(LookAhead(), 1.0, shift=sign * big) * MID ** 2 == pytest.approx(sign * rla.CAP)

  @pytest.mark.parametrize("v, share", [(10.0, 0.0), (18.0, 0.0), (19.0, 0.5), (20.0, 1.0), (27.7, 1.0), (28.35, 0.5), (29.0, 0.0), (36.0, 0.0)])
  def test_speeds(self, v, share):
    la = LookAhead()
    assert _run(la, 1.0, v=v, shift=1.0) * v ** 2 == pytest.approx(share * rla.CAP, abs=1e-9)
    if share == 0.0:
      assert la.straight == 0.0

  @pytest.mark.parametrize("bend, share", [(0.0, 1.0), (0.15, 1.0), (0.25, 0.5), (0.35, 0.0), (1.5, 0.0), (-1.5, 0.0)])
  def test_only_on_straight_road(self, bend, share):
    la = LookAhead()
    assert _run(la, 1.0, request=bend / MID ** 2, shift=1.0) * MID ** 2 == pytest.approx(share * rla.CAP, abs=1e-9)
    assert la.straight == pytest.approx(share, abs=1e-9)

  def test_goes_at_once_in_a_bend_and_comes_back_slowly(self):
    la = LookAhead(); _run(la, 1.0)
    la.update(True, MID, 1.0 / MID ** 2, 1.0, False, False); assert la.straight == 0.0
    _run(la, 0.8); assert la.straight == 0.0
    _run(la, 3.0); assert la.straight == 1.0

  @pytest.mark.parametrize("why", [dict(hands_on=True), dict(hands_on=True, shift=-1.0), dict(shift=None), dict(shift=math.nan), dict(shift=math.inf)])
  def test_goes_out_smoothly_and_fully(self, why):
    la = LookAhead(); prev = _run(la, 1.0, shift=1.0)
    for _ in range(60):
      out = _run(la, 0.01, **{"shift": 1.0, **why})
      assert abs(out - prev) * MID ** 2 <= rla.CAP * rla.DT / rla.RAMP_S + 1e-12
      prev = out
    assert prev == 0.0 and la.straight == 0.0

  def test_nothing_added_from_the_first_cycle_of_a_lane_change_and_the_push_back_fades(self):
    la = LookAhead(); _run(la, 1.0, shift=1.0)
    assert _run(la, 0.01, shift=1.0, lane_change=True) == 0.0
    assert la.straight == pytest.approx(1.0 - rla.DT / rla.RAMP_S)
    _run(la, 0.5, shift=1.0, lane_change=True); assert la.straight == 0.0

  @pytest.mark.parametrize("bad", [dict(active=False), dict(v=math.nan), dict(request=math.nan)])
  def test_off_at_once(self, bad):
    la = LookAhead(); _run(la, 1.0, shift=1.0)
    assert _run(la, 0.01, **{"shift": 1.0, **bad}) == 0.0 and la.straight == 0.0 and la.on == 0.0

  def test_never_past_the_cap(self):
    la, rng = LookAhead(), random.Random(5)
    for _ in range(20000):
      v = rng.uniform(1, 45)
      out = la.update(True, v, rng.uniform(-3, 3) / v ** 2 * rng.choice([0, 0.05, 1]), rng.choice([None, rng.uniform(-0.01, 0.01)]), rng.random() < 0.1, rng.random() < 0.1)
      assert abs(out) * v ** 2 <= rla.CAP + 1e-12 and 0.0 <= la.straight <= 1.0


class TestPushBack:
  def test_without_look_ahead_nothing_changes(self):
    for v in (0.0, 17.0, 19.0, 22.0, 26.0, 28.0, 35.0):
      for e in (0.0, 0.2, 0.5, 1.0):
        assert rsp.p_scale(e, v) == rsp.p_scale(e, v, 0.0)

  @pytest.mark.parametrize("v, share", [(18.0, 1.0), (20.0, 0.5), (24.6, 0.5), (26.8, 0.6), (29.0, 0.7), (35.0, 0.7)])
  def test_half_on_straight_road(self, v, share):
    assert rsp.p_scale(0.1, v, 1.0) == pytest.approx(share)
    assert rsp.p_scale(0.8, v, 1.0) == pytest.approx(1.0)          # a real drift still gets the full push

  @pytest.mark.parametrize("bad", [math.nan, math.inf, None, "x"])
  def test_bad_numbers_are_stock(self, bad):
    assert rsp.p_scale(0.1, MID, bad) == 1.0

  def test_no_step_and_never_past_the_stated_change(self):
    worst = 0.0
    for i in range(1500, 4000):
      v = i / 100
      for e in (0.1, 0.3, 0.4, 0.5):
        lsf = (15 - 0.2 * v if v < 10 else 13 - 0.3 * (v - 10) if v < 20 else max(10 - 0.5 * (v - 20), 5)) ** 2
        worst = max(worst, (1 - rsp.p_scale(e, v, 1.0)) * e * (1 + lsf / v ** 2))
      assert abs(rsp.p_scale(0.1, v + 0.01, 1.0) - rsp.p_scale(0.1, v, 1.0)) < 0.003
    assert 0.95 * rsp.MAX_CHANGE_STRAIGHT < worst <= rsp.MAX_CHANGE_STRAIGHT + 1e-9


def _controls(monkeypatch, name="RAM_1500_5TH_GEN"):
  from openpilot.selfdrive.controls.lib.tests.test_rampilot_bend_strength import _controls as controls
  return controls(monkeypatch, name)


def _loop(c, seconds, v=MID, rate=0.001, request=0.0, age=0.02, path=True, pressed=False):
  m = c.sm["modelV2"]
  m.orientationRate.z = [rate * t * v for t in IDXS] if path else []
  m.velocity.x = [v] * 33 if path else []
  cc = None
  for _ in range(round(seconds * 100)):
    c.sm["carState"].vEgo = v
    c.sm["carState"].steeringPressed = pressed
    c.sm["carState"].steeringAngleDeg = 0.0
    m.action.desiredCurvature = request / v ** 2
    c.sm.logMonoTime["modelV2"] = int((time.monotonic() - age) * 1e9)
    cc, _ = c.state_control()
  return cc


class TestRunsInControlsd:
  @pytest.mark.parametrize("sign", [1, -1])
  def test_request_moves_by_the_cap_and_the_push_back_softens(self, monkeypatch, sign):
    c = _controls(monkeypatch)
    _loop(c, 1.5, rate=sign * 0.001)
    assert c.desired_curvature * MID ** 2 == pytest.approx(sign * rla.CAP, rel=1e-6)
    assert c.LaC.rampilot_straight == 1.0

  @pytest.mark.parametrize("why", [dict(age=0.3), dict(age=-1.0), dict(path=False), dict(v=33.0), dict(v=15.0), dict(request=1.0), dict(pressed=True)])
  def test_otherwise_the_truck_build_to_the_last_bit(self, monkeypatch, why):
    c, base = _controls(monkeypatch), _controls(monkeypatch)
    base.look_ahead = None
    kw = {"request": 0.1, **why}
    for _ in range(4):
      a, b = _loop(c, 0.5, **kw), _loop(base, 0.5, **kw)
      assert a.actuators.torque == b.actuators.torque and c.desired_curvature == base.desired_curvature
    assert c.LaC.rampilot_straight == 0.0

  def test_lane_change_steering_off_and_lost_messages(self, monkeypatch):
    from cereal import log
    c = _controls(monkeypatch); _loop(c, 1.5)
    c.sm["modelV2"].meta.laneChangeState = log.LaneChangeState.laneChangeStarting
    c.sm["modelV2"].meta.laneChangeDirection = log.LaneChangeDirection.right
    _loop(c, 0.6); assert c.look_ahead.straight == 0.0
    c.sm["modelV2"].meta.laneChangeState = log.LaneChangeState.off
    _loop(c, 1.5); assert c.look_ahead.straight == 1.0
    assert c.desired_curvature * MID ** 2 == pytest.approx(rla.CAP, rel=1e-6)
    c.sm.good["modelV2"] = False
    _loop(c, 0.6); assert c.look_ahead.straight == 0.0
    c.sm.good["modelV2"] = True; _loop(c, 1.5); assert c.look_ahead.straight == 1.0
    c.sm["selfdriveState"].active = False
    assert _loop(c, 0.01).actuators.torque == 0.0 and c.look_ahead.straight == 0.0

  @pytest.mark.parametrize("v", [20.5, 22.0, 26.0])
  @pytest.mark.parametrize("side, sign", [("right", 1), ("left", -1)])
  @pytest.mark.parametrize("before, after", [(-0.001, 0.001), (0.001, -0.001), (0.001, 0.001), (-0.001, -0.001)])
  def test_lane_change_rate_limit_covers_the_whole_request(self, monkeypatch, v, side, sign, before, after):   # Codex review, 12/30
    from cereal import log
    from openpilot.selfdrive.controls.lib import rampilot_lane_change as rlc
    c = _controls(monkeypatch); _loop(c, 1.5, v=v, rate=before)
    assert abs(c.desired_curvature) * v ** 2 == pytest.approx(rla.CAP, rel=1e-6)
    c.sm["modelV2"].meta.laneChangeState = log.LaneChangeState.laneChangeStarting
    c.sm["modelV2"].meta.laneChangeDirection = getattr(log.LaneChangeDirection, side)
    prev, n = c.desired_curvature, 0
    for i in range(400):
      if i == 200:
        c.sm["modelV2"].meta.laneChangeState = log.LaneChangeState.off
      _loop(c, 0.01, v=v, rate=after, request=sign * 1.0 if i < 150 else 0.0)
      step = (c.desired_curvature - prev) * v ** 2 / 0.01
      if c.lc_smoother.active:
        assert abs(step) <= rlc.LC_MAX_LAT_JERK_BACK + 1e-3
        if c.lc_smoother.first_swing:
          assert step * (1 if c.lc_smoother.direction == rlc.LC_RIGHT else -1) <= rlc.LC_MAX_LAT_JERK + 1e-3
          n += 1
      prev = c.desired_curvature
    assert n > 20

  @pytest.mark.parametrize("v", [20.5, 22.0, 26.0])
  @pytest.mark.parametrize("side, sign", [("right", 1), ("left", -1)])
  def test_nothing_added_on_the_last_cycle_the_lane_change_step_limits(self, monkeypatch, v, side, sign):   # Codex review, 12/30
    from cereal import log
    from openpilot.selfdrive.controls.lib import rampilot_lane_change as rlc
    c = _controls(monkeypatch); _loop(c, 1.5, v=v, rate=sign * 0.001)
    c.sm["modelV2"].meta.laneChangeState = log.LaneChangeState.laneChangeStarting
    c.sm["modelV2"].meta.laneChangeDirection = getattr(log.LaneChangeDirection, side)
    _loop(c, 1.0, v=v, rate=sign * 0.001, request=sign * 0.3)
    c.sm["modelV2"].meta.laneChangeState = log.LaneChangeState.off
    ends = 0
    for i in range(130):
      limited, prev = c.lc_smoother.active, c.desired_curvature
      _loop(c, 0.01, v=v, rate=sign * 0.001, request=0.0 if i < 99 else sign * 0.1)
      if limited:
        assert abs(c.desired_curvature - prev) * v ** 2 / 0.01 <= rlc.LC_MAX_LAT_JERK_BACK + 1e-3
        ends += not c.lc_smoother.active
    assert ends == 1 and c.desired_curvature * v ** 2 * sign > 0.1      # the last limited cycle was checked, and it comes back after

  @pytest.mark.parametrize("seed", range(6))
  def test_never_adds_up_whatever_the_order_of_lane_changes_hands_and_requests(self, monkeypatch, seed):
    """Against the truck build on the same messages the request differs by no more than the cap, at every cycle."""
    from cereal import log
    rng = random.Random(seed)
    c, base = _controls(monkeypatch), _controls(monkeypatch)
    base.look_ahead = None
    states = [log.LaneChangeState.off] * 6 + [log.LaneChangeState.laneChangeStarting, log.LaneChangeState.laneChangeFinishing]
    v, moved = MID, 0
    for _ in range(40):
      state, side = rng.choice(states), rng.choice([log.LaneChangeDirection.left, log.LaneChangeDirection.right])
      kw = dict(v=v, rate=rng.choice([-0.001, 0.001, 0.00005]), request=rng.choice([0.0, 0.1, -0.1, 0.4]), pressed=rng.random() < 0.1)
      for ctl in (c, base):
        ctl.sm["modelV2"].meta.laneChangeState = state
        ctl.sm["modelV2"].meta.laneChangeDirection = side
      for _ in range(rng.randint(5, 150)):
        _loop(c, 0.01, **kw); _loop(base, 0.01, **kw)
        gap = abs(c.desired_curvature - base.desired_curvature) * v ** 2
        assert gap <= rla.CAP + 1e-3
        moved += gap > 0.5 * rla.CAP
    assert moved > 100

  @pytest.mark.parametrize("name", ["RAM_HD_5TH_GEN", "TOYOTA_RAV4", "HONDA_CIVIC"])
  def test_off_for_every_other_car(self, monkeypatch, name):
    assert _controls(monkeypatch, name).look_ahead is None


class TestWiring:
  src = (ROOT / "selfdrive/controls/controlsd.py").read_text(encoding="utf-8").replace("\r\n", "\n")

  def test_before_the_stock_limits_and_after_the_lane_change_steps(self):
    add = self.src.index("new_desired_curvature += self.look_ahead.update(")
    assert self.src.index("self.lc_ceiling.update(") < add < self.src.index("self.desired_curvature, curvature_limited = clip_curvature(")
    assert self.src.count("self.look_ahead.update(") == 1
