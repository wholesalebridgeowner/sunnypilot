"""RamPilot: more steering torque in real bends at highway speed, nothing changed on straight road.

Module rules, the controller built for the real Ram 1500 car params, the wiring in controlsd, and the real
controlsd.state_control run cycle by cycle on made-up messages (no sockets, no settings written; needs the compiled
messaging library, so that part is skipped where it is missing)."""
import math
import re
from pathlib import Path

import pytest

from openpilot.selfdrive.controls.lib import rampilot_bend_strength as rbs
from openpilot.selfdrive.controls.lib.rampilot_bend_strength import BendStrength, applies, same_side, target_gain

ROOT = Path(__file__).resolve().parents[4]
HWY = 30.0
FULL = 1.0 / 3.0   # the gain at a learned factor of 1.5


def settled(gain=FULL):
  b = BendStrength(2.0)
  b.gain = gain
  return b


def hold(b, des, seconds=15.0, v=HWY, roll=0.0, learned=1.5, lc=False, active=True):
  x = 0.0
  for _ in range(int(round(seconds * 100))):
    x = b.update(active, v, des, roll, learned, lc)
  return x


class TestGain:
  @pytest.mark.parametrize("learned, expected", [(2.0, 0.0), (2.6, 0.0), (1.6, 0.25), (1.5, FULL), (1.2, FULL), (0.1, FULL)])
  def test_from_learned_factor(self, learned, expected):
    assert target_gain(learned, 2.0) == pytest.approx(expected)

  @pytest.mark.parametrize("bad", [None, math.nan, math.inf, -math.inf, 0.0, -1.5, "x", object()])
  def test_unusable_is_none_extra(self, bad):
    assert target_gain(bad, 2.0) == 0.0

  def test_moves_slowly_both_ways(self):
    b = BendStrength(2.0)
    hold(b, 0.0, 1.0)
    assert b.gain == pytest.approx(0.1, abs=1e-6)
    hold(b, 0.0, 5.0)
    assert b.gain == pytest.approx(FULL)
    hold(b, 0.0, 1.0, learned=None)
    assert b.gain == pytest.approx(FULL - 0.1, abs=1e-6)

  def test_lost_message_in_a_bend_does_not_step(self):
    b = settled(); before = hold(b, 1.0)
    after = b.update(True, HWY, 1.0, 0.0, None, False)
    assert before == pytest.approx(0.7 * FULL, abs=1e-3)
    assert abs(after - before) < 0.001


class TestStraightRoad:
  @pytest.mark.parametrize("des", [0.0, 0.1, -0.2, 0.3, -0.3])
  def test_exactly_zero_up_to_the_start(self, des):
    assert hold(settled(), des) == 0.0

  def test_ping_pong_sized_weave_gets_nothing(self):
    # 12/15: the request swung a few hundredths every 2.6-3.7 s. Even 0.6 m/s^2 each way at 3 s stays at zero.
    b = settled()
    for k in range(6000):
      assert b.update(True, HWY, 0.6 * math.sin(2 * math.pi * k / 300.0), 0.0, 1.5, False) == 0.0


