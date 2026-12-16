"""RamPilot: steering gives way to the driver's hands and comes back by itself.

Module rules, a takeover simulation with a simple truck, the integrator freeze in the real controller, and the real
controlsd.state_control on made-up messages (no sockets, no settings written; skipped without the compiled messaging
library)."""
import math
import random
import re
from pathlib import Path

import pytest

from openpilot.selfdrive.controls.lib import rampilot_handoff as rh
from openpilot.selfdrive.controls.lib.rampilot_bend_strength import BendStrength
from openpilot.selfdrive.controls.lib.rampilot_handoff import LEFT, RIGHT, Handoff, unit
from openpilot.selfdrive.controls.lib.tests.test_rampilot_bend_strength import HWY, _car, _controls

ROOT = Path(__file__).resolve().parents[4]
HARD = 250.0   # hand torque over PUSH_FULL


def live(hand, k):
  """A hand is never perfectly still: the reading moves by a unit, 50 times a second like the truck's."""
  return hand + (k // 2) % 2 * math.copysign(1.0, hand) if hand else 0.0


def run(h, hand, torque=0.5, seconds=1.0, now=0.0, road=0.0, error=0.0, active=True, ahead=0.0, offset=0.0):
  x = torque
  for k in range(int(round(seconds * 100))):
    x = h.update(active, live(hand, k), torque, now, road, error, ahead, offset)
  return x


class TestGivesWay:
  @pytest.mark.parametrize("side", [LEFT, RIGHT])
  def test_to_a_hand_against_it_only(self, side):
    assert run(Handoff(), -side * HARD, side * 0.5) == pytest.approx(0.0, abs=1e-6)
    h = Handoff()
    assert run(h, side * HARD, side * 0.5) == side * 0.5   # steering the same way: untouched
    assert not h.holding_back

  def test_in_proportion(self):
    x = [run(Handoff(), -hand, 0.5, 5.0) for hand in (0, 60, 98, 125, 150, 175, 201, 400)]
    assert x[:3] == [0.5] * 3
    assert x[3:] == pytest.approx([0.375, 0.25, 0.125, 0.0, 0.0], abs=6e-3)

  def test_quickly_but_not_in_one_step(self):
    h = Handoff(); x = [h.update(True, -HARD, 0.5, 0.0, 0.0, 0.0) for _ in range(60)]
    assert max(a - b for a, b in zip([0.5] + x, x, strict=False)) <= 0.5 * 0.05 + 1e-9        # a fifth of a second from all to none
    assert x[35] < 0.05

  def test_a_bump_does_next_to_nothing(self):
    h = Handoff(); x = [h.update(True, -200.0 if i < 5 else 0.0, 0.5, 0.0, 0.0, 0.0) for i in range(100)]
    assert min(x) == 0.5

  def test_no_grab_while_he_still_leans_but_a_resting_hand_does_not_keep_it_away(self):
    h = Handoff(); run(h, -HARD)
    assert run(h, -70.0, seconds=0.5) < 0.2                              # leaning on it, under the override threshold
    assert run(h, -70.0, seconds=0.5, error=5.0) < 0.35                   # no sooner when far off the path: he is steering
    assert run(h, -70.0, seconds=0.7) == 0.5

  @pytest.mark.parametrize("mean, swing", [(40.0, 30.0), (50.0, 5.0), (0.0, 90.0)])
  def test_a_hand_that_hovers_does_not_hold_it_up(self, mean, swing):
    h = Handoff(); run(h, -HARD)
    for k in range(160): x = h.update(True, -mean - swing * math.sin(2 * math.pi * 4 * k / 100), 0.5, 0.0, 0.0, 0.0)
    assert x == 0.5

  def test_a_hand_that_varies_does_not_ratchet_it_away(self):
    h = Handoff(); x = [h.update(True, -90.0 - 60.0 * math.sin(2 * math.pi * k / 100), 0.5, 0.0, 0.0, 0.0) for k in range(3000)]
    assert min(x[1000:]) > 0.25 and min(x[1000:2000]) == pytest.approx(min(x[2000:]), abs=1e-3)

  def test_a_stuck_reading_counts_as_no_hand(self):
    h = Handoff(); x = [h.update(True, -300.0, 0.5, 0.0, 0.0, 0.0) for _ in range(500)]
    assert min(x) == pytest.approx(0.0, abs=1e-6) and x[-1] == 0.5 and not h.holding_back
    assert run(h, -300.0, seconds=1.0) == pytest.approx(0.0, abs=1e-6)    # reads live again: gives way again


class TestComesBack:
  def after(self, error, seconds):
    h = Handoff(); run(h, -HARD)
    return run(h, 0.0, seconds=seconds, error=error)

  def test_gently_when_the_truck_is_near_the_path(self):
    assert self.after(0.1, 0.3) < 0.11
    assert 0.3 < self.after(0.1, 1.2) < 0.42
    assert self.after(0.1, 1.4) < 0.5 == self.after(0.1, 1.7)               # 1.5 s after the hand is gone

  @pytest.mark.parametrize("error", [0.8, -0.8, 5.0])
  def test_fast_when_it_is_far_off(self, error):
    assert self.after(error, 0.75) == 0.5

  def test_not_fast_while_a_light_hand_still_holds_it(self):
    h = Handoff(); run(h, -HARD)
    assert run(h, -40.0, seconds=0.7, error=5.0) < 0.32
    run(h, -HARD); assert run(h, -90.0, seconds=1.4, error=5.0) < 0.5 == run(h, -90.0, seconds=0.3, error=5.0)   # nor slower

  def test_smoothly(self):
    h = Handoff(); run(h, -HARD); x = [h.update(True, 0.0, 1.0, 0.0, 0.0, 3.0) for _ in range(100)]
    assert max(b - a for a, b in zip(x, x[1:], strict=False)) <= 0.034                    # three tenths of a second from none to all
    assert x == sorted(x)

  def test_one_side_does_not_wait_for_the_other(self):
    h = Handoff(); run(h, -HARD)
    assert run(h, HARD, 0.5, 2.2) == 0.5 and run(h, HARD, -0.5, 0.01) == pytest.approx(0.0, abs=1e-6)


class TestTwoFeetFromTheLaneCentre:
  """offset: the lane's centre to the right of the truck, so positive = the truck is too far left."""
  @pytest.mark.parametrize("side", [LEFT, RIGHT])
  def test_a_light_resistance_stays_on_the_side_he_pushes_to(self, side):
    left_over = lambda metres: side * run(Handoff(), -side * HARD, side * 0.5, 4.0, offset=-side * metres)
    assert left_over(0.2) == pytest.approx(0.0, abs=1e-6)
    assert left_over(0.45) == pytest.approx(0.5 * rh.FAR_KEPT * 0.5)
    assert left_over(0.6) == left_over(3.0) == pytest.approx(0.5 * rh.FAR_KEPT) and rh.FAR_KEPT < 0.5
    assert left_over(-3.0) == pytest.approx(0.0, abs=1e-6)                 # steering back to the middle: nothing in his way

  @pytest.mark.parametrize("offset", [0.6, -0.6, 2.0])
  def test_it_takes_over_at_once_when_he_lets_go_there(self, offset):
    h = Handoff(); run(h, -HARD, offset=offset)
    assert run(h, 0.0, seconds=0.75, offset=offset) == 0.5

  def test_lane_lines_that_come_and_go_do_not_jerk(self):
    h = Handoff(); x = [h.update(True, live(-HARD, k), 1.0, 0.0, 0.0, 0.0, 0.0, -1.5 if k // 50 % 2 else 0.0) for k in range(1000)][100:]
    assert max(abs(b - a) for a, b in zip(x, x[1:], strict=False)) <= rh.FAR_KEPT * 0.01 + 1e-9 and 0.1 < max(x) <= 0.5 * rh.FAR_KEPT + 0.01

  def test_lane_offset(self):
    from cereal import log
    m = log.ModelDataV2.new_message(); assert rh.lane_offset(m) == 0.0
    m.init("laneLines", 4); m.laneLineProbs = [0.1, 0.9, 0.8, 0.1]; assert rh.lane_offset(m) == 0.0
    m.laneLines[1].y = [-1.2, 9.0]; m.laneLines[2].y = [2.4, 9.0]           # lines 1.2 m to the left and 2.4 m to the right
    assert rh.lane_offset(m) == pytest.approx(0.6)
    for unclear in ([0.1, 0.4, 0.8, 0.1], [0.1, 0.9, 0.4, 0.1], []):
      m.laneLineProbs = unclear; assert rh.lane_offset(m) == 0.0
    m.laneLineProbs = [0.1, 0.9, 0.9, 0.1]
    for left, right, offset in ((-1.2, 3.2, 1.0), (-1.2, 3.6, 0.0), (-1.4, 0.6, 0.0), (-1.2, 1.4, 0.1), (1.2, -2.4, 0.0)):   # an exit, no lane, lines crossed
      m.laneLines[1].y = [left]; m.laneLines[2].y = [right]; assert rh.lane_offset(m) == pytest.approx(offset)


class TestHoldsTheRoad:
  @pytest.mark.parametrize("side", [LEFT, RIGHT])
  def test_floor(self, side):
    x = lambda now, road, torque=0.8, ahead=0.0: side * run(Handoff(), -side * HARD, side * torque, now=side * now, road=side * road, ahead=side * ahead)
    assert x(0.4, 0.0) == pytest.approx(0.4)                         # the bend the truck is in
    assert x(0.1, 0.6) == pytest.approx(0.6)                          # the road's bend
    assert x(0.1, 0.0, ahead=0.5) == pytest.approx(0.5)               # a bend that is about to begin
    assert x(-0.4, -0.6) == pytest.approx(0.0, abs=1e-6)              # never the other way
    assert x(2.0, 2.0) == pytest.approx(0.8)                          # never more than the controller asks

  def test_log_signs(self):
    class L: actualLateralAccel = 1.0; desiredLateralAccel = 1.2; i = 0.1   # a right bend; torque to the right is negative
    h = Handoff(); seen = {}
    h.update = lambda *a: seen.setdefault("a", a)
    h.apply(True, 5.0, -0.7, L, 0.3, 1.4, 0.9, 0.25, 2.0, 0.4)
    active, hand, steer, now, road, error, ahead, offset = seen["a"]
    assert (active, hand, steer) == (True, 5.0, -0.7)
    need = lambda bend: -(bend - 0.3 + 0.1 + 0.25 * bend / 1.2) / 2.0       # banking, what the integrator and its share of the bend extra carry
    assert (now, road, ahead) == pytest.approx((need(1.0), need(1.2), need(0.9)))
    assert error == pytest.approx(0.2) and offset == 0.4

  @pytest.mark.parametrize("way", [1.0, -1.0])
  @pytest.mark.parametrize("plan, floor", [(0.0, 0.0), (0.5, 0.5), (3.0, 0.9), (-1.0, 0.0)])
  def test_while_faded_the_road_bends_only_as_far_as_the_plan(self, plan, floor, way):
    class L: actualLateralAccel = 0.0; desiredLateralAccel = way; i = 0.0   # way: 1 = to the right
    h = Handoff(); go = lambda hand, slow, k: h.apply(True, way * live(hand, k), -way, L, 0.0, way * slow, way * plan, 0.0, 1.0, 0.0)
    for k in range(100): go(0.0, 0.0, k)
    for k in range(400): go(HARD, 0.9 * k / 399, k)                         # the slow request takes the way back to the lane for a bend
    assert way * h.road == pytest.approx(floor, abs=0.02)
    for k in range(400): go(0.0, 0.9, k)
    assert way * h.road == 0.9 and max(h.faded.values()) == 0.0             # and all of it counts again afterwards

  def test_one_odd_plan_does_not_stick(self):
    class L: actualLateralAccel = 0.0; desiredLateralAccel = 1.0; i = 0.0
    h = Handoff(); go = lambda hand, slow, plan, k: h.apply(True, live(hand, k), -1.0, L, 0.0, slow, plan, 0.0, 1.0, 0.0)
    for k in range(100): go(0.0, 0.0, 0.0, k)
    for k in range(300): x = go(HARD, 0.9 if k >= 50 else 0.0, 0.6 if 200 <= k < 205 else 0.0, k)
    assert 0.0 <= h.road <= 0.08 and abs(x) <= 0.08

  def test_bend_ahead(self):
    yaws = [0.02 * t for t in (10.0 * (i / 32) ** 2 for i in range(33))]    # turning right at 0.02 rad/s
    assert rh.bend_ahead(yaws, 30.0) == pytest.approx(0.6) and rh.bend_ahead([], 30.0) == 0.0
    from openpilot.sunnypilot.modeld_v2.constants import ModelConstants
    assert rh.AHEAD_T == pytest.approx([ModelConstants.T_IDXS[i] for i in rh.AHEAD])


class TestOnlyEverLess:
  def test_random_driving(self):
    rng = random.Random(4); h = Handoff(); hand = torque = now = road = 0.0; held = same = 0
    for i in range(200000):
      if i % 40 == 0:
        hand = rng.choice((0.0, rng.gauss(0, 30), rng.uniform(-400, 400))); now, road = rng.uniform(-1, 1), rng.uniform(-1, 1)
      torque = min(max(torque + rng.gauss(0, 0.02), -1.0), 1.0)
      x = h.update(rng.random() > 0.0005, hand + rng.random(), torque, now, road, rng.gauss(0, 0.5), rng.uniform(-1, 1), rng.gauss(0, 0.5))
      assert abs(x) <= abs(torque) and x * torque >= 0.0
      assert h.holding_back == (x != torque) or abs(x - torque) < 1e-12
      held += x != torque; same += x == torque
    assert held > 20000 and same > 20000

  def test_quiet_hands_change_nothing(self):
    rng = random.Random(5); h = Handoff()
    for _ in range(50000):
      t = rng.uniform(-1, 1)
      assert h.update(True, rng.uniform(-95, 95), t, rng.uniform(-1, 1), rng.uniform(-1, 1), rng.gauss(0, 1), rng.uniform(-1, 1), rng.gauss(0, 1)) == t
      assert not h.holding_back

  @pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
  def test_unusable_numbers_leave_the_controller_alone(self, bad):
    for k in range(7):
      h = Handoff(); run(h, -HARD); args = [-HARD, 0.5, 0.0, 0.0, 0.0, 0.0, 0.0]; args[k] = bad; x = h.update(True, *args)
      assert (x == args[1] or math.isnan(x)) and not h.holding_back
      assert math.isfinite(h.hand) and run(h, 0.0, seconds=3.0) == 0.5


class TestSteeringOff:
  def test_passes_through_and_forgets(self):
    h = Handoff(); run(h, -HARD)
    assert run(h, 0.0, 0.5, 1.0, active=False) == 0.5
    assert h.update(True, 0.0, 0.5, 0.0, 0.0, 0.0) == 0.5    # on again with quiet hands: full strength

  def test_turning_on_against_a_hand_starts_faded(self):
    h = Handoff(); run(h, -HARD, 0.0, 1.0, active=False)
    assert h.update(True, -HARD, 0.5, 0.0, 0.0, 0.0) == pytest.approx(0.0, abs=1e-6)


T1, T2 = rh.AHEAD_T
LEARNED = 1.566  # lateral acceleration per full torque this truck really delivers (fitted on recorded drives)


def way_back(y, vy):
  """Sideways speed the model plans to gain between T1 and T2 on its way back to the lane."""
  v = []
  for n in range(1, int(T2 * 50) + 1):
    vy += (-1.04 * vy - 0.31 * y) * 0.02; y += vy * 0.02
    if n in (int(T1 * 50), int(T2 * 50)): v.append(vy)
  return v[1] - v[0]


GY, GV = way_back(1.0, 0.0), way_back(0.0, 1.0)


def shove(handoff, road, hand, seconds=12.0, warm=10.0):
  """The truck's path (left positive, metres from the lane's centre) and the torque sent, 100 a second from t = 0. A truck
  with a sticking steering rack and 1.566 m/s^2 per full torque, the controller at 2.0 with the bend extra and the stock
  rate limit, and a path that leads back to the lane. road(t): m/s^2; hand(t, y): sensor units, both left positive."""
  dt = 0.01; accel = road(0.0); y = vy = i = h = 0.0; sent = raw = accel / LEARNED; late = [sent] * 16; path = [(0.0, 0.0)] * 6
  moving = 0.0; bs = BendStrength(2.0); bs.slow = -accel; out = []
  for k in range(int((seconds + warm) * 100)):
    t = k * dt - warm; bend = road(max(t, 0.0)); py, pv = path.pop(0); des = bend - 1.04 * pv - 0.31 * py
    h += dt / 0.13 * ((hand(t, y) if t >= 0 else 0.0) - h); reading = live(round(h), k)
    if abs(reading) <= 120 and abs(raw - sent) <= 0.01 and not (handoff and handoff.holding_back):
      i += (des - accel) * 0.3 * dt
    extra = bs.update(True, 35.0, -des, 0.0, LEARNED, False)
    raw = min(max((2 * des - accel + i - extra) / 2.0 + min(max((des - accel) / 0.3, -1), 1) * 0.05, -1), 1)
    if handoff:
      ahead = sum(road(max(t, 0.0) + T1 + (n + 0.5) * (T2 - T1) / 4) for n in range(4)) / 4 + (GY * py + GV * pv) / (T2 - T1)
      class L: actualLateralAccel = -accel; desiredLateralAccel = -des
      L.i = -i; raw = handoff.apply(True, reading, raw, L, 0.0, bs.slow, -ahead, extra, 2.0, y)
    if k % 2 == 0: sent = min(max(raw, sent - 6 / 350), sent + 6 / 350)
    late.append(sent); pull = LEARNED * late.pop(0) + 0.6 * h / 100 - accel; way = math.copysign(1.0, pull)
    moving = way if abs(pull) > 0.173 else 0.0
    if moving: accel += (pull - way * 0.173) / 0.407 * dt
    vy += (accel - bend) * dt; y += vy * dt; path.append((y, vy))
    if t >= 0: out.append((y, sent, h, handoff.faded[LEFT] if handoff else 0.0))
  return out


def far(out): return max(abs(x[0]) for x in out)
def push(units, start, end): return lambda t, y: units if start <= t < end else 0.0


class TestTakeoverSimulation:
  @pytest.mark.parametrize("bend, units, seconds, limit", [(0.0, 150, 1.0, 1.0), (0.0, 150, 2.0, 1.7), (1.0, -150, 1.0, 1.1), (1.0, -150, 2.0, 2.4), (-1.0, 150, 2.0, 2.4),
                                                          (0.0, 200, 2.0, 4.5)])
  def test_less_fight_and_the_truck_comes_back(self, bend, units, seconds, limit):
    stock, new = (shove(h, lambda t: bend, push(units, 0.0, seconds)) for h in (None, Handoff()))
    way = math.copysign(1.0, units); against = lambda o: sum(max(-way * x[1], 0.0) for x in o[:int(seconds * 100)])
    assert against(new) < (0.97 if bend else 0.7) * against(stock)     # in the bend most of it is the bend's
    assert far(new) < limit and abs(new[-1][0]) < 0.6, (far(stock), far(new), new[-1][0])

  def test_a_hard_push_out_of_a_bend_is_the_worst_case(self):
    """6 m out, then full torque and about 3 m past the middle the other way before it settles (stock: 2.8 m and 0.6 m)."""
    y = [x[0] for x in shove(Handoff(), lambda t: 1.0, push(-200, 0.0, 2.0), 30.0)]
    assert -6.5 < min(y) and max(y) < 3.5 and abs(y[-1]) < 1.3

  def test_a_hand_that_rests_after_a_push(self):
    rest = lambda t, y: 200.0 if t < 0.5 else 55.0
    stock, new = (shove(h, lambda t: 0.0, rest) for h in (None, Handoff()))
    assert far(new) < 1.5 and far(new) < far(stock) + 0.9 and new[-1][3] == 0.0

  @pytest.mark.parametrize("units, limit", [(-130, 3.4), (-160, 6.2)])
  def test_a_hand_against_a_bend_that_begins(self, monkeypatch, units, limit):
    entry = lambda t: min(max((t - 1.0) / 1.5, 0.0), 1.0); hand = push(units, 0.7, 2.5)
    new = far(shove(Handoff(), entry, hand)); assert new < limit
    monkeypatch.setattr(rh, "same_side", lambda a, b: 0.0); real = Handoff.apply
    monkeypatch.setattr(Handoff, "apply", lambda self, a, r, s, log, roll, slow, ahead, extra, f, y: real(self, a, r, s, log, roll, slow, 0.0, extra, f, y))
    assert far(shove(Handoff(), entry, hand)) > 1.1 * new            # what the road's bend is there for

  def test_a_driver_who_holds_a_place_beside_the_lane_centre(self):
    """He gets there with less force, and the torque swings only a little more than with stock."""
    hold = lambda t, y: min(max(150.0 * (1.0 * min(t / 1.5, 1.0) - y), -350.0), 350.0)
    stock, new = (shove(h, lambda t: 0.0, hold, 20.0) for h in (None, Handoff()))
    swing = lambda o: max(x[1] for x in o[800:]) - min(x[1] for x in o[800:])
    assert swing(new) < swing(stock) + 0.15
    assert sum(x[2] for x in new[:800]) <= sum(x[2] for x in stock[:800])


class TestController:
  def test_integrator_waits_while_it_yields(self):
    from cereal import car, log
    from opendbc.car.vehicle_model import VehicleModel
    from openpilot.selfdrive.controls.lib.latcontrol_torque import LatControlTorque
    CP, CP_SP, CI = _car("RAM_1500_5TH_GEN")
    lac = LatControlTorque(CP.as_reader(), CP_SP.as_reader(), CI); CS = car.CarState.new_message(); CS.vEgo = HWY
    step = lambda: lac.update(True, CS, VehicleModel(CP), log.LiveParametersData.new_message(), False, 0.5 / HWY ** 2, None, False)[2].i
    assert lac.rampilot_yielding is False
    a = step(); b = step(); assert b > a > 0.0
    lac.rampilot_yielding = True; assert step() == b == step()
    lac.rampilot_yielding = False; assert step() > b


def cycle(c, hand, lat_accel=0.5, seconds=0.01, actual=0.0):
  cc = log = None
  for k in range(int(round(seconds * 100))):
    cs = c.sm["carState"]; cs.vEgo = HWY; cs.steeringTorque = live(hand, k); cs.steeringPressed = abs(hand) > 120
    cs.steeringAngleDeg = math.degrees(c.VM.get_steer_from_curvature(-actual / HWY ** 2, HWY, 0.0))
    c.sm["modelV2"].action.desiredCurvature = lat_accel / HWY ** 2
    cc, log = c.state_control()
  return cc.actuators.torque, log


class TestRunsInControlsd:
  @pytest.mark.parametrize("way", [1.0, -1.0])
  def test_yields_to_the_hand_and_returns(self, monkeypatch, way):
    c = _controls(monkeypatch); stock = _controls(monkeypatch); stock.handoff = None
    kw = dict(lat_accel=way * 0.3)      # asks to the right when positive: torque negative
    assert cycle(c, 0.0, seconds=1.0, **kw)[0] == cycle(stock, 0.0, seconds=1.0, **kw)[0]
    push = way * 200.0                  # left positive: against a pull to the right
    t, log = cycle(c, push, seconds=1.0, **kw); t0, log0 = cycle(stock, push, seconds=1.0, **kw)
    assert t0 * way < -0.2 and abs(t) < 0.75 * abs(t0) and t * t0 > 0
    assert c.LaC.rampilot_yielding and log.output == log0.output    # the drive log keeps what the controller asked for
    i = log.i; assert cycle(c, 0.0, seconds=0.2, **kw)[1].i == pytest.approx(i)
    t, log = cycle(c, 0.0, seconds=4.0, **kw)
    assert t == log.output and not c.LaC.rampilot_yielding

  def test_never_pushes_back_against_a_steady_push(self, monkeypatch):
    c = _controls(monkeypatch); cycle(c, 0.0, 0.0, 2.0)
    x = [cycle(c, 250.0, 0.8, 1.0)[0] for _ in range(8)]                    # 8 s on a straight road; the request pulls to the right
    assert c.bend_strength.slow > 0.7 and max(abs(t) for t in x) < 0.03      # the slow request has taken it for a bend by now
    assert cycle(c, 0.0, 0.8, 2.0)[0] < -0.5                                # and afterwards it is back

  @pytest.mark.parametrize("changing", [False, True])
  def test_the_lane_centre_counts_outside_a_lane_change(self, monkeypatch, changing):
    from cereal import log
    c = _controls(monkeypatch); cycle(c, 0.0, 0.0, 2.0); m = c.sm["modelV2"]
    m.init("laneLines", 4); m.laneLineProbs = [0.1, 0.9, 0.9, 0.1]; m.laneLines[1].y = [-1.0]; m.laneLines[2].y = [2.6]   # 0.8 m left of the middle
    if changing: m.meta.laneChangeState = log.LaneChangeState.laneChangeStarting
    t, l = cycle(c, 250.0, 0.6, 2.0)
    assert t / l.output == pytest.approx(0.0 if changing else rh.FAR_KEPT, abs=0.02)

  def test_a_hand_helping_along_changes_nothing(self, monkeypatch):
    c = _controls(monkeypatch); stock = _controls(monkeypatch); stock.handoff = None
    assert cycle(c, -200.0, seconds=2.0)[0] == cycle(stock, -200.0, seconds=2.0)[0]

  @pytest.mark.parametrize("learned", [2.0, 1.566])
  def test_keeps_the_road_bend(self, monkeypatch, learned):
    c = _controls(monkeypatch); c.sm["liveTorqueParameters"].latAccelFactorFiltered = learned
    cycle(c, 0.0, 1.0, 12.0, actual=1.0); asked = cycle(c, 0.0, 1.0, actual=1.0)[0]
    t, log = cycle(c, 250.0, 1.0, 2.0, actual=0.2)                    # pushed left out of a right bend
    assert t <= asked * 0.97 < 0.0 and abs(t) < abs(log.output)       # still all the bend takes, the extra included

  @pytest.mark.parametrize("changing", [False, True])
  def test_the_bend_ahead_counts_in_a_lane_change_too(self, monkeypatch, changing):
    from cereal import log
    c = _controls(monkeypatch); cycle(c, 250.0, 0.0, 1.0); m = c.sm["modelV2"]
    m.orientation.z = [0.8 / HWY * 10.0 * (i / 32) ** 2 for i in range(33)]     # 0.8 m/s^2 to the right all along the plan
    if changing: m.meta.laneChangeState = log.LaneChangeState.laneChangeStarting
    assert cycle(c, 250.0, 0.8, 0.3)[0] == pytest.approx(-0.4, abs=0.05)
    m.orientation.z = []                                              # without a plan: only what is left of the slow one
    assert cycle(c, 250.0, 0.8, 0.01)[0] > -0.3

  def test_off_with_steering_or_neural_network(self, monkeypatch):
    c = _controls(monkeypatch); cycle(c, 200.0, 0.3, 1.0); assert c.LaC.rampilot_yielding
    c.sm["selfdriveState"].active = False
    assert cycle(c, 200.0, 0.3)[0] == 0.0 and not c.LaC.rampilot_yielding
    c.sm["selfdriveState"].active = True
    monkeypatch.setattr(type(c.LaC.extension), "_nnlc_enabled", property(lambda self: True))
    monkeypatch.setattr(c.LaC.extension, "update", lambda *a: (a[5], a[-1]))
    t, log = cycle(c, 200.0, 0.3, 1.0)
    assert t == log.output and not c.LaC.rampilot_yielding

  @pytest.mark.parametrize("name", ["TOYOTA_RAV4", "HONDA_CIVIC", "RAM_HD_5TH_GEN"])
  def test_other_cars_run_without_it(self, monkeypatch, name):
    c = _controls(monkeypatch, name); assert c.handoff is None
    cycle(c, 200.0); assert not getattr(c.LaC, "rampilot_yielding", False)


class TestWiring:
  src = (ROOT / "selfdrive/controls/controlsd.py").read_text(encoding="utf-8").replace("\r\n", "\n")

  def test_once_after_the_controller_and_before_the_torque_is_sent(self):
    body = self.src.split("def state_control(self):")[1].split("def publish(")[0]
    assert body.count("self.handoff.apply(") == 1
    assert body.index("self.LaC.update(") < body.index("self.handoff.apply(") < body.index("actuators.torque = float(steer)")
    call = re.sub(r"\s+", " ", body.split("self.handoff.apply(")[1].split("self.LaC.rampilot_yielding")[0])
    assert call.startswith("CC.latActive and not self.LaC.extension._nnlc_enabled, CS.steeringTorque, steer, lac_log, "
                           "lp.roll * ACCELERATION_DUE_TO_GRAVITY, self.bend_strength.slow, ahead, self.LaC.rampilot_bend_ff, "
                           "self.LaC.torque_params.latAccelFactor, 0.0 if in_lane_change else rampilot_handoff.lane_offset(model_v2))")

  def test_override_threshold_and_limits_are_stock(self):
    from opendbc.car.chrysler.values import STEER_THRESHOLD, CarControllerParams
    CP, _, _ = _car("RAM_1500_5TH_GEN"); p = CarControllerParams(CP)
    assert (STEER_THRESHOLD, p.STEER_MAX, p.STEER_DELTA_UP, p.STEER_DELTA_DOWN, p.STEER_ERROR_MAX) == (120, 350, 6, 6, 80)

  def test_unit(self):
    assert [unit(x, 1.0, 3.0) for x in (0.0, 1.0, 2.0, 3.0, 9.0)] == [0.0, 0.0, 0.5, 1.0, 1.0]
