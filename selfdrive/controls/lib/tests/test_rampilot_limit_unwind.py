"""RamPilot limit unwind: the steering lets go in time when it is at its limit or running after it. The rule itself, a small
closed loop with the real step limit, the wiring in controlsd, and the real controlsd.state_control on made-up messages
(skipped where the compiled messaging library is missing)."""
import math
import random
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from openpilot.selfdrive.controls.lib import rampilot_limit_unwind as rlu
from openpilot.selfdrive.controls.lib.rampilot_limit_unwind import LimitUnwind, path_changes

ROOT = Path(__file__).resolve().parents[4]
V = 21.0


def _path(change_per_s):
  return [(t, change_per_s * (t - rlu.NOW_T)) for _, t in rlu.AHEAD]


def _alone():
  u = LimitUnwind(); u.own_s = rlu.ALONE_S
  return u


def _call(u, steer=-1.0, sent=-1.0, want=1.0, push=0.0, path=(), v=V, active=True):
  return u.update(active, v, steer, sent, want, push, 0.001, path)


class TestSettings:
  def test_values(self):
    assert (rlu.BLEND_V, rlu.NOW_T, rlu.FADE_S, rlu.FALLING, rlu.FALL_TAU, rlu.BEHIND, rlu.REACH_S, rlu.LET_GO) == \
           ((18.0, 20.0), 0.5, 0.6, 0.7, 0.05, 0.06, 0.6, 0.02)
    assert rlu.STEP_RATE == pytest.approx(0.857, abs=1e-3) and rlu.PACE == pytest.approx(1.1 * rlu.STEP_RATE)
    assert (rlu.PATH_STALE_S, rlu.SENT_STALE_S) == (0.15, 0.05)
    assert [round(t, 3) for _, t in rlu.AHEAD] == [0.625, 0.791, 0.977, 1.182, 1.406]

  def test_step_limit_is_the_one_the_truck_has(self):
    from opendbc.car.chrysler.values import CAR, CarControllerParams
    p = CarControllerParams(NS(carFingerprint=CAR.RAM_1500_5TH_GEN))
    assert (p.STEER_DELTA_UP, p.STEER_DELTA_DOWN, p.STEER_MAX) == (6, 6, 350)
    assert rlu.STEP_RATE == pytest.approx(p.STEER_DELTA_DOWN * 50 / p.STEER_MAX)

  def test_same_car_as_the_bend_strength(self):
    from openpilot.selfdrive.controls.lib import rampilot_bend_strength
    assert rlu.applies is rampilot_bend_strength.applies


class TestLookAhead:
  def test_steady_bend_at_the_limit_is_left_alone(self):
    u = LimitUnwind()
    for _ in range(300):
      assert _call(u, want=1.4, path=_path(0.0)) == -1.0

  @pytest.mark.parametrize("rate", [-0.5, -0.8, -0.94])
  def test_a_bend_that_ends_slower_than_the_steering_can_follow_is_left_alone(self, rate):
    assert _call(LimitUnwind(), path=_path(rate)) == -1.0

  @pytest.mark.parametrize("side", [1.0, -1.0])
  def test_lets_go_early_when_the_path_unwinds_faster(self, side):
    path = [(t, side * c) for t, c in _path(-2.0)]
    u = LimitUnwind(); out = u.update(True, V, -side, -side, side, 0.0, 0.0, path)
    dt = rlu.AHEAD[-1][1] - rlu.NOW_T
    assert out == pytest.approx(-side * (1.0 - (2.0 - rlu.PACE) * dt), abs=1e-9)
    assert u.cut == pytest.approx(1.0 - abs(out))

  def test_request_far_over_the_limit_waits_longer(self):
    assert _call(LimitUnwind(), want=2.0, path=_path(-2.0)) == -1.0   # still needs full torque 0.9 s from now

  def test_push_back_counts_as_fading(self):
    path = _path(-1.2)
    a, b = _call(LimitUnwind(), want=1.2, push=0.0, path=path), _call(LimitUnwind(), want=1.2, push=0.6, path=path)
    assert abs(b) < abs(a) <= 1.0

  def test_never_past_zero(self):
    assert _call(LimitUnwind(), path=_path(-10.0)) == 0.0