class TestBend:
  @pytest.mark.parametrize("sign", [1.0, -1.0])
  def test_size_and_side(self, sign):
    assert hold(settled(), sign * 0.9) == pytest.approx(sign * 0.6 * FULL, abs=1e-3)

  def test_builds_gradually(self):
    b = settled(); last = 0.0
    for _ in range(1000):
      x = b.update(True, HWY, 1.0, 0.0, 1.5, False)
      assert 0.0 <= x - last < 0.002
      last = x
    assert last > 0.2

  def test_gone_at_once_when_the_bend_opens(self):
    b = settled(); hold(b, 1.0)
    assert b.update(True, HWY, 0.5, 0.0, 1.5, False) == pytest.approx(0.2 * FULL, abs=1e-6)
    assert b.update(True, HWY, 0.3, 0.0, 1.5, False) == 0.0
    assert b.update(True, HWY, -1.0, 0.0, 1.5, False) == 0.0   # never against the request

  def test_quick_turn_in_inside_a_bend_is_not_amplified(self):
    b = settled(); base = hold(b, 0.8)
    xs = [b.update(True, HWY, 0.8 + 0.1 * math.sin(2 * math.pi * k / 100.0), 0.0, 1.5, False) for k in range(500)]
    assert max(xs) - base < 0.005             # nothing extra for pushing harder
    assert min(xs) > 0.39 * FULL              # and only as much less as the request itself asks

  @pytest.mark.parametrize("roll, expected", [(0.0, 0.7), (0.4, 0.3), (0.7, 0.0), (1.2, 0.0), (-0.5, 0.7)])
  def test_banking_that_does_the_work_needs_no_extra(self, roll, expected):
    assert hold(settled(), 1.0, roll=roll) == pytest.approx(expected * FULL, abs=1e-3)

  @pytest.mark.parametrize("des, expected", [(1.0, 0.7), (0.5, 0.2), (0.3, 0.0), (0.1, 0.0), (-0.2, 0.0)])
  def test_never_more_than_the_request_on_adverse_banking(self, des, expected):
    # The road leans the other way, so the torque needed is larger than the request: the request is still the cap.
    b = settled(); hold(b, 1.0, roll=-0.8)
    assert b.update(True, HWY, des, -0.8, 1.5, False) == pytest.approx(expected * FULL, abs=1e-3)

  def test_capped(self):
    assert hold(settled(), 3.0) == pytest.approx(rbs.EXTRA_MAX)
    assert hold(settled(), -3.0) == pytest.approx(-rbs.EXTRA_MAX)


class TestSpeed:
  @pytest.mark.parametrize("v, share", [(0.0, 0.0), (15.0, 0.0), (20.0, 0.0), (22.5, 0.5), (25.0, 1.0), (40.0, 1.0)])
  def test_blend(self, v, share):
    assert hold(settled(), 1.0, v=v) == pytest.approx(share * 0.7 * FULL, abs=1e-3)


class TestLaneChange:
  def test_manoeuvre_gets_nothing(self):
    b = settled(); hold(b, 0.0)
    for des in [1.2] * 300 + [-1.2] * 300:
      assert b.update(True, HWY, des, 0.0, 1.5, True) == 0.0
    for _ in range(99):
      assert b.update(True, HWY, -0.8, 0.0, 1.5, False) == 0.0   # the counter-steer just after it
    assert b.slow == pytest.approx(0.0)

  def test_a_bend_keeps_its_extra_through_a_lane_change(self):
    b = settled(); before = hold(b, 0.9)
    assert hold(b, 1.3, 4.0, lc=True) == pytest.approx(before, abs=1e-3)
    assert b.update(True, HWY, 0.4, 0.0, 1.5, True) == pytest.approx(0.1 * FULL, abs=1e-6)

  @pytest.mark.parametrize("start", [0.0, 0.2, -0.1])
  def test_starting_one_just_after_a_bend_gets_nothing(self, start):
    b = settled(); hold(b, 1.0); b.update(True, HWY, start, 0.0, 1.5, False)
    assert b.slow > 0.9                     # the slow copy still remembers the bend
    b.update(True, HWY, start, 0.0, 1.5, True)
    for des in [0.8] * 300 + [-0.8] * 300:
      assert b.update(True, HWY, des, 0.0, 1.5, True) == 0.0

  def test_only_goes_down_during_one(self):
    b = settled(); hold(b, 1.0); last = b.slow
    for k in range(600):
      b.update(True, HWY, 0.8 + 0.6 * math.sin(2 * math.pi * k / 400.0), 0.0, 1.5, True)
      assert 0.0 <= b.slow <= last
      last = b.slow

  def test_a_bend_that_ends_during_one_is_forgotten(self):
    b = settled(); hold(b, 1.0)
    hold(b, 1.0, 1.0, lc=True)              # the lane change starts in the bend
    hold(b, 0.1, 6.0, lc=True)
    assert b.slow < 0.2
    assert hold(b, 0.8, 1.0, lc=True) == 0.0


