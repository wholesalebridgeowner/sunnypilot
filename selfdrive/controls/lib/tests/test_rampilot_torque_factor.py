"""RamPilot: the Ram 1500 steers with the learned lateral-acceleration factor at speed, held to [1.5, 2.0].

Module rules, the controller built for the real Ram 1500 car params (factor, friction, limits, torque output), a real
liveTorqueParameters message, the neural-network path, and the wiring in controlsd (checked in the source: controlsd
itself needs the messaging library, compiled for the comma only)."""
import math
import re
from pathlib import Path

import pytest

from openpilot.selfdrive.controls.lib import rampilot_torque_factor as rtf
from openpilot.selfdrive.controls.lib.rampilot_torque_factor import (BLEND_V, FACTOR_MAX, FACTOR_MIN, applies,
                                                                     apply_learned_factor, bounded_factor, factor_for)

ROOT = Path(__file__).resolve().parents[4]
HWY = 30.0   # m/s, above the blend


class TestBoundedFactor:
  @pytest.mark.parametrize("learned, expected", [(1.7, 1.7), (1.5, 1.5), (2.0, 2.0), (1.4, 1.5), (1.2, 1.5),
                                                 (2.4, 2.0), (2.6, 2.0), (1.96, 1.96), (1.49, 1.5)])
  def test_held_to_range(self, learned, expected):
    assert bounded_factor(learned) == pytest.approx(expected)

  @pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, 0.0, -1.7, None, "x", object()])
  def test_unusable_is_none(self, bad):
    assert bounded_factor(bad) is None

  def test_range_and_blend_are_the_reviewed_ones(self):
    # 2.0 is the fixed factor (never a weaker controller); 1.5 caps it at 1.33 times the fixed one.
    # torqued collects data only from 15 m/s: fixed at and below 15, learned from 20.
    assert (FACTOR_MIN, FACTOR_MAX) == (1.5, 2.0)
    assert BLEND_V == (15.0, 20.0)


class TestSpeedBlend:
  @pytest.mark.parametrize("v, expected", [(0.0, 2.0), (10.0, 2.0), (15.0, 2.0), (16.0, 1.9), (17.5, 1.75),
                                           (19.0, 1.6), (20.0, 1.5), (25.0, 1.5), (40.0, 1.5)])
  def test_blend(self, v, expected):
    assert factor_for(1.5, 2.0, v) == pytest.approx(expected)

  @pytest.mark.parametrize("v", [0.0, 17.5, 30.0])
  def test_unusable_learned_is_fixed_at_every_speed(self, v):
    assert factor_for(math.nan, 2.0, v) == 2.0

  def test_unusable_speed_is_fixed(self):
    assert factor_for(1.5, 2.0, math.nan) == 2.0

  @pytest.mark.parametrize("v", [0.0, 15.0, 17.5, 20.0, 30.0])
  @pytest.mark.parametrize("learned", [0.5, 1.4, 1.5, 1.8, 2.0, 3.0])
  def test_always_within_range(self, v, learned):
    assert FACTOR_MIN - 1e-9 <= factor_for(learned, 2.0, v) <= FACTOR_MAX + 1e-9


def _car(name):
  # Built as controlsd gets it: interfaces[fingerprint](CP, CP_SP), with the neural-network model path that sunnypilot's
  # interface setup stores in CP_SP (the setup itself needs the messaging library, which is compiled for the comma only;
  # the network stays off, as on the truck).
  from opendbc.car.car_helpers import interfaces
  from openpilot.selfdrive.car.helpers import convert_to_capnp
  from openpilot.sunnypilot.selfdrive.controls.lib.nnlc.helpers import get_nn_model_path
  CarInterface = interfaces[name]
  CP = CarInterface.get_non_essential_params(name)
  CP_SP = CarInterface.get_non_essential_params_sp(CP, name)
  path, nn_name, exact = get_nn_model_path(CP)
  CP_SP.neuralNetworkLateralControl.model.path = path
  CP_SP.neuralNetworkLateralControl.model.name = nn_name
  CP_SP.neuralNetworkLateralControl.fuzzyFingerprint = not exact
  CI = CarInterface(CP, CP_SP)
  return CP, convert_to_capnp(CP_SP), CI


class TestApplies:
  def test_ram_1500(self):
    CP, _, _ = _car("RAM_1500_5TH_GEN")
    assert CP.lateralTuning.which() == "torque"
    assert CP.lateralTuning.torque.latAccelFactor == pytest.approx(2.0)
    assert applies(CP.as_reader())

  @pytest.mark.parametrize("name", ["RAM_HD_5TH_GEN", "TOYOTA_RAV4", "HONDA_CIVIC", "CHEVROLET_BOLT_EUV",
                                    "JEEP_GRAND_CHEROKEE", "CHRYSLER_PACIFICA_2020"])
  def test_other_cars_untouched(self, name):
    CP, _, _ = _car(name)
    assert not applies(CP.as_reader())