class TestTurnRound:
  def _fall(self, rate, sent, n=30, start=1.0):
    u = LimitUnwind(); out = None; want = start + 0.3
    for _ in range(n):
      want += rate * rlu.DT; steer = -min(max(want, -1.0), 1.0); out = _call(u, steer=steer, sent=sent, want=want)
    return out, steer

  def test_starts_back_down_while_the_request_falls(self):
    out, steer = self._fall(-2.0, -0.3)
    assert abs(steer) > 0.6 and out == pytest.approx(-(0.3 - rlu.LET_GO))

  @pytest.mark.parametrize("rate, sent", [(0.0, -0.3), (2.0, -0.3), (-0.5, -0.3), (-2.0, 0.3), (-2.0, 0.0)])
  def test_otherwise_not(self, rate, sent):
    out, steer = self._fall(rate, sent)
    assert out == steer     # steady, rising or slowly falling request, or torque sent still on the other side

  def test_a_falling_request_that_is_still_far_above_is_followed(self):
    # 12/16/2026, 81 mph: the driver lets go in a bend; the request falls from 2.4 to 1.2 of full torque in half a second
    # while the torque sent starts from nothing. The truck still needs all of it.
    u = LimitUnwind(); sent = -0.05
    for k in range(40):
      want = 2.6 - 1.9 * k * rlu.DT
      assert _call(u, steer=-1.0, sent=sent, want=want, v=36.0) == -1.0
      sent -= rlu.STEP_RATE * rlu.DT

  def test_not_when_the_truck_keeps_up(self):
    out, steer = self._fall(-2.0, -0.69)
    assert abs(steer) == pytest.approx(0.7, abs=0.01) and out == steer


class TestAlways:
  def test_only_ever_smaller_and_never_to_the_other_side(self):
    rng = random.Random(5); u = LimitUnwind(); cuts = 0
    for _ in range(40000):
      want = rng.uniform(-2, 2); steer = -min(max(want, -1.0), 1.0) * rng.choice([1.0, 1.0, 0.5])
      out = _call(u, steer=steer, sent=rng.uniform(-1, 1), want=want, push=rng.uniform(-1, 1), v=rng.uniform(0, 45),
                  path=_path(rng.uniform(-4, 4)), active=rng.random() > 0.02)
      assert abs(out) <= abs(steer) and out * steer >= 0.0 and u.cut == pytest.approx(abs(steer) - abs(out), abs=1e-12)
      cuts += out != steer
    assert cuts > 5000

  @pytest.mark.parametrize("v", [0.0, 10.0, 17.9, 18.0])
  def test_nothing_below_40_mph(self, v):
    assert _call(LimitUnwind(), path=_path(-5.0), v=v) == -1.0

  def test_half_at_the_middle_of_the_speed_blend(self):
    full = 1.0 - abs(_call(LimitUnwind(), path=_path(-2.0), v=20.0))
    assert 1.0 - abs(_call(LimitUnwind(), path=_path(-2.0), v=19.0)) == pytest.approx(full / 2)

  @pytest.mark.parametrize("kw", [dict(sent=math.nan), dict(want=math.nan), dict(push=math.inf), dict(v=math.nan), dict(active=False)])
  def test_bad_numbers_or_off_leave_the_request(self, kw):
    u = LimitUnwind(); _call(u)
    assert _call(u, path=_path(-5.0), **kw) == -1.0 and u.slow is None and u.cut == 0.0

  def test_one_bad_point_in_the_path_is_skipped(self):
    path = _path(-2.0); path[1] = (path[1][0], math.nan)
    assert _call(LimitUnwind(), path=path) == _call(LimitUnwind(), path=_path(-2.0))


