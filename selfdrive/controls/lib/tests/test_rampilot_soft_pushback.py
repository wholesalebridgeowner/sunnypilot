"""RamPilot soft push-back: 70 % of the proportional push back for small lane-centring errors from about 65 mph, 128 % (with
the 0.78 push share: full) from about 45 to 55 mph, stock from 0.8 m/s^2 and below about 40 mph. The rule itself, the real torque controller built for the Ram 1500, the wiring in controlsd, and
the real controlsd.state_control on made-up messages (skipped where the compiled messaging library is missing)."""
import math
import random
import re
from pathlib import Path

import pytest

from openpilot.selfdrive.controls.lib import rampilot_soft_pushback as rsp
from openpilot.selfdrive.controls.lib.rampilot_soft_pushback import p_scale

ROOT = Path(__file__).resolve().parents[4]
HWY = 30.0


class TestRule:
  @pytest.mark.parametrize("err, share", [(0.0, 0.7), (0.1, 0.7), (0.3, 0.7), (0.55, 0.85), (0.8, 1.0), (2.0, 1.0)])
  def test_share_by_error_size(self, err, share):
    assert p_scale(err, HWY) == pytest.approx(share)
    assert p_scale(-err, HWY) == pytest.approx(share)   # both sides alike

  @pytest.mark.parametrize("v, share", [(0.0, 1.0), (10.0, 1.0), (18.0, 1.0), (19.0, 1.14), (20.0, 1.28), (22.4, 1.28),
                                        (24.6, 1.28), (26.8, 0.99), (29.0, 0.7), (38.0, 0.7)])
  def test_stock_below_40_mph_128_percent_45_to_55_mph_70_percent_from_65_mph(self, v, share):
    assert p_scale(0.1, v) == pytest.approx(share)

  @pytest.mark.parametrize("v", [29.0, 31.0, 35.0, 40.0])
  def test_from_65_mph_the_same_as_the_truck_build(self, v):
    for e in [x / 50 for x in range(0, 60)]:
      sz = min(max((e - 0.3) / 0.5, 0.0), 1.0)
      assert p_scale(e, v) == pytest.approx(0.7 + 0.3 * sz, abs=1e-12)

  @pytest.mark.parametrize("v", [20.0, 22.0, 24.6])
  def test_45_to_55_mph_large_errors_still_stock(self, v):
    assert p_scale(0.8, v) == pytest.approx(1.0)
    assert p_scale(0.55, v) == pytest.approx(1.14)

  def test_with_the_push_share_never_above_the_stock_push(self):
    from openpilot.selfdrive.controls.lib.rampilot_pose_feedback import push_share
    total = [p_scale(e / 20, v / 20) * push_share(v / 20) for v in range(0, 900) for e in range(0, 40)]
    assert max(total) <= 1.015 and p_scale(0.1, 22.0) * push_share(22.0) == pytest.approx(1.0, abs=0.002)
    assert p_scale(0.8, 22.0) * push_share(22.0) == pytest.approx(0.78)       # larger errors as on 2346cfd

  def test_steady_over_speed(self):
    shares = [p_scale(0.1, v / 10) for v in range(0, 400)]
    assert max(abs(b - a) for a, b in zip(shares, shares[1:], strict=False)) <= 0.0141  # no step

  @pytest.mark.parametrize("err, v", [(math.nan, HWY), (math.inf, HWY), (0.1, math.nan), (0.1, math.inf), (None, HWY),
                                      ("x", HWY), (0.1, None)])
  def test_bad_numbers_are_stock(self, err, v):
    assert p_scale(err, v) == 1.0

  def test_never_above_k0_mid_never_below_k0(self):
    rng = random.Random(7)
    for _ in range(5000):
      s = p_scale(rng.uniform(-3, 3), rng.uniform(0, 45))
      assert rsp.K0 <= s <= rsp.K0_MID

  def test_grows_steadily_with_the_error(self):
    shares = [p_scale(e / 100, HWY) for e in range(0, 120)]
    assert all(b >= a for a, b in zip(shares, shares[1:], strict=False))
    assert max(abs(b - a) for a, b in zip(shares, shares[1:], strict=False)) <= 0.011   # no step

  def test_settings(self):
    assert (rsp.K0, rsp.K0_MID, rsp.E0, rsp.E1, rsp.BLEND_V, rsp.HIGH_V) == (0.7, 1.28, 0.3, 0.8, (18.0, 20.0), (24.6, 29.0))
    from openpilot.selfdrive.controls.lib import rampilot_bend_strength
    assert rsp.applies is rampilot_bend_strength.applies


