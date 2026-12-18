"""RamPilot lane-change ceiling: during a lane change the push toward the new lane is held to 0.5 m/s^2 past the road
and builds no faster than 0.8 m/s^3; the push back is never limited; a bend toward the new lane is followed in full.
The rule and the lane-line reading run without cereal; the controlsd parts need the compiled messaging library."""
import math
import random
import re
from pathlib import Path

import pytest

from openpilot.selfdrive.controls.lib import rampilot_lc_ceiling as rlc
from openpilot.selfdrive.controls.lib.rampilot_lc_ceiling import (LaneChangeCeiling, road_curvature, road_curvatures,
                                                                   LC_LEFT, LC_NONE, LC_RIGHT, IDLE, HOLDING, LIFTING)

ROOT = Path(__file__).resolve().parents[4]
V = 30.0
DT = rlc.DT_CTRL
X = [192.0 * (i / 32) ** 2 for i in range(33)]        # modelV2 lane-line distances
STRAIGHT = (0.0, 0.0)


class Line:
  def __init__(self, y, x=X):
    self.x, self.y = list(x), list(y)


def lines(k_near, k_far=None, offsets=(-5.4, -1.8, 1.8, 5.4), bend_from=None):
  """Four lane lines of curvature k (1/m, + right); with bend_from, straight up to that distance and bending after it."""
  out = []
  for o in offsets:
    if bend_from is None:
      out.append(Line([o + 0.5 * k_near * x * x for x in X]))
    else:
      out.append(Line([o + (0.5 * k_far * (x - bend_from) ** 2 if x > bend_from else 0.0) for x in X]))
  return out


def acc(curv, v=V):
  return curv * v * v


def curv(a, v=V):
  return a / (v * v)


class TestRoadReading:
  @pytest.mark.parametrize("a", [0.0, 0.3, -0.3, 1.2])
  def test_reads_the_bend_of_the_lines_exactly(self, a):
    near, far = road_curvatures(lines(curv(a)), [0.9, 0.9, 0.9, 0.9])
    assert acc(near) == pytest.approx(a, abs=1e-9) and acc(far) == pytest.approx(a, abs=1e-9)

  def test_unconfident_lines_are_left_out(self):
    ls = lines(curv(0.4)); ls[0] = Line([5.0 + 0.002 * x * x for x in X])   # a wild outer line
    assert acc(road_curvature(ls, [0.2, 0.9, 0.9, 0.1])) == pytest.approx(0.4, abs=1e-9)
    assert math.isnan(road_curvature(ls, [0.49, 0.3, 0.1, 0.0]))

  def test_probability_weighted(self):
    a = lines(curv(0.2)); b = lines(curv(0.6))
    got = road_curvature([a[0], b[1]], [0.6, 0.9])
    assert acc(got) == pytest.approx((0.2 * 0.6 + 0.6 * 0.9) / 1.5, abs=1e-9)

  def test_far_sees_a_bend_that_starts_beyond_the_near_stretch(self):
    near, far = road_curvatures(lines(0.0, curv(0.5), bend_from=70.0), [0.9] * 4)
    assert abs(acc(near)) < 1e-9 and acc(far) > 0.15

  @pytest.mark.parametrize("bad", [None, [], [Line([0.0] * 5)], [Line([math.nan] * 33)], [object()]])
  def test_bad_input_is_nan(self, bad):
    assert math.isnan(road_curvature(bad, [0.9]))

  def test_garbage_probability_is_nan(self):
    assert math.isnan(road_curvature(lines(0.0), None)) and math.isnan(road_curvature(lines(0.0), ["x"] * 4))