@pytest.fixture
def ram():
  from cereal import car, log
  from opendbc.car.vehicle_model import VehicleModel
  from openpilot.selfdrive.controls.lib.latcontrol_torque import LatControlTorque
  CP, CP_SP, CI = _car("RAM_1500_5TH_GEN")
  VM = VehicleModel(CP)
  lac = LatControlTorque(CP.as_reader(), CP_SP.as_reader(), CI)
  CS = car.CarState.new_message()
  CS.vEgo = HWY
  CS.steeringAngleDeg = 0.0
  CS.steeringPressed = False
  params = log.LiveParametersData.new_message()
  pose = None   # only the neural-network extension reads it, and it is off for the Ram
  assert not lac.extension._nnlc_enabled
  return lac, CS, VM, params, pose


def _torque(lac, CS, VM, params, pose, lat_accel):
  lac.pid.reset()
  torque, _, lac_log = lac.update(True, CS, VM, params, False, lat_accel / CS.vEgo ** 2, pose, False)
  return -torque, lac_log   # controller frame: same sign as the request


class TestController:
  def test_built_with_fixed_values(self, ram):
    lac = ram[0]
    assert lac.torque_params.latAccelFactor == pytest.approx(2.0)
    assert lac.torque_params.friction == pytest.approx(0.05)
    assert lac.pid.pos_limit == pytest.approx(2.0 * lac.steer_max)

  @pytest.mark.parametrize("learned, used", [(1.6, 1.6), (1.2, 1.5), (9.0, 2.0), (1.96, 1.96)])
  def test_learned_factor_applied_friction_and_offset_kept(self, ram, learned, used):
    lac = ram[0]
    friction, offset = lac.torque_params.friction, lac.torque_params.latAccelOffset
    assert apply_learned_factor(lac, learned, 2.0, HWY) == pytest.approx(used)
    assert lac.torque_params.latAccelFactor == pytest.approx(used)
    assert lac.torque_params.friction == friction
    assert lac.torque_params.latAccelOffset == offset
    # the controller's output limits follow the factor: the same full torque, in lateral-acceleration units
    assert lac.pid.pos_limit == pytest.approx(used * lac.steer_max)
    assert lac.pid.neg_limit == pytest.approx(-used * lac.steer_max)

  def test_low_speed_keeps_fixed_then_blends(self, ram):
    lac = ram[0]
    assert apply_learned_factor(lac, 1.5, 2.0, 10.0) == 2.0
    assert lac.torque_params.latAccelFactor == pytest.approx(2.0)
    assert apply_learned_factor(lac, 1.5, 2.0, 17.5) == pytest.approx(1.75)
    assert lac.torque_params.latAccelFactor == pytest.approx(1.75)
    assert apply_learned_factor(lac, 1.5, 2.0, 12.0) == 2.0   # slowing down returns to the fixed factor
    assert lac.torque_params.latAccelFactor == pytest.approx(2.0)

  def test_unusable_learned_value_returns_to_fixed(self, ram):
    lac = ram[0]
    apply_learned_factor(lac, 1.6, 2.0, HWY)
    assert apply_learned_factor(lac, math.nan, 2.0, HWY) == pytest.approx(2.0)
    assert lac.torque_params.latAccelFactor == pytest.approx(2.0)

  def test_torque_for_a_request_scales_with_the_factor(self, ram):
    # A moderate request (0.3 m/s^2 with the wheel straight), well below full torque for both factors.
    lac, CS, VM, params, pose = ram
    t_fixed, log_fixed = _torque(lac, CS, VM, params, pose, 0.3)
    apply_learned_factor(lac, 1.6, 2.0, HWY)
    t_learned, log_learned = _torque(lac, CS, VM, params, pose, 0.3)
    assert abs(t_fixed) < 0.9 * lac.steer_max and abs(t_learned) < 0.9 * lac.steer_max
    # the same error and request: P is unchanged in lateral-acceleration units; friction is 0.05 of torque in both
    # (0.05 * factor in m/s^2)
    assert log_learned.p == pytest.approx(log_fixed.p)
    assert log_fixed.f - 0.05 * 2.0 == pytest.approx(log_learned.f - 0.05 * 1.6, abs=1e-5)
    # torque = (P + I + F) / factor; I is one step of integration from reset (the same error, so the same I)
    assert log_learned.i == pytest.approx(log_fixed.i)
    assert t_fixed == pytest.approx((log_fixed.p + log_fixed.i + log_fixed.f) / 2.0, rel=1e-5)
    assert t_learned == pytest.approx((log_learned.p + log_learned.i + log_learned.f) / 1.6, rel=1e-5)
    # so the whole torque above friction (feed-forward, P and I) is 2.0 / 1.6 = 1.25 times as large
    assert t_learned - 0.05 == pytest.approx((t_fixed - 0.05) * 2.0 / 1.6, rel=1e-4)

  @pytest.mark.parametrize("learned", [2.0, 1.5])
  def test_full_torque_unchanged(self, ram, learned):
    lac, CS, VM, params, pose = ram
    apply_learned_factor(lac, learned, 2.0, HWY)
    for request in (6.0, -6.0):
      t, _ = _torque(lac, CS, VM, params, pose, request)
      assert abs(t) == pytest.approx(lac.steer_max)
      assert abs(t) <= lac.steer_max + 1e-9

  def test_reconfigure_only_on_change(self, ram):
    lac = ram[0]
    calls = []; limit_calls = []
    orig = lac.update_live_torque_params
    lac.update_live_torque_params = lambda *a: (calls.append(a), orig(*a))
    orig_lim = lac.extension.update_limits
    lac.extension.update_limits = lambda: (limit_calls.append(1), orig_lim())
    apply_learned_factor(lac, 1.6, 2.0, HWY)
    apply_learned_factor(lac, 1.6, 2.0, HWY)    # float32 read-back of 1.6 is not a change
    apply_learned_factor(lac, 1.61, 2.0, HWY)   # a 0.01 move is a change
    apply_learned_factor(lac, 1.4, 2.0, HWY)    # bounded to 1.5: a change
    apply_learned_factor(lac, 1.3, 2.0, HWY)    # still 1.5: no change
    assert [c[0] for c in calls] == [pytest.approx(1.6), pytest.approx(1.61), pytest.approx(1.5)]
    assert len(limit_calls) == 3   # the extension's limits are refreshed with every change, as in stock

  def test_neural_network_path_keeps_fixed_factor(self, ram):
    lac = ram[0]
    apply_learned_factor(lac, 1.6, 2.0, HWY)
    assert lac.torque_params.latAccelFactor == pytest.approx(1.6)
    ext = lac.extension
    ext.enabled = True; ext.model_valid = True; ext.has_nn_model = True
    assert ext._nnlc_enabled
    assert apply_learned_factor(lac, 1.6, 2.0, HWY) == 2.0
    assert lac.torque_params.latAccelFactor == pytest.approx(2.0)

  def test_real_live_torque_message(self, ram):
    from cereal import log
    lac = ram[0]
    msg = log.LiveTorqueParametersData.new_message()
    msg.useParams = False   # torqued's flag for the Ram: stock openpilot ignores the values
    msg.liveValid = True
    msg.latAccelFactorFiltered = 1.62
    msg.frictionCoefficientFiltered = 0.075
    used = apply_learned_factor(lac, msg.as_reader().latAccelFactorFiltered, 2.0, HWY)
    assert used == pytest.approx(1.62, abs=1e-6)
    assert lac.torque_params.friction == pytest.approx(0.05)