def _car(name):
  from openpilot.selfdrive.controls.lib.tests.test_rampilot_bend_strength import _car as car
  return car(name)


@pytest.fixture
def pair():
  """The real controller for the Ram 1500 twice: stock, and with the soft push-back on."""
  from cereal import car, log
  from opendbc.car.vehicle_model import VehicleModel
  from openpilot.selfdrive.controls.lib.latcontrol_torque import LatControlTorque
  CP, CP_SP, CI = _car("RAM_1500_5TH_GEN")
  stock = LatControlTorque(CP.as_reader(), CP_SP.as_reader(), CI)
  soft = LatControlTorque(CP.as_reader(), CP_SP.as_reader(), CI)
  soft.rampilot_soft = True
  return stock, soft, VehicleModel(CP), log.LiveParametersData.new_message(), car.CarState.new_message()


def _step(lac, VM, params, CS, v, want, angle_deg, ff_extra=0.0):
  CS.vEgo = v
  CS.steeringAngleDeg = angle_deg
  lac.rampilot_bend_ff = ff_extra
  torque, _, log = lac.update(True, CS, VM, params, False, want / v ** 2, None, False)
  return -torque, log


def _angle_for(VM, lat_accel, v):
  return math.degrees(VM.get_steer_from_curvature(-lat_accel / v ** 2, v, 0.0))


class TestController:
  def test_off_by_default(self, pair):
    assert pair[0].rampilot_soft is False

  @pytest.mark.parametrize("want, have", [(0.2, 0.0), (-0.2, 0.0), (0.5, 0.25), (0.0, 0.25)])
  def test_small_error_softer_push_back_rest_unchanged(self, pair, want, have):
    stock, soft, VM, params, CS = pair
    ang = _angle_for(VM, have, HWY)
    t0, l0 = _step(stock, VM, params, CS, HWY, want, ang)
    t1, l1 = _step(soft, VM, params, CS, HWY, want, ang)
    assert l1.p == pytest.approx(0.7 * l0.p, rel=1e-6)
    assert (l1.i, l1.f, l1.error) == (l0.i, l0.f, l0.error)          # integrator, feed-forward and logged error as stock
    assert t1 - t0 == pytest.approx(-0.3 * l0.p / 2.0, abs=1e-6)     # 2.0 = the fixed factor

  @pytest.mark.parametrize("want", [1.0, -1.0, 2.5])
  def test_large_error_is_stock_to_the_last_bit(self, pair, want):
    stock, soft, VM, params, CS = pair
    ang = _angle_for(VM, 0.0, HWY)
    assert _step(stock, VM, params, CS, HWY, want, ang)[0] == _step(soft, VM, params, CS, HWY, want, ang)[0]

  @pytest.mark.parametrize("v", [5.0, 12.0, 17.9])
  def test_low_speed_is_stock_to_the_last_bit(self, pair, v):
    stock, soft, VM, params, CS = pair
    ang = _angle_for(VM, 0.0, v)
    assert _step(stock, VM, params, CS, v, 0.2, ang)[0] == _step(soft, VM, params, CS, v, 0.2, ang)[0]

  def test_integrator_runs_exactly_as_stock_over_time(self, pair):
    stock, soft, VM, params, CS = pair
    rng = random.Random(3)
    for _ in range(500):
      want, have = rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6)
      ang = _angle_for(VM, have, HWY)
      _, l0 = _step(stock, VM, params, CS, HWY, want, ang)
      _, l1 = _step(soft, VM, params, CS, HWY, want, ang)
      assert l1.i == l0.i

  def test_repeated_speed_crossings_are_smooth(self, pair):
    # 38 to 70 mph and back three times at 1 m/s^2 with a steady small error: the difference to stock moves in tiny steps
    stock, soft, VM, params, CS = pair
    speeds = []
    for _ in range(3):
      speeds += [17.0 + 0.01 * k for k in range(1500)] + [32.0 - 0.01 * k for k in range(1500)]
    prev = None
    worst = 0.0
    for v in speeds:
      ang = _angle_for(VM, 0.0, v)
      d = _step(soft, VM, params, CS, v, 0.2, ang)[0] - _step(stock, VM, params, CS, v, 0.2, ang)[0]
      if prev is not None:
        worst = max(worst, abs(d - prev))
      prev = d
    assert worst < 4e-4                                  # torque units per 10 ms step (full torque = 1)

  def test_change_never_larger_than_stated(self, pair):
    stock, soft, VM, params, CS = pair
    rng = random.Random(11)
    worst = 0.0
    for _ in range(4000):
      v = rng.uniform(15.0, 40.0)
      want, have, extra = rng.uniform(-1.5, 1.5), rng.uniform(-1.5, 1.5), rng.choice([0.0, 0.3, -0.3])
      stock.pid.reset(); soft.pid.reset()
      ang = _angle_for(VM, have, v)
      d = abs(_step(soft, VM, params, CS, v, want, ang, extra)[0] - _step(stock, VM, params, CS, v, want, ang, extra)[0])
      worst = max(worst, d)
    assert worst <= rsp.MAX_CHANGE / 2.0 + 1e-6          # torque units: lateral acceleration / fixed factor 2.0
    assert worst > 0.8 * rsp.MAX_CHANGE / 2.0             # and the bound is not loose by much

  @pytest.mark.parametrize("want", [6.0, -6.0])
  def test_full_torque_limit_and_warning_unchanged(self, pair, want):
    stock, soft, VM, params, CS = pair
    ang = _angle_for(VM, 0.0, HWY)
    for _ in range(300):
      t1, _ = _step(soft, VM, params, CS, HWY, want, ang)
    assert abs(t1) == pytest.approx(soft.steer_max) and abs(t1) <= soft.steer_max + 1e-9
    assert soft.sat_count > 0.0

  def test_inactive_is_zero(self, pair):
    stock, soft, VM, params, CS = pair
    torque, _, log = soft.update(False, CS, VM, params, False, 0.001, None, False)
    assert torque == 0.0 and not log.active