def run(c, requests, side, in_lc, v=V, road=STRAIGHT):
  """Feed a request sequence (m/s^2) through the ceiling; returns the sent requests (m/s^2)."""
  out = []
  for k, a in enumerate(requests):
    lc = in_lc(k) if callable(in_lc) else in_lc
    vv = v(k) if callable(v) else v
    rd = road(k) if callable(road) else road
    out.append(acc(c.update(lc, vv, side if lc else LC_NONE, curv(a, vv), (curv(rd[0], vv), curv(rd[1], vv)), DT), vv))
  return out


def lane_change(side, peak=0.9, ramp=1.5, hold=1.0, back=1.5, base=0.0, before=1.0, after=2.0):
    """A model request: base, then a push toward the side up to `peak`, then a push back; with the lane-change flag."""
    seq = []
    n0, n1, n2, n3 = int(before / DT), int(ramp / DT), int(hold / DT), int(back / DT)
    seq += [base] * n0
    seq += [base + side * peak * (k + 1) / n1 for k in range(n1)]
    seq += [base + side * peak] * n2
    seq += [base + side * peak * (1 - 1.6 * (k + 1) / n3) for k in range(n3)]   # steers back past the road
    seq += [base - side * 0.6 * peak * (1 - (k + 1) / n3) for k in range(n3)]
    seq += [base] * int(after / DT)
    flag = (n0, n0 + n1 + n2 + 2 * n3)
    return seq, (lambda k: flag[0] <= k < flag[1])


def warm(c, road=STRAIGHT, v=V, request=0.0, seconds=2.0):
  for _ in range(int(seconds / DT)):
    c.update(False, v, LC_NONE, curv(request, v), (curv(road[0], v), curv(road[1], v)), DT)