class TestPath:
  def _model(self, rate_z, speed=V, n=33):
    return NS(orientationRate=NS(z=[rate_z] * n), velocity=NS(x=[speed] * n))

  def test_reads_the_models_path(self):
    got = path_changes(self._model(0.05), V, 0.05 / V + 0.002, 2.0)
    assert [t for t, _ in got] == [t for _, t in rlu.AHEAD]
    assert all(c == pytest.approx(-0.002 * V ** 2 / 2.0) for _, c in got)

  def test_empty_without_a_path(self):
    assert path_changes(None, V, 0.0, 2.0) == [] == path_changes(self._model(0.1, n=0), V, 0.0, 2.0) == path_changes(self._model(0.1, n=12), V, 0.0, 2.0)

  @pytest.mark.parametrize("laf", [0.0, -1.0, math.nan])
  def test_no_strength_no_change(self, laf):
    log = NS(p=0.0, i=0.0, d=0.0, f=5.0)
    assert _alone().apply(True, V, -1.0, -1.0, log, laf, 0.0, self._model(-1.0), False) == -1.0


class TestBadPath:
  """Codex's counterexample (PR #65, 12/29/2026): a request that falls while the path is missing must go through as it is."""
  LOG = staticmethod(lambda want: NS(p=0.0, i=0.0, d=0.0, f=2.0 * want))
  GOOD = NS(orientationRate=NS(z=[0.0] * 33), velocity=NS(x=[V] * 33))
  HOLE = NS(orientationRate=NS(z=[0.0] * 10 + [math.nan] + [0.0] * 22), velocity=NS(x=[V] * 33))
  SHORT = NS(orientationRate=NS(z=[]), velocity=NS(x=[]))

  def _falling(self, u, model):
    for want in [0.9] * 10 + [0.71]:
      out = u.apply(True, V, -want, -0.40, self.LOG(want), 2.0, 0.0, model, False)
    return out

  def test_part_2_acts_on_it_with_a_good_path(self):
    steady = NS(orientationRate=NS(z=[2.0 / V] * 33), velocity=NS(x=[V] * 33))   # the path itself asks for no less
    assert self._falling(_alone(), steady) == pytest.approx(-0.38)

  @pytest.mark.parametrize("model", [None, SHORT, HOLE])
  def test_passes_through_and_forgets(self, model):
    u = _alone()
    assert self._falling(u, model) == -0.71 and u.cut == 0.0 and u.slow is None

  @pytest.mark.parametrize("model", [None, SHORT, HOLE])
  def test_starts_afresh_when_the_path_is_back(self, model):
    used, new = _alone(), _alone(); self._falling(used, self.GOOD); used.apply(True, V, -0.9, -0.4, self.LOG(0.9), 2.0, 0.0, model, False)
    for want in (0.7, 0.66, 0.62, 0.58):
      a, b = (x.apply(True, V, -want, -0.4, self.LOG(want), 2.0, 0.0, self.GOOD, False) for x in (used, new))
      assert a == b


  @pytest.mark.parametrize("field", ["rate", "speed"])
  @pytest.mark.parametrize("bad", [math.inf, -math.inf, math.nan, -5.0, 0.0])
  @pytest.mark.parametrize("point", [i for i, _ in rlu.AHEAD])
  def test_one_bad_value_at_any_point_is_a_bad_path(self, field, bad, point):
    if field == "rate" and math.isfinite(bad):
      pytest.skip("a possible yaw rate")
    z, x = [2.0 / V] * 33, [V] * 33
    (z if field == "rate" else x)[point] = bad
    u = _alone(); steady = NS(orientationRate=NS(z=[2.0 / V] * 33), velocity=NS(x=[V] * 33))
    for want in [0.9] * 10:
      u.apply(True, V, -want, -0.40, self.LOG(want), 2.0, 0.0, steady, False)
    out = u.apply(True, V, -0.71, -0.40, self.LOG(0.71), 2.0, 0.0, NS(orientationRate=NS(z=z), velocity=NS(x=x)), False)
    assert out == -0.71 and u.cut == 0.0 and u.slow is None
    new = _alone()
    for want in (0.7, 0.66, 0.62):
      assert u.apply(True, V, -want, -0.4, self.LOG(want), 2.0, 0.0, steady, False) == new.apply(True, V, -want, -0.4, self.LOG(want), 2.0, 0.0, steady, False)

  def test_fresh(self):
    assert rlu.fresh(0.0, 0.0) and rlu.fresh(0.15, 0.05)
    for ages in ((0.16, 0.0), (0.0, 0.06), (math.inf, 0.0), (0.0, math.inf), (math.nan, 0.0), (0.0, math.nan), (-0.001, 0.0), (0.0, -0.001)):
      assert not rlu.fresh(*ages)
    assert rlu.age_s(5_000_000_000, 0) == math.inf and rlu.age_s(5_000_000_000, 4_900_000_000) == pytest.approx(0.1)


