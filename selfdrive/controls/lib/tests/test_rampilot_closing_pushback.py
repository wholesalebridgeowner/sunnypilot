"""RamPilot: the soft push back applies only to the part of a small error the truck is already closing (offline candidate)."""
import math
import random

import pytest

from openpilot.selfdrive.controls.lib import rampilot_closing_pushback as rcp
from openpilot.selfdrive.controls.lib import rampilot_soft_pushback as rsp
from openpilot.selfdrive.controls.lib.rampilot_closing_pushback import ClosingGate, p_share

HWY = 30.0
DT = rcp.DT


def _ramp(gate, start, rate, error, n):
  """Feed a measured turn moving at `rate` m/s^3 for n cycles, with a fixed error; return the last share."""
  m, share = start, 0.0
  for _ in range(n):
    share = gate.update(True, m, error)
    m += rate * DT
  return share


class TestGate:
  def test_first_cycle_is_stock(self):
    assert ClosingGate().update(True, 0.3, 0.2) == 0.0

  def test_standing_truck_is_stock(self):
    g = ClosingGate()
    assert _ramp(g, 0.1, 0.0, 0.2, 300) == 0.0

  def test_closing_fast_takes_the_whole_error(self):
    g = ClosingGate()
    assert _ramp(g, 0.0, 1.0, 0.2, 300) == 1.0                # 1 m/s^3 x 0.5 s = 0.5 >= 0.2

  def test_moving_away_is_stock(self):
    g = ClosingGate()
    assert _ramp(g, 0.0, 1.0, -0.2, 300) == 0.0
    g = ClosingGate()
    assert _ramp(g, 0.0, -1.0, 0.2, 300) == 0.0

  def test_partial_closing_is_the_share_it_closes_within_the_horizon(self):
    g = ClosingGate()
    share = _ramp(g, 0.0, 0.2, 0.2, 600)                      # 0.2 x 0.5 = 0.1 of 0.2
    assert share == pytest.approx(0.5, abs=1e-3)
    assert g.rate == pytest.approx(0.2, abs=1e-3)

  def test_rate_filter_settles_like_a_first_order_low_pass(self):
    g = ClosingGate()
    _ramp(g, 0.0, 1.0, 10.0, 1 + int(round(1 / (2 * math.pi * rcp.RATE_HZ) / DT)))
    assert 0.55 < g.rate < 0.70                               # about 1 - 1/e after one time constant

  def test_tiny_error_is_stock(self):
    g = ClosingGate()
    assert _ramp(g, 0.0, 1.0, 0.5 * rcp.MIN_ERROR, 300) == 0.0

  def test_a_jump_in_the_reading_gets_no_credit_and_restarts_the_rate(self):
    g = ClosingGate()
    _ramp(g, 0.0, 1.0, 0.2, 300)
    assert g.update(True, g.prev + rcp.MAX_RATE * DT * 1.5, 0.2) == 0.0
    assert g.rate == 0.0

  @pytest.mark.parametrize("bad", [None, "x", float("nan"), float("inf"), -float("inf")])
  def test_bad_numbers_are_stock_and_reset(self, bad):
    g = ClosingGate()
    _ramp(g, 0.0, 1.0, 0.2, 300)
    assert g.update(True, bad, 0.2) == 0.0 and g.prev is None and g.rate == 0.0
    g2 = ClosingGate()
    _ramp(g2, 0.0, 1.0, 0.2, 300)
    assert g2.update(True, 0.1, bad) == 0.0 and g2.prev is None

  def test_inactive_resets(self):
    g = ClosingGate()
    _ramp(g, 0.0, 1.0, 0.2, 300)
    assert g.update(False, 0.1, 0.2) == 0.0 and g.prev is None and g.rate == 0.0 and g.share == 0.0
    assert g.update(True, 0.1, 0.2) == 0.0                     # and starts over

  def test_share_always_between_0_and_1(self):
    rng = random.Random(5)
    g = ClosingGate()
    for _ in range(20000):
      s = g.update(rng.random() > 0.01, rng.uniform(-3, 3) if rng.random() > 0.5 else g.prev or 0.0, rng.uniform(-1, 1))
      assert 0.0 <= s <= 1.0

  def test_settings(self):
    assert (rcp.T_AHEAD, rcp.RATE_HZ, rcp.DT, rcp.MAX_RATE) == (0.5, 2.0, 0.01, 20.0)