class TestCeiling:
  def test_settings(self):
    assert (rlc.CAP, rlc.BUILD, rlc.RELEASE, rlc.START_V, rlc.STOP_V) == (0.5, 0.8, 2.5, 25.0, 20.0)
    with pytest.raises(ValueError):
      LaneChangeCeiling(build=3.0, release=2.5)

  def test_outside_lane_changes_identical_to_the_bit(self):
    c = LaneChangeCeiling(); rng = random.Random(1)
    for _ in range(3000):
      k = rng.uniform(-0.004, 0.004)
      assert c.update(False, rng.uniform(0, 40), LC_NONE, k, (rng.uniform(-1e-3, 1e-3), math.nan)) == k
    assert c.state == IDLE

  @pytest.mark.parametrize("side", [LC_RIGHT, LC_LEFT])
  def test_push_held_to_the_cap_and_built_gently(self, side):
    c = LaneChangeCeiling(); warm(c)
    req, flag = lane_change(side)
    out = run(c, req, side, flag)
    push = [o * side for o in out]
    assert max(push) == pytest.approx(rlc.CAP, abs=1e-9)
    rises = [(b - a) / DT for a, b in zip(push, push[1:], strict=False) if b > a]
    assert max(rises) <= rlc.BUILD + 1e-6                            # the request itself builds at 0.6 m/s^3 here
    held = [(o, r) for o, r in zip(out, req, strict=True) if abs(o - r) > 1e-12]
    assert len(held) > 100 and all(abs(o) < abs(r) and o * r > 0 for o, r in held)   # only ever less push, same side

  @pytest.mark.parametrize("side", [LC_RIGHT, LC_LEFT])
  def test_push_back_passes_untouched(self, side):
    c = LaneChangeCeiling(); warm(c)
    req, flag = lane_change(side)
    out = run(c, req, side, flag)
    for o, r in zip(out, req, strict=True):
      if r * side <= 0.0:
        assert o == pytest.approx(r, abs=1e-12)

  def test_always_between_the_road_and_the_request(self):
    rng = random.Random(5)
    for trial in range(40):
      c = LaneChangeCeiling(); side = rng.choice([LC_RIGHT, LC_LEFT]); warm(c)
      req, flag = lane_change(side, peak=rng.uniform(0.2, 1.1), base=rng.uniform(-0.3, 0.3))
      req = [r + rng.gauss(0, 0.05) for r in req]
      out = run(c, req, side, flag)
      for o, r in zip(out, req, strict=True):
        assert o == pytest.approx(r, abs=1e-12) or (o - r) * side < 0.0   # never more toward the new lane than asked

  def test_gentle_lane_change_is_not_touched(self):
    c = LaneChangeCeiling(); warm(c)
    req, flag = lane_change(LC_RIGHT, peak=0.45, ramp=2.5)
    assert run(c, req, LC_RIGHT, flag) == pytest.approx(req, abs=1e-12)

  def test_measured_from_the_bend_the_truck_was_in(self):
    c = LaneChangeCeiling(); warm(c, road=(0.4, 0.4), request=0.4, seconds=4.0)
    req, flag = lane_change(LC_RIGHT, base=0.4)
    out = run(c, req, LC_RIGHT, flag, road=(0.4, 0.4))
    assert max(out) == pytest.approx(0.4 + rlc.CAP, abs=1e-3)

  def test_bend_toward_the_new_lane_is_followed_in_full(self):
    c = LaneChangeCeiling(); warm(c)
    req, flag = lane_change(LC_RIGHT, peak=0.5)
    n = len(req)
    bend = [min(0.6, max(0.0, (k - 150) * DT * 0.6)) for k in range(n)]     # the road bends right from 1.5 s in
    req = [r + b for r, b in zip(req, bend, strict=True)]
    out = run(c, req, LC_RIGHT, flag, road=lambda k: (bend[k], bend[min(k + 200, n - 1)]))
    # The bend itself is never held back. Where the bend and the lane change build together (0.6 + 0.33 m/s^3), the
    # build limit (0.8 m/s^3) trails the request by a few hundredths for half a second.
    assert max(r - o for r, o in zip(req, out, strict=True)) < 0.08
    assert max(o for o in out) == pytest.approx(max(req), abs=0.01)

  def test_the_road_baseline_never_tightens(self):
    c = LaneChangeCeiling(); warm(c)
    req, flag = lane_change(LC_RIGHT, peak=1.0, hold=3.0)
    road = lambda k: (0.3, 0.3) if 150 <= k < 250 else (0.0, 0.0)   # the lines read a bend for a second, then not
    out = run(c, req, LC_RIGHT, flag, road=road)
    held = out[260:540]                                    # the request stays at 1.0 here; the lines go back to straight
    assert all(b >= a - 1e-12 for a, b in zip(held, held[1:], strict=False))
    assert held[-1] > rlc.CAP + 0.2

  def test_lane_lines_gone_through_the_middle_are_bridged(self):
    c = LaneChangeCeiling(); warm(c)
    req, flag = lane_change(LC_RIGHT)
    road = lambda k: (math.nan, math.nan) if 200 <= k < 500 else STRAIGHT      # 3 s without confident lines
    out = run(c, req, LC_RIGHT, flag, road=road)
    assert max(out) == pytest.approx(rlc.CAP, abs=1e-9)

  def test_lane_lines_gone_too_long_hands_back(self):
    c = LaneChangeCeiling(); warm(c)
    req, flag = lane_change(LC_RIGHT, hold=5.0)
    gone = int(rlc.ROAD_LOST_S / DT) + 1
    road = lambda k: (math.nan, math.nan) if k >= 150 else STRAIGHT
    out = run(c, req, LC_RIGHT, flag, road=road)
    k_lift = 150 + gone
    assert c.state == IDLE
    assert out[k_lift + 200] == pytest.approx(req[k_lift + 200], abs=1e-12)

  def test_hands_back_gently_after_the_tail(self):
    c = LaneChangeCeiling(); warm(c)
    n = 1000
    req = [0.0] * 100 + [0.9] * (n - 100)                  # the model keeps asking after the flag clears
    out = run(c, req, LC_RIGHT, lambda k: 100 <= k < 400)
    jumps = [(b - a) / DT for a, b in zip(out, out[1:], strict=False)]
    assert max(jumps) <= rlc.RELEASE + 1e-6
    k_tail = 400 + int(rlc.TAIL_S / DT)
    assert all(o == pytest.approx(rlc.CAP, abs=1e-9) for o in out[300:k_tail - 1])
    assert out[-1] == pytest.approx(0.9, abs=1e-12) and c.state == IDLE

  @pytest.mark.parametrize("why", ["slow", "side", "lift_above", "pause"])
  def test_hands_back(self, why):
    c = LaneChangeCeiling(); warm(c)
    req = [0.0] * 50 + [min(0.9, k * 0.01) for k in range(400)]
    side = LC_RIGHT
    v = (lambda k: V if k < 250 else 19.0) if why == "slow" else V
    if why == "lift_above":
      req = [0.0] * 50 + [min(1.6, k * 0.02) for k in range(400)]
    out = []
    for k, a in enumerate(req):
      vv = v(k) if callable(v) else v
      d = LC_LEFT if (why == "side" and k >= 250) else side
      if why == "pause" and k == 250:
        c.pause(True); out.append(a); continue
      out.append(acc(c.update(k >= 50, vv, d, curv(a, vv), (0.0, 0.0), DT), vv))
    assert out[-1] == pytest.approx(req[-1], abs=1e-9) and c.state == IDLE

  def test_pause_passes_at_once_and_a_lane_change_under_way_is_left_alone(self):
    c = LaneChangeCeiling(); warm(c)
    out = run(c, [0.0] * 10 + [0.9] * 100, LC_RIGHT, lambda k: k >= 10)
    assert c.state == HOLDING and out[-1] < 0.9
    c.pause(True)
    assert c.state == IDLE
    out = run(c, [0.9] * 200, LC_RIGHT, True)              # steering back on, same lane change
    assert out == pytest.approx([0.9] * 200, abs=1e-12) and c.state == IDLE

  def test_below_56_mph_at_the_start_nothing_changes(self):
    c = LaneChangeCeiling(); warm(c, v=24.0)
    req, flag = lane_change(LC_RIGHT)
    assert run(c, req, LC_RIGHT, flag, v=24.0) == pytest.approx(req, abs=1e-12)

  def test_without_a_confident_line_at_the_start_nothing_changes(self):
    c = LaneChangeCeiling()
    for _ in range(100):
      c.update(False, V, LC_NONE, 0.0, (math.nan, math.nan))
    req, flag = lane_change(LC_RIGHT)
    assert run(c, req, LC_RIGHT, flag, road=(math.nan, math.nan)) == pytest.approx(req, abs=1e-12)

  def test_unknown_side_is_not_held(self):
    c = LaneChangeCeiling(); warm(c)
    req, flag = lane_change(LC_RIGHT)
    assert run(c, req, LC_NONE, flag) == pytest.approx(req, abs=1e-12)

  @pytest.mark.parametrize("bad", [math.nan, math.inf])
  def test_bad_request_passes_and_resets(self, bad):
    c = LaneChangeCeiling(); warm(c)
    run(c, [0.0] * 10 + [0.9] * 100, LC_RIGHT, lambda k: k >= 10)
    out = c.update(True, V, LC_RIGHT, bad, STRAIGHT)
    assert (math.isnan(out) if math.isnan(bad) else out == bad) and c.state == IDLE

  def test_the_baseline_is_the_road_before_the_lane_change(self):
    c = LaneChangeCeiling(); warm(c, request=0.2, seconds=10.0)
    run(c, [0.9] * 300, LC_RIGHT, True)                    # a step: none of it may count as road
    assert acc(c.base()) == pytest.approx(0.2, abs=1e-4)

  def test_states_are_distinct(self):
    assert len({IDLE, HOLDING, LIFTING}) == 3