class TestDriver:
  """12/16/2026, 81 mph: the driver lets go in a bend. The torque sent starts from nothing and has to come up."""
  STEADY = NS(orientationRate=NS(z=[2.0 / V] * 33), velocity=NS(x=[V] * 33))
  EASES = NS(orientationRate=NS(z=[-2.0 / V] * 33), velocity=NS(x=[V] * 33))

  def _apply(self, u, hand, active=True, model=None):
    return u.apply(active, V, -1.0, -1.0, NS(p=0.0, i=0.0, d=0.0, f=2.0), 2.0, 2.0 / V ** 2, model or self.EASES, hand)

  @pytest.mark.parametrize("why", ["hand", "off"])
  def test_off_until_it_has_steered_on_its_own_for_two_seconds(self, why):
    u = _alone(); assert abs(self._apply(u, False)) < 1.0
    for _ in range(3):
      assert self._apply(u, why == "hand", active=why != "off") == -1.0
    assert u.own_s == 0.0
    outs = [self._apply(u, False) for _ in range(210)]
    assert outs[:199] == [-1.0] * 199 and abs(outs[-1]) < 1.0

  def test_off_at_first(self):
    assert self._apply(LimitUnwind(), False) == -1.0

  def test_two_seconds_cover_the_hand_offs_return(self):
    from openpilot.selfdrive.controls.lib import rampilot_handoff
    assert rlu.ALONE_S > rampilot_handoff.RETURN_S


class TestClosedLoop:
  """The truck and camera fitted to 12/26/2026 (medians of six fits), both 0.05 s slower, where the fitted loop swings: sticky
  steering, 2.18 m/s^2 per full torque, the camera asking the truck back to its lane, a 2.2 m/s^2 bend that ends in 0.6 s."""
  def _run(self, on, scale=1.0):
    u = LimitUnwind(); sent = req = 1.0; hist = [1.0] * 29; seen = [(2.2, 0.0, 0.0)] * 16; y = vy = integral = 0.0; acc = 2.2; ys = []; big = []
    twist = max(min((2.18 - 2.2 - 0.227) / 4.03, 0.44 / 4.03), -0.44 / 4.03)
    def road(t):
      x = min(max((t - 1.0) / 0.6, 0.0), 1.0)
      return 2.2 * (1.0 - x * x * (3.0 - 2.0 * x))
    for k in range(1100):
      t = k * 0.01; a_seen, v_seen, y_seen = seen[-16]
      want_acc = road(t + 0.5) + 0.15 * (a_seen - road(t - 0.15)) - 1.5 * v_seen - 0.28 * y_seen; err = want_acc - acc; push = 0.78 * 1.23 * err / 1.97
      if abs(req - sent) < 0.01:
        integral += 0.3 * 0.78 * 1.23 * err * 0.01
      want = (want_acc + integral) / 1.97 + push + 0.05 * min(max(err / 0.3, -1.0), 1.0); steer = -min(max(want, -1.0), 1.0)
      if on:
        steer = u.update(True, V, steer, -sent, want, push, 0.0, [(h, scale * (road(t + h) - road(t + 0.5)) / 1.97) for _, h in rlu.AHEAD])
      req = -steer
      if k % 2 == 0:
        sent += min(max(req - sent, -6 / 350), 6 / 350)
      hist.append(sent); d = min(max((2.18 * hist[-29] - acc - 0.227 - 4.03 * twist) / 0.031, -8.0), 8.0)
      twist += d * (1.0 - min(max(twist * math.copysign(1.0, d) * 4.03 / 0.44, -1.0), 1.0)) * 0.01
      acc += d * 0.01; vy += (acc - road(t)) * 0.01; y += vy * 0.01; seen.append((acc, vy, y)); ys.append(y)
      if abs(sent) > 0.85 and (not big or big[-1] * sent < 0):
        big.append(sent)
    return max(map(abs, ys)), max(ys[800:]) - min(ys[800:]), len(big) - 1

  def test_the_swing_and_the_full_effort_reversals_are_gone(self):
    (p0, late0, flips0), (p1, late1, flips1) = self._run(False), self._run(True)
    assert flips0 >= 1 and p0 > 0.9 and late0 > 1.0      # without it the model swings like the truck did
    assert flips1 == 0 and p1 < 0.8 * p0 and late1 < 0.3 * late0

  @pytest.mark.parametrize("scale", [0.7, 1.3])
  def test_no_worse_when_the_path_is_30_percent_off(self, scale):
    (p0, late0, _), (p1, late1, flips1) = self._run(False), self._run(True, scale)
    assert p1 <= p0 and late1 <= late0 and flips1 == 0