class TestOffAndBad:
  def test_inactive_resets(self):
    b = settled(); hold(b, 1.0)
    assert b.update(False, HWY, 1.0, 0.0, 1.5, False) == 0.0
    assert b.slow == 0.0
    assert b.update(True, HWY, 1.0, 0.0, 1.5, False) == 0.0   # engaging in a bend starts from nothing

  @pytest.mark.parametrize("args", [(math.nan, 1.0, 0.0), (HWY, math.nan, 0.0), (HWY, math.inf, 0.0), (HWY, 1.0, math.nan)])
  def test_bad_numbers_give_zero_and_recover(self, args):
    b = settled(); hold(b, 1.0)
    v, des, roll = args
    assert b.update(True, v, des, roll, 1.5, False) == 0.0
    assert hold(b, 1.0) == pytest.approx(0.7 * FULL, abs=1e-3)

  def test_same_side(self):
    assert same_side(0.5, 0.8) == 0.5 and same_side(-0.8, -0.5) == -0.5
    assert same_side(0.5, -0.8) == 0.0 and same_side(0.0, 1.0) == 0.0


def _car(name):
  # Built as controlsd gets it, with the neural-network model path that sunnypilot's interface setup stores in CP_SP.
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
  return CP, convert_to_capnp(CP_SP), CarInterface(CP, CP_SP)


class TestApplies:
  def test_ram_1500(self):
    CP, _, _ = _car("RAM_1500_5TH_GEN")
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
  lac = LatControlTorque(CP.as_reader(), CP_SP.as_reader(), CI)
  CS = car.CarState.new_message()
  CS.vEgo = HWY
  return lac, CS, VehicleModel(CP), log.LiveParametersData.new_message()


def _torque(ram, lat_accel, extra):
  lac, CS, VM, params = ram
  lac.pid.reset()
  lac.rampilot_bend_ff = extra
  torque, _, lac_log = lac.update(True, CS, VM, params, False, lat_accel / CS.vEgo ** 2, None, False)
  return -torque, lac_log


class TestController:
  def test_starts_at_zero(self, ram):
    assert ram[0].rampilot_bend_ff == 0.0
    assert not ram[0].extension._nnlc_enabled

  @pytest.mark.parametrize("des", [0.4, -0.4])
  def test_adds_exactly_the_extra_to_the_torque(self, ram, des):
    t0, log0 = _torque(ram, des, 0.0)
    extra = math.copysign(0.2, des)
    t1, log1 = _torque(ram, des, extra)
    assert t1 - t0 == pytest.approx(extra / 2.0, abs=1e-5)
    assert (log1.p, log1.i) == (log0.p, log0.i)
    assert log1.f - log0.f == pytest.approx(extra, abs=1e-5)   # visible in the drive log

  @pytest.mark.parametrize("des", [6.0, -6.0])
  def test_full_torque_unchanged_and_flagged(self, ram, des):
    lac = ram[0]
    t, _ = _torque(ram, des, math.copysign(rbs.EXTRA_MAX, des))
    assert abs(t) == pytest.approx(lac.steer_max) and abs(t) <= lac.steer_max + 1e-9
    assert lac.pid.pos_limit == pytest.approx(2.0 * lac.steer_max)
    assert lac.sat_count > 0.0

  def test_factor_and_friction_stay_fixed(self, ram):
    _torque(ram, 1.0, 0.3)
    assert ram[0].torque_params.latAccelFactor == pytest.approx(2.0)
    assert ram[0].torque_params.friction == pytest.approx(0.05)