class TestShare:
  @pytest.mark.parametrize("soft, closing, want", [(0.5, 0.0, 1.0), (0.5, 1.0, 0.5), (0.5, 0.5, 0.75), (1.0, 1.0, 1.0),
                                                   (0.5, -1.0, 1.0), (0.5, 2.0, 0.5)])
  def test_values(self, soft, closing, want):
    assert p_share(soft, closing) == pytest.approx(want)

  @pytest.mark.parametrize("bad", [None, "x", float("nan"), float("inf")])
  def test_bad_numbers_are_stock(self, bad):
    assert p_share(bad, 0.5) == 1.0 and p_share(0.5, bad) == 1.0

  def test_never_below_the_soft_share_never_above_stock(self):
    rng = random.Random(9)
    for _ in range(5000):
      soft, closing = rng.uniform(0.5, 1.0), rng.uniform(-0.5, 1.5)
      assert soft - 1e-12 <= p_share(soft, closing) <= 1.0


def _car(name):
  from openpilot.selfdrive.controls.lib.tests.test_rampilot_bend_strength import _car as car
  return car(name)


@pytest.fixture
def trio():
  """The real controller for the Ram 1500 three times: stock, 4fd26a0's soft push back on every small error, and this."""
  from cereal import car, log
  from opendbc.car.vehicle_model import VehicleModel
  from openpilot.selfdrive.controls.lib.latcontrol_torque import LatControlTorque
  CP, CP_SP, CI = _car("RAM_1500_5TH_GEN")
  stock, soft, closing = (LatControlTorque(CP.as_reader(), CP_SP.as_reader(), CI) for _ in range(3))
  soft.rampilot_soft = closing.rampilot_soft = True
  soft.rampilot_closing.update = lambda *a, **k: 1.0          # 4fd26a0: the soft share on the whole error
  return stock, soft, closing, VehicleModel(CP), log.LiveParametersData.new_message(), car.CarState.new_message()


def _angle_for(VM, lat_accel, v):
  return math.degrees(VM.get_steer_from_curvature(-lat_accel / v ** 2, v, 0.0))


def _step(lac, VM, params, CS, v, want, have):
  CS.vEgo = v
  CS.steeringAngleDeg = _angle_for(VM, have, v)
  torque, _, log = lac.update(True, CS, VM, params, False, want / v ** 2, None, False)
  return -torque, log