def _controls(monkeypatch, name="RAM_1500_5TH_GEN"):
  from openpilot.selfdrive.controls.lib.tests.test_rampilot_bend_strength import _controls as controls
  return controls(monkeypatch, name)


class TestRunsInControlsd:
  def test_on_for_the_ram_1500(self, monkeypatch):
    c = _controls(monkeypatch)
    assert c.LaC.rampilot_soft is True

  @pytest.mark.parametrize("name", ["RAM_HD_5TH_GEN", "TOYOTA_RAV4", "HONDA_CIVIC"])
  def test_off_for_every_other_car(self, monkeypatch, name):
    c = _controls(monkeypatch, name)
    assert getattr(c.LaC, "rampilot_soft", False) is False

  def test_small_wobble_gets_the_softer_push_back_in_the_real_loop(self, monkeypatch):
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
    assert out[0][1] == pytest.approx(0.7 * out[1][1], rel=1e-6)
    assert abs(out[0][0]) < abs(out[1][0])


class TestWiring:
  src = (ROOT / "selfdrive/controls/controlsd.py").read_text(encoding="utf-8").replace("\r\n", "\n")
  lac = (ROOT / "selfdrive/controls/lib/latcontrol_torque.py").read_text(encoding="utf-8").replace("\r\n", "\n")

  def test_set_once_after_the_controller_is_built(self):
    assert self.src.count("self.LaC.rampilot_soft = rampilot_soft_pushback.applies(self.CP)") == 1
    assert self.src.index("self.LaC = LatControlTorque(") < self.src.index("self.LaC.rampilot_soft =")

  def test_controller_scales_only_p_after_the_stock_update_and_not_with_nnlc(self):
    body = self.lac.split("output_lataccel = self.pid.update(")[1].split("output_torque = self.torque_from_lateral_accel(")[0]
    assert "if self.rampilot_soft and not self.extension._nnlc_enabled:" in body
    assert "self.pid.p *= p_share" in body
    assert re.search(r"np\.clip\(self\.pid\.p \+ self\.pid\.i \+ self\.pid\.d \+ self\.pid\.f, self\.pid\.neg_limit, "
                     r"self\.pid\.pos_limit\)", body)
    assert "self.pid.i =" not in body and "self.pid.f =" not in body