def _controls(monkeypatch, name="RAM_1500_5TH_GEN"):
  """The real Controls object on made-up messages: no sockets, nothing written."""
  from cereal import custom
  try:
    import cereal.messaging as messaging
    from openpilot.selfdrive.controls import controlsd
  except ImportError as e:
    pytest.skip(f"needs the compiled messaging library: {e}")
  CP, CP_SP, _ = _car(name)
  cp_bytes = {"CarParams": CP.to_bytes(), "CarParamsSP": custom.CarParamsSP.new_message(**CP_SP.to_dict()).to_bytes()}

  class FakeSM:
    def __init__(self, services, **kwargs):
      self.data = {s: getattr(messaging.new_message(s, 0) if s == "onroadEvents" else messaging.new_message(s), s) for s in services}
      self.updated = dict.fromkeys(services, False)
      self.seen = dict.fromkeys(services, True)
      self.good = dict.fromkeys(services, True)
      self.logMonoTime = dict.fromkeys(services, 0)   # no livePose stamps unless a test sets them
      self.recv_time = dict.fromkeys(services, 0.0)
    def __getitem__(self, s): return self.data[s]
    def all_checks(self, services): return all(self.good[s] for s in services)

  real = controlsd.Params
  class FakeParams:
    def __init__(self, *a, **k): self.p = real()
    def get(self, key, **k): return cp_bytes[key] if key in cp_bytes else self.p.get(key, **k)
    def get_bool(self, key, **k): return self.p.get_bool(key)

  monkeypatch.setattr(controlsd, "Params", FakeParams)
  monkeypatch.setattr(messaging, "SubMaster", FakeSM)
  monkeypatch.setattr(messaging, "PubMaster", lambda services: None)
  c = controlsd.Controls()
  c.sm["selfdriveState"].active = True
  c.sm["liveParameters"].stiffnessFactor = 1.0
  c.sm["liveParameters"].steerRatio = c.CP.steerRatio
  c.sm["liveTorqueParameters"].latAccelFactorFiltered = 1.5
  return c


def _drive(c, lat_accel, seconds, v=HWY):
  """The truck follows the request exactly, so only the feed-forward and its extra differ between two runs."""
  cc = None
  for _ in range(int(seconds * 100)):
    c.sm["carState"].vEgo = v
    c.sm["carState"].steeringAngleDeg = math.degrees(c.VM.get_steer_from_curvature(-c.desired_curvature, v, 0.0))
    c.sm["modelV2"].action.desiredCurvature = lat_accel / v ** 2
    cc, _ = c.state_control()
  return cc.actuators.torque