class TestController:
  def test_standing_small_error_gets_the_stock_push_back(self, trio):
    stock, soft, closing, VM, params, CS = trio
    for _ in range(100):
      t0, l0 = _step(stock, VM, params, CS, HWY, 0.2, 0.0)
      t1, l1 = _step(soft, VM, params, CS, HWY, 0.2, 0.0)
      t2, l2 = _step(closing, VM, params, CS, HWY, 0.2, 0.0)
    assert l2.p == pytest.approx(l0.p, rel=1e-9) and l1.p == pytest.approx(0.5 * l0.p, rel=1e-9)
    assert t2 == pytest.approx(t0, abs=1e-12)

  def test_truck_already_closing_gets_the_soft_push_back(self, trio):
    stock, soft, closing, VM, params, CS = trio
    have = 0.0
    for _ in range(100):                                        # the turn rises toward 0.25 at 1 m/s^3
      have = min(have + 0.01, 0.25)
      _, l0 = _step(stock, VM, params, CS, HWY, 0.3, have)
      _, l1 = _step(soft, VM, params, CS, HWY, 0.3, have)
      _, l2 = _step(closing, VM, params, CS, HWY, 0.3, have)
      if have < 0.2:
        last = (l0.p, l1.p, l2.p)
    p0, p1, p2 = last
    assert p2 == pytest.approx(p1, rel=1e-6)                    # closing the whole error: as 4fd26a0

  def test_proportional_part_always_between_4fd26a0_and_stock(self, trio):
    stock, soft, closing, VM, params, CS = trio
    rng = random.Random(4)
    have, want = 0.0, 0.0
    for k in range(4000):
      if k % 50 == 0:
        want = rng.uniform(-0.6, 0.6)
      have += max(min(want - have, 0.02), -0.02) * rng.uniform(0.0, 1.5)
      v = rng.choice([HWY, 22.0, 30.0])
      _, l0 = _step(stock, VM, params, CS, v, want, have)
      _, l1 = _step(soft, VM, params, CS, v, want, have)
      _, l2 = _step(closing, VM, params, CS, v, want, have)
      lo, hi = sorted((l0.p, l1.p))
      assert lo - 1e-12 <= l2.p <= hi + 1e-12
      assert l2.i == l0.i and l2.f == l0.f and l2.error == l0.error   # integrator, feed-forward, logged error as stock

  def test_change_never_larger_than_the_soft_push_backs_bound(self, trio):
    stock, soft, closing, VM, params, CS = trio
    rng = random.Random(12)
    worst = 0.0
    for _ in range(3000):
      v = rng.uniform(15.0, 40.0)
      want, have = rng.uniform(-1.5, 1.5), rng.uniform(-1.5, 1.5)
      d = abs(_step(closing, VM, params, CS, v, want, have)[0] - _step(stock, VM, params, CS, v, want, have)[0])
      worst = max(worst, d)
    assert worst <= rsp.MAX_CHANGE / 2.0 + 1e-6                 # torque units at the fixed factor 2.0

  @pytest.mark.parametrize("v", [5.0, 12.0, 17.9])
  def test_low_speed_is_stock(self, trio, v):
    stock, soft, closing, VM, params, CS = trio
    have = 0.0
    for _ in range(50):
      have += 0.01
      t0, _ = _step(stock, VM, params, CS, v, 0.3, have)
      t2, _ = _step(closing, VM, params, CS, v, 0.3, have)
      assert t2 == t0

  def test_inactive_is_zero_and_starts_the_gate_over(self, trio):
    stock, soft, closing, VM, params, CS = trio
    have = 0.0
    for _ in range(100):
      have += 0.01
      _step(closing, VM, params, CS, HWY, 0.3, have)
    torque, _, log = closing.update(False, CS, VM, params, False, 0.001, None, False)
    assert torque == 0.0 and not log.active
    assert closing.rampilot_closing.prev is None and closing.rampilot_closing.rate == 0.0

  @pytest.mark.parametrize("want", [6.0, -6.0])
  def test_full_torque_limit_and_warning_unchanged(self, trio, want):
    stock, soft, closing, VM, params, CS = trio
    for _ in range(300):
      t, _ = _step(closing, VM, params, CS, HWY, want, 0.0)
    assert abs(t) == pytest.approx(closing.steer_max) and abs(t) <= closing.steer_max + 1e-9
    assert closing.sat_count > 0.0


def _controls(monkeypatch, name="RAM_1500_5TH_GEN"):
  from openpilot.selfdrive.controls.lib.tests.test_rampilot_bend_strength import _controls as controls
  return controls(monkeypatch, name)


class TestRunsInControlsd:
  def test_standing_wobble_gets_the_stock_push_back_in_the_real_loop(self, monkeypatch):
    c = _controls(monkeypatch); stock = _controls(monkeypatch)
    stock.LaC.rampilot_soft = False
    out = []
    for ctl in (c, stock):
      ctl.sm["carState"].vEgo = HWY
      ctl.sm["carState"].steeringAngleDeg = 0.0
      ctl.sm["modelV2"].action.desiredCurvature = 0.15 / HWY ** 2
      for _ in range(50):
        cc, lac_log = ctl.state_control()
      out.append((cc.actuators.torque, lac_log.p))
    assert out[0][1] == pytest.approx(out[1][1], rel=1e-9)

  def test_gate_is_built_with_the_controller(self, monkeypatch):
    c = _controls(monkeypatch)
    assert isinstance(c.LaC.rampilot_closing, ClosingGate)