def _controls(monkeypatch, name="RAM_1500_5TH_GEN"):
  from openpilot.selfdrive.controls.lib.tests.test_rampilot_bend_strength import _controls as controls
  return controls(monkeypatch, name)


def _set_lines(msg, a, v=V):
  msg.init("laneLines", 4)
  for i, o in enumerate((-5.4, -1.8, 1.8, 5.4)):
    msg.laneLines[i].x = X
    msg.laneLines[i].y = [o + 0.5 * (a / v ** 2) * x * x for x in X]
  msg.laneLineProbs = [0.5, 0.95, 0.95, 0.5]


class TestRunsInControlsd:
  def test_built_for_the_ram_1500_only(self, monkeypatch):
    assert _controls(monkeypatch).lc_ceiling is not None
    for name in ("RAM_HD_5TH_GEN", "TOYOTA_RAV4"):
      assert _controls(monkeypatch, name).lc_ceiling is None

  def test_a_lane_change_in_the_real_loop(self, monkeypatch):
    from cereal import log
    c = _controls(monkeypatch); stock = _controls(monkeypatch)
    stock.lc_ceiling = None
    peaks = []
    for ctl in (c, stock):
      m = ctl.sm["modelV2"]; _set_lines(m, 0.0)
      ctl.sm["carState"].vEgo = V
      for k in range(800):
        in_lc = 100 <= k < 600
        m.meta.laneChangeState = log.LaneChangeState.laneChangeStarting if in_lc else log.LaneChangeState.off
        m.meta.laneChangeDirection = log.LaneChangeDirection.right if in_lc else log.LaneChangeDirection.none
        m.action.desiredCurvature = curv(min(0.9, max(0.0, (k - 100) * 0.01)) if k < 450 else 0.0)
        ctl.sm["carState"].steeringAngleDeg = math.degrees(ctl.VM.get_steer_from_curvature(-ctl.desired_curvature, V, 0.0))
        ctl.state_control()
        peaks.append((ctl is c, acc(ctl.desired_curvature)))
    mine = max(p for is_c, p in peaks if is_c); theirs = max(p for is_c, p in peaks if not is_c)
    assert mine == pytest.approx(rlc.CAP, abs=0.02) and theirs > 0.85

  def test_steering_off_pauses_it(self, monkeypatch):
    c = _controls(monkeypatch)
    c.sm["selfdriveState"].active = False
    c.state_control()
    assert c.lc_ceiling.state == IDLE