class TestRunsInControlsd:
  @pytest.mark.parametrize("bend", [1.0, -1.0])
  def test_extra_only_in_the_bend_and_on_the_right_side(self, monkeypatch, bend):
    c = _controls(monkeypatch); stock = _controls(monkeypatch)
    assert c.bend_strength is not None
    stock.bend_strength = stock.handoff = None
    assert _drive(c, 0.2, 5.0) == _drive(stock, 0.2, 5.0)            # straight road: the same torque to the last bit
    t, t0 = _drive(c, bend, 12.0), _drive(stock, bend, 12.0)
    assert c.LaC.rampilot_bend_ff == pytest.approx(bend * 0.7 * FULL, abs=2e-3)
    assert t * t0 > 0 and abs(t) - abs(t0) == pytest.approx(0.7 * FULL / 2.0, abs=0.02)
    assert abs(t) < 1.0

  def test_off_when_it_must_be(self, monkeypatch):
    from cereal import log
    c = _controls(monkeypatch); _drive(c, 1.0, 12.0)
    assert c.LaC.rampilot_bend_ff > 0.2
    c.sm.good["liveTorqueParameters"] = False                         # learner message lost: fades out
    before = c.LaC.rampilot_bend_ff; _drive(c, 1.0, 0.01)
    assert before - c.LaC.rampilot_bend_ff < 0.001
    _drive(c, 1.0, 4.0); assert c.LaC.rampilot_bend_ff == 0.0
    c.sm.good["liveTorqueParameters"] = True; _drive(c, 1.0, 12.0); assert c.LaC.rampilot_bend_ff > 0.2
    c.sm["selfdriveState"].active = False                             # steering off
    assert _drive(c, 1.0, 0.01) == 0.0 and c.LaC.rampilot_bend_ff == 0.0
    c.sm["selfdriveState"].active = True; _drive(c, 1.0, 12.0, v=19.0)
    assert c.LaC.rampilot_bend_ff == 0.0                              # below 45 mph
    _drive(c, 0.0, 10.0)
    c.sm["modelV2"].meta.laneChangeState = log.LaneChangeState.laneChangeStarting
    c.sm["modelV2"].meta.laneChangeDirection = log.LaneChangeDirection.right
    _drive(c, 1.0, 5.0)
    assert c.LaC.rampilot_bend_ff == 0.0                              # a lane change on straight road

  def test_first_cycles_before_any_learner_message(self, monkeypatch):
    c = _controls(monkeypatch)
    c.sm.good["liveTorqueParameters"] = False
    c.sm["liveTorqueParameters"].latAccelFactorFiltered = 0.0
    _drive(c, 1.0, 5.0)
    assert c.LaC.rampilot_bend_ff == 0.0

  @pytest.mark.parametrize("name", ["TOYOTA_RAV4", "HONDA_CIVIC", "RAM_HD_5TH_GEN"])
  def test_other_cars_run_without_it(self, monkeypatch, name):
    c = _controls(monkeypatch, name)
    assert c.bend_strength is None
    c.sm["carState"].vEgo = HWY
    c.sm["modelV2"].action.desiredCurvature = 1.0 / HWY ** 2
    c.state_control()
    assert getattr(c.LaC, "rampilot_bend_ff", 0.0) == 0.0


class TestWiring:
  src = (ROOT / "selfdrive/controls/controlsd.py").read_text(encoding="utf-8").replace("\r\n", "\n")

  def test_built_after_the_controller_and_only_when_it_applies(self):
    assert self.src.index("self.LaC = LatControlTorque(") < self.src.index("self.bend_strength = rampilot_bend_strength.BendStrength(")
    assert re.search(r"BendStrength\(self\.CP\.lateralTuning\.torque\.latAccelFactor\) \\\n\s+if rampilot_bend_strength\.applies\(self\.CP\) else None", self.src)

  def test_called_once_per_cycle_before_the_controller(self):
    body = self.src.split("def state_control(self):")[1].split("def publish(")[0]
    assert body.count("self.bend_strength.update(") == 1
    i_clip = body.index("clip_curvature("); i_bend = body.index("self.bend_strength.update("); i_lac = body.index("self.LaC.update(")
    assert i_clip < i_bend < i_lac

  def test_arguments(self):
    call = re.sub(r"\s+", " ", self.src.split("self.bend_strength.update(")[1].split("steer,")[0])
    assert call.startswith("CC.latActive and not nnlc, CS.vEgo, self.desired_curvature * CS.vEgo ** 2, "
                           "lp.roll * ACCELERATION_DUE_TO_GRAVITY, learned, in_lane_change)")
    assert "if self.sm.all_checks(['liveTorqueParameters']) else None" in self.src

  def test_stock_learner_still_excludes_chrysler(self):
    # If a merge adds chrysler to torqued's ALLOWED_CARS, the stock branch would change the factor itself and this
    # module would add to it. This test fails so that the merge is reviewed.
    torqued = (ROOT / "selfdrive/locationd/torqued.py").read_text(encoding="utf-8")
    allowed = re.search(r"^ALLOWED_CARS = \[(.*)\]$", torqued, re.M)
    assert allowed and "chrysler" not in allowed.group(1)