def _controls(monkeypatch, name="RAM_1500_5TH_GEN"):
  from openpilot.selfdrive.controls.lib.tests.test_rampilot_bend_strength import _controls as controls
  c = controls(monkeypatch, name)
  from openpilot.selfdrive.controls import controlsd
  if c.limit_unwind is not None:
    c.limit_unwind.own_s = rlu.ALONE_S
  c.now = 1000.0
  monkeypatch.setattr(controlsd, "time", NS(monotonic=lambda: c.now))
  for s in ("modelV2", "carOutput"):
    c.sm.logMonoTime[s] = int(c.now * 1e9)
  return c


class TestRunsInControlsd:
  def _bend(self, c, rate_z, v=V, n=60, sent=-1.0):
    c.sm["carState"].vEgo = v
    c.sm["carState"].steeringAngleDeg = 0.0
    c.sm["carOutput"].actuatorsOutput.torque = sent
    c.sm["modelV2"].action.desiredCurvature = 2.2 / v ** 2
    c.sm["modelV2"].orientationRate.z = [2.2 / v] * 8 + [rate_z] * 25
    c.sm["modelV2"].velocity.x = [v] * 33
    for _ in range(n):
      cc, log = c.state_control()
    return cc.actuators.torque, log

  @pytest.mark.parametrize("name", ["RAM_HD_5TH_GEN", "TOYOTA_RAV4", "HONDA_CIVIC"])
  def test_off_for_every_other_car(self, monkeypatch, name):
    assert _controls(monkeypatch, name).limit_unwind is None

  def test_acts_on_the_final_request_only(self, monkeypatch):
    a, b, off = (_controls(monkeypatch) for _ in range(3)); off.limit_unwind = None
    t_steady, l_steady = self._bend(a, 2.2 / V); t_off, l_off = self._bend(off, -3.0 / V); t_on, l_on = self._bend(b, -3.0 / V)
    assert t_steady == t_off                                        # the same bend going on: nothing changes
    assert abs(t_on) < abs(t_off) and t_on * t_off >= 0.0
    assert (l_on.output, l_on.saturated) == (l_off.output, l_off.saturated)   # the controller, its log and its warning as before

  def test_off_when_it_must_be(self, monkeypatch):
    from cereal import log
    base = _controls(monkeypatch); base.limit_unwind = None; want = self._bend(base, -3.0 / V)[0]
    c = _controls(monkeypatch); c.sm.good["modelV2"] = False
    assert self._bend(c, -3.0 / V)[0] == want                        # late or bad path
    c = _controls(monkeypatch); c.sm.good["carOutput"] = False
    assert self._bend(c, -3.0 / V)[0] == want                        # torque sent unknown
    c = _controls(monkeypatch)
    slow = _controls(monkeypatch); slow.limit_unwind = None
    assert self._bend(c, -3.0 / V, v=15.0)[0] == self._bend(slow, -3.0 / V, v=15.0)[0]
    for ctl in (c, slow):
      ctl.sm["modelV2"].meta.laneChangeState = log.LaneChangeState.laneChangeStarting
      ctl.sm["modelV2"].meta.laneChangeDirection = log.LaneChangeDirection.right
    assert self._bend(c, -3.0 / V)[0] == self._bend(slow, -3.0 / V)[0]


  @pytest.mark.parametrize("how", ["pressed", "holding back"])
  def test_off_with_the_drivers_hand_on_the_wheel(self, monkeypatch, how):
    a, off = _controls(monkeypatch), _controls(monkeypatch); off.limit_unwind = None
    for c in (a, off):
      c.sm["carState"].steeringPressed = how == "pressed"; c.sm["carState"].steeringTorque = 150.0 if how == "holding back" else 0.0
    assert self._bend(a, -3.0 / V)[0] == self._bend(off, -3.0 / V)[0] and a.limit_unwind.own_s == 0.0

  def _want(self, monkeypatch):
    base = _controls(monkeypatch); base.limit_unwind = None
    return self._bend(base, -3.0 / V)[0]

  @pytest.mark.parametrize("name, limit", [("modelV2", 0.15), ("carOutput", 0.05)])
  @pytest.mark.parametrize("age", ["old", "future", "never", "fresh"])
  def test_age_by_the_clock_not_by_cycles(self, monkeypatch, name, limit, age):
    # the message may just have come in: what counts is when it was sent
    want = self._want(monkeypatch); c = _controls(monkeypatch); c.sm.updated[name] = True
    sent_at = {"old": c.now - limit - 0.005, "future": c.now + 0.01, "never": 0.0, "fresh": c.now - limit + 0.005}[age]
    c.sm.logMonoTime[name] = int(sent_at * 1e9)
    assert (abs(self._bend(c, -3.0 / V)[0]) < abs(want)) if age == "fresh" else (self._bend(c, -3.0 / V)[0] == want)

  @pytest.mark.parametrize("name, cycle, n", [("carOutput", 0.014, 4), ("modelV2", 0.013, 12)])
  def test_slow_cycles_count_in_full_and_it_recovers(self, monkeypatch, name, cycle, n):
    # Codex's cases (PR #65, 12/29/2026): 4 cycles of 14 ms are 56 ms, 12 of 13 ms are 156 ms
    want = self._want(monkeypatch); c = _controls(monkeypatch); other = {"carOutput": "modelV2", "modelV2": "carOutput"}[name]
    self._bend(c, -3.0 / V)
    for _ in range(n):
      c.now += cycle; c.sm.logMonoTime[other] = int(c.now * 1e9); out = self._bend(c, -3.0 / V, n=1)[0]
    assert c.limit_unwind.slow is None and c.limit_unwind.cut == 0.0 and out == want
    c.sm.logMonoTime[name] = int(c.now * 1e9)
    assert abs(self._bend(c, -3.0 / V, n=1)[0]) < abs(want)