class TestWiring:
  src = (ROOT / "selfdrive/controls/controlsd.py").read_text(encoding="utf-8").replace("\r\n", "\n")

  def test_built_only_when_it_applies(self):
    assert "self.lc_ceiling = rampilot_lc_ceiling.LaneChangeCeiling() if rampilot_lc_ceiling.applies(self.CP) else None" \
      in self.src

  def test_after_the_smoother_before_the_stock_clip(self):
    body = self.src.split("def state_control(self):")[1].split("def publish(")[0]
    i_smooth = body.index("self.lc_smoother.update(")
    i_ceil = body.index("self.lc_ceiling.update(")
    i_clip = body.index("clip_curvature(")
    assert i_smooth < i_ceil < i_clip
    assert body.count("self.lc_ceiling.update(") == 1 and body.count("self.lc_ceiling.pause(") == 1
    call = re.sub(r"\s+", " ", body.split("self.lc_ceiling.update(")[1].split(")")[0])
    assert call == "in_lane_change, CS.vEgo, lc_side, new_desired_curvature, road"
    assert "rampilot_lc_ceiling.road_curvatures(model_v2.laneLines, model_v2.laneLineProbs)" in body

  def test_pause_sits_with_the_smoother_pause(self):
    body = self.src.split("def state_control(self):")[1].split("def publish(")[0]
    els = body.split("self.lc_smoother.pause(in_lane_change, lc_side)")[1].split("self.desired_curvature, curvature_limited")[0]
    assert "self.lc_ceiling.pause(in_lane_change)" in els