class TestControlsdWiring:
  src = (ROOT / "selfdrive/controls/controlsd.py").read_text().replace("\r\n", "\n")

  def test_imported(self):
    assert "from openpilot.selfdrive.controls.lib import rampilot_torque_factor" in self.src

  def test_flags_set_after_the_controller(self):
    i_lac = self.src.index("self.LaC = LatControlTorque(")
    i_flag = self.src.index("self.rampilot_learned_factor = rampilot_torque_factor.applies(self.CP)")
    i_fixed = self.src.index("self.rampilot_fixed_factor = self.CP.lateralTuning.torque.latAccelFactor")
    assert i_lac < i_flag < i_fixed

  def test_stock_branch_first_then_ram_branch(self):
    m = re.search(r"if self\.sm\.all_checks\(\['liveTorqueParameters'\]\) and torque_params\.useParams:\n"
                  r"(?:.*\n){1,6}?\s+elif self\.rampilot_learned_factor and self\.sm\.all_checks\(\['liveTorqueParameters'\]\):\n"
                  r"\s+rampilot_torque_factor\.apply_learned_factor\(self\.LaC, torque_params\.latAccelFactorFiltered, "
                  r"self\.rampilot_fixed_factor,\s*\n?\s*CS\.vEgo\)\n", self.src)
    assert m, "the Ram branch must follow the stock useParams branch and pass the filtered learned factor and speed"

  def test_speed_is_this_cycles_car_state(self):
    body = self.src.split("def state_control(self):")[1].split("elif self.rampilot_learned_factor")[0]
    assert "CS = self.sm['carState']" in body

  def test_learned_friction_not_used_for_the_ram(self):
    ram_branch = self.src.split("elif self.rampilot_learned_factor")[1].split("\n\n")[0]
    assert "frictionCoefficientFiltered" not in ram_branch
    assert "latAccelOffsetFiltered" not in ram_branch

  def test_stock_learner_still_excludes_chrysler(self):
    # If a merge adds chrysler to torqued's ALLOWED_CARS, the stock branch would take over with learned friction and
    # offset and no RamPilot bounds. This test fails so that the merge is reviewed.
    torqued = (ROOT / "selfdrive/locationd/torqued.py").read_text()
    allowed = re.search(r"^ALLOWED_CARS = \[(.*)\]$", torqued, re.M)
    assert allowed and "chrysler" not in allowed.group(1)

  def test_module_names(self):
    assert rtf.RAM_1500 == "RAM_1500_5TH_GEN"