class TestWiring:
  src = (ROOT / "selfdrive/controls/controlsd.py").read_text(encoding="utf-8").replace("\r\n", "\n")

  def test_last_step_before_the_request_is_set(self):
    body = self.src.split("  def state_control(self):")[1]
    i = body.index("steer = self.limit_unwind.apply(CC.latActive and not self.LaC.extension._nnlc_enabled and not in_lane_change")
    assert body.index("steer = self.handoff.apply(") < i < body.index("actuators.torque = float(steer)") < i + 700
    assert "path_ok = self.sm.all_checks(['modelV2', 'carOutput']) and rampilot_limit_unwind.fresh(*ages)\n" in body
    assert "ages = [rampilot_limit_unwind.age_s(now_ns, self.sm.logMonoTime[s]) for s in ('modelV2', 'carOutput')]\n" in body
    assert "self.desired_curvature, model_v2 if path_ok else None,\n" in body
    assert "CS.steeringPressed or (self.handoff is not None and self.handoff.holding_back))\n" in body

  def test_built_once_for_the_ram_only(self):
    assert self.src.count("self.limit_unwind = rampilot_limit_unwind.LimitUnwind() if rampilot_limit_unwind.applies(self.CP) else None") == 1

  def test_the_mid_speed_push_does_not_ship_without_it(self):
    from openpilot.selfdrive.controls.lib import rampilot_pose_feedback, rampilot_soft_pushback
    assert rampilot_soft_pushback.K0_MID * rampilot_pose_feedback.PUSH_SHARE == pytest.approx(1.0, abs=0.002)
