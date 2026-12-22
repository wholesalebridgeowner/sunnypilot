"""RamPilot motion-sensor feedback: the quick part of the truck's turn from livePose, the slow part from the wheel reading,
push back at 0.78 of stock from about 65 mph (stock below about 55 mph; from 45 mph until 12/22), the reading from about 45 mph, the wheel reading during lane changes and whenever livePose is not good.
The rule itself, the real torque controller built for the Ram 1500, the wiring in controlsd, and the real
controlsd.state_control on made-up messages (skipped where the compiled messaging library is missing)."""
import math
import random
from pathlib import Path

import pytest

from openpilot.selfdrive.controls.lib import rampilot_pose_feedback as rpf
from openpilot.selfdrive.controls.lib.rampilot_pose_feedback import PoseFeedback, pose_usable, push_share

ROOT = Path(__file__).resolve().parents[4]
HWY = 30.0
TICK = rpf.DT


def _run(pf, seconds, v=HWY, wheel=0.0, yaw=0.0, ok=True, lc=False, active=True):
  out = 0.0
  for _ in range(int(round(seconds / TICK))):
    out = pf.update(active, v, wheel, yaw, ok, lc)
  return out


class TestSettings:
  def test_values(self):
    from openpilot.selfdrive.controls.lib import rampilot_soft_pushback as rsp
    assert rpf.BLEND_V == (18.0, 20.0)
    assert rpf.PUSH_BLEND_V == rsp.BLEND_V == (24.6, 29.0)
    assert rpf.PUSH_SHARE == pytest.approx(1.46 / 1.86, abs=0.005)
    assert (rpf.SLOW_TAU, rpf.LC_TAU, rpf.MAX_SHIFT, rpf.STALE_S, rpf.DT) == (3.0, 0.5, 0.5, 0.2, 0.01)

  def test_same_car_as_the_bend_strength(self):
    from openpilot.selfdrive.controls.lib import rampilot_bend_strength
    assert rpf.applies is rampilot_bend_strength.applies


class TestPushShare:
  @pytest.mark.parametrize("v", [0.0, 5.0, 12.0, 17.9, 20.0, 24.5, 24.6])
  def test_stock_below_55_mph(self, v):
    assert push_share(v) == 1.0

  @pytest.mark.parametrize("v", [29.0, 31.0, 35.0])
  def test_full_from_65_mph(self, v):
    assert push_share(v) == pytest.approx(rpf.PUSH_SHARE)

  def test_straight_line_between(self):
    assert push_share(26.8) == pytest.approx(1.0 - 0.5 * (1.0 - rpf.PUSH_SHARE))

  @pytest.mark.parametrize("v", [21.0, 22.4, 24.0])
  def test_reading_on_push_back_stock_at_47_to_54_mph(self, v):
    # 12/22: between about 45 and 55 mph the motion-sensor reading is used, the push back is stock
    pf = PoseFeedback()
    shifts = [abs(pf.update(True, v, 1e-4 * math.sin(k / 30), 0.003 * math.cos(k / 7), True, False)) for k in range(600)]
    assert max(shifts) > 0.0
    assert push_share(v) == 1.0

  @pytest.mark.parametrize("v", [float("nan"), float("inf"), None, "x"])
  def test_bad_numbers_are_stock(self, v):
    assert push_share(v) == 1.0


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
    assert change == pytest.approx(step, rel=0.05)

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

  def test_comes_on_gently(self):
    pf = PoseFeedback()
    pf.update(True, HWY, 0.0, 0.0, True, False)
    assert pf.weight < 0.03
    _run(pf, rpf.LC_TAU)
    assert 0.55 < pf.weight < 0.7
    _run(pf, 5 * rpf.LC_TAU)
    assert pf.weight > 0.99

  def test_lane_change_hands_back_to_the_wheel_reading_and_returns(self):
    pf = PoseFeedback()
    _run(pf, 5.0)
    _run(pf, rpf.LC_TAU, lc=True)
    assert 0.3 < pf.weight < 0.45
    _run(pf, 3.0, lc=True)
    assert pf.weight < 0.01
    step = 0.3 / HWY ** 2
    assert abs(_run(pf, 0.05, yaw=step * HWY, lc=True)) < 0.01 * step
    _run(pf, 4.0)
    assert pf.weight > 0.99

  @pytest.mark.parametrize("bad", [dict(ok=False), dict(yaw=float("nan")), dict(yaw=float("inf"))])
  def test_bad_motion_sensor_is_the_wheel_reading_at_once(self, bad):
    pf = PoseFeedback()
    _run(pf, 5.0)
    _run(pf, 0.2, yaw=0.3 / HWY)
    assert _run(pf, TICK, **bad) == 0.0
    assert pf.weight == 0.0 and pf.bias is None and pf.shift == 0.0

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
    assert change * HWY ** 2 == pytest.approx(sign * rpf.MAX_SHIFT, rel=1e-3)
    assert pf.shift == pytest.approx(sign * rpf.MAX_SHIFT, rel=1e-3)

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

  def test_with_the_soft_push_back(self, pair):
    a, b, VM, params, CS = pair
    a.rampilot_soft = b.rampilot_soft = True
    b.rampilot_push_share = 0.78
    _, la = _step(a, VM, params, CS, HWY, 0.2, 0.0)
    _, lb = _step(b, VM, params, CS, HWY, 0.2, 0.0)
    assert lb.p == pytest.approx(0.78 * la.p, rel=1e-5)             # 0.78 on top of the soft push back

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
  for _ in range(int(seconds * 100)):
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

  def test_without_a_good_pose_only_the_push_share(self, monkeypatch):
    c = _controls(monkeypatch)
    _hold(c, 1.0, 0.2)
    assert c.LaC.rampilot_curvature_shift == 0.0
    assert c.LaC.rampilot_push_share == pytest.approx(rpf.PUSH_SHARE)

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
    assert c.LaC.rampilot_curvature_shift * HWY ** 2 == pytest.approx(0.2, rel=0.1)
    assert lac_log.actualLateralAccel == pytest.approx(0.0, abs=1e-6)

  def test_lane_change_hands_back_to_the_wheel_reading(self, monkeypatch):
    from cereal import log
    c = _controls(monkeypatch)
    _good_pose(c, 0.0)
    _hold(c, 4.0)
    _good_pose(c, 0.2 / HWY)
    _hold(c, 3.0, lc=log.LaneChangeState.laneChangeStarting)
    assert abs(c.LaC.rampilot_curvature_shift) * HWY ** 2 < 0.01

  def test_late_pose_drops_to_the_wheel_reading(self, monkeypatch):
    c = _controls(monkeypatch)
    _good_pose(c, 0.0)
    _hold(c, 4.0)
    _good_pose(c, 0.2 / HWY)
    c.pose_age = rpf.STALE_S + 0.01
    _hold(c, 0.01)
    assert c.LaC.rampilot_curvature_shift == 0.0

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

  def test_age_counts_every_cycle_and_resets_on_each_pose(self):
    body = self.src.split("  def update(self):")[1].split("  def state_control(self):")[0]
    assert "self.calibrated_pose = self.pose_calibrator.build_calibrated_pose(device_pose)\n      self.pose_age = 0.0" in body
    assert "else:\n      self.pose_age += rampilot_pose_feedback.DT" in body

  def test_set_right_before_the_controller_runs(self):
    body = self.src.split("  def state_control(self):")[1]
    i = body.index("self.LaC.rampilot_curvature_shift = self.pose_feedback.update(")
    assert i < body.index("steer, steeringAngleDeg, lac_log = self.LaC.update(") < i + 600
    assert "pose_on = CC.latActive and not self.LaC.extension._nnlc_enabled" in body
    assert "self.LaC.rampilot_push_share = rampilot_pose_feedback.push_share(CS.vEgo) if pose_on else 1.0" in body

  def test_controller_logs_the_wheel_reading_and_works_from_the_measured_turn(self):
    assert "pid_log.actualLateralAccel = float(actual_lateral_accel)" in self.lac
    assert "measurement = measured_lateral_accel + low_speed_factor * measured_curvature" in self.lac
    assert "get_friction(desired_lateral_accel - measured_lateral_accel," in self.lac
    assert "p_share = rampilot_p_scale(desired_lateral_accel - measured_lateral_accel, CS.vEgo)" in self.lac
    assert "output_lataccel = self.pid.update(pid_error," in self.lac
