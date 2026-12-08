"""RamPilot curve hold: an automatic lane change waits while the truck is about to enter a curve toward its side.
The module tests run without cereal or a device (python -m unittest from this folder, or pytest). The DesireHelper
tests need cereal and are skipped without it; they use a stand-in Params (AutoLaneChangeTimer 2 = 0.5 s, as on the
truck)."""
import importlib.util
import pathlib
import re
import sys
import types
import unittest

_HERE = pathlib.Path(__file__).resolve().parent
_ROOT = _HERE.parents[3]
_spec = importlib.util.spec_from_file_location("rampilot_lc_curve_hold", _HERE.parent / "rampilot_lc_curve_hold.py")
ch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ch)

T_IDXS = [10.0 * (i / 32) ** 2 for i in range(33)]   # the model's plan times (ModelConstants.T_IDXS)
V = 33.0
DT = ch.DT_MDL


def plan(accel_at, v=V):
  """A plan whose lateral acceleration (positive = right, as in the logs) at plan time t is accel_at(t)."""
  return (T_IDXS, [v] * len(T_IDXS), [accel_at(t) / v for t in T_IDXS])


def curve(a, lo=0.0, hi=10.0):
  return plan(lambda t: a if lo <= t <= hi else 0.0)


def entering(a):
  """Straight now, a curve of `a` from 2 s ahead: the truck is about to enter it."""
  return curve(a, 2.0, 10.0)


STRAIGHT = curve(0.0)

# Real plans from the truck's logs, taken from the last modelV2 before each lane change started, as lateral
# acceleration toward the lane-change side at each plan time (lc_plan_at_start.py).
# 433 (12/7, CGWM, 79 mph, right): ended in a right-hand curve, 0.74 m past the new centre, side 0.08 m over the line.
REAL_433_RIGHT_INTO_CURVE = [
  -0.1, -0.088, -0.082, -0.065, -0.048, -0.022, -0.005, 0.012, 0.028, 0.041, 0.047, 0.05, 0.063, 0.071, 0.093, 0.103,
  0.134, 0.181, 0.238, 0.301, 0.369, 0.447, 0.542, 0.641, 0.758, 0.86, 0.948, 1.009, 1.051, 1.082, 1.068, 1.057, 1.022]
# 411 (11/30, 85 mph, right, in a curve that tightened): 1.28 m past the new centre, side 0.91 m over the line.
REAL_411_RIGHT_INTO_CURVE = [
  1.118, 1.123, 1.136, 1.161, 1.203, 1.256, 1.302, 1.344, 1.396, 1.457, 1.517, 1.566, 1.603, 1.62, 1.621, 1.617, 1.596,
  1.567, 1.524, 1.471, 1.409, 1.344, 1.27, 1.19, 1.111, 1.05, 0.99, 0.941, 0.915, 0.982, 1.01, 0.987, 0.92]
# 433 (12/7, CGWM, 79 mph, left) on straight road: 0.06 m past centre.
REAL_433_LEFT_STRAIGHT = [
  -0.039, -0.034, -0.032, -0.019, -0.007, 0.019, 0.033, 0.034, 0.039, 0.043, 0.037, 0.03, 0.027, 0.022, 0.012, 0.004,
  0.002, -0.012, -0.007, -0.008, -0.006, 0.001, -0.005, -0.006, -0.011, -0.007, -0.011, -0.007, -0.008, -0.011,
  -0.005, -0.012, -0.005]


def real_plan(toward_side, toward_right, v=35.0):
  side = 1.0 if toward_right else -1.0
  return (T_IDXS, [v] * 33, [side * a / v for a in toward_side])


class CurveHoldModuleTests(unittest.TestCase):
  def test_settings(self):
    self.assertEqual(ch.HOLD_ACCEL, 0.3)
    self.assertEqual(ch.RELEASE_ACCEL, 0.2)
    self.assertEqual(ch.RELEASE_TIME, 0.5)
    self.assertEqual(ch.LOOK_AHEAD, (3.0, 8.0))
    self.assertEqual(ch.MIN_SPEED, 25.0)
    self.assertEqual(ch.MAX_HOLD, 3.0)

  def test_plan_times_match_the_model(self):
    self.assertEqual(len(T_IDXS), 33)
    self.assertAlmostEqual(T_IDXS[-1], 10.0)
    self.assertEqual(len([t for t in T_IDXS if 3.0 <= t <= 8.0]), 11)

  def test_side_sign(self):
    self.assertAlmostEqual(ch.curve_entry(True, entering(0.6)), 0.6)
    self.assertAlmostEqual(ch.curve_entry(False, entering(0.6)), -0.6)
    self.assertAlmostEqual(ch.curve_entry(False, entering(-0.6)), 0.6)
    self.assertAlmostEqual(ch.curve_entry(True, entering(-0.6)), -0.6)

  def test_only_three_to_eight_seconds_ahead_counts(self):
    self.assertLessEqual(ch.curve_entry(True, curve(2.0, 0.5, 2.9)), 0.0)
    self.assertLessEqual(ch.curve_entry(True, curve(2.0, 8.1, 10.0)), 0.0)
    self.assertAlmostEqual(ch.curve_entry(True, curve(2.0, 3.0, 3.2)), 2.0)
    self.assertAlmostEqual(ch.curve_entry(True, curve(2.0, 7.6, 8.0)), 2.0)

  def test_largest_value_in_the_window_counts(self):
    self.assertAlmostEqual(ch.curve_entry(True, plan(lambda t: 0.9 if 5.0 <= t <= 5.7 else 0.0)), 0.9)

  def test_steady_curve_does_not_count(self):
    for a in (0.5, 1.0, 2.0):
      with self.subTest(a=a):
        self.assertAlmostEqual(ch.curve_entry(True, curve(a)), 0.0)
        self.assertFalse(ch.LaneChangeCurveHold().update(V, True, curve(a)))

  def test_tightening_curve_counts_the_difference(self):
    p = plan(lambda t: 0.5 if t < 3.0 else 1.0)
    self.assertAlmostEqual(ch.curve_entry(True, p), 0.5)
    self.assertTrue(ch.LaneChangeCurveHold().update(V, True, p))

  def test_turning_the_other_way_now_counts_as_zero(self):
    p = plan(lambda t: -0.5 if t < 3.0 else 0.5)     # an S-bend: left now, right ahead, right lane change
    self.assertAlmostEqual(ch.curve_entry(True, p), 0.5)
    self.assertTrue(ch.LaneChangeCurveHold().update(V, True, p))

  def test_unusable_plans_hold_nothing(self):
    nan_plan = (T_IDXS, [V] * 33, [float("nan")] * 33)
    late_start = ([t + 0.5 for t in T_IDXS], [V] * 33, [1.0 / V] * 33)
    for name, p in (("none", None), ("empty tuple", ()), ("one list", (T_IDXS,)), ("two lists", (T_IDXS, [V] * 33)),
                    ("nan", nan_plan), ("empty lists", ([], [], [])), ("number", 5), ("not starting now", late_start)):
      with self.subTest(name):
        self.assertIsNone(ch.curve_entry(True, p))
        self.assertFalse(ch.LaneChangeCurveHold().update(V, True, p))
    self.assertIsNone(ch.curve_entry(None, entering(1.0)))
    self.assertFalse(ch.LaneChangeCurveHold().update(V, None, entering(1.0)))

  def test_short_or_mismatched_lists_use_the_common_length(self):
    t, vx, wz = entering(0.8)
    self.assertAlmostEqual(ch.curve_entry(True, (t, vx[:25], wz)), 0.8)   # plan points up to 5.6 s
    self.assertIsNone(ch.curve_entry(True, (t, vx[:10], wz)))             # nothing reaches 3 s

  def test_holds_from_the_hold_level(self):
    h = ch.LaneChangeCurveHold()
    self.assertFalse(h.update(V, True, entering(0.299)))
    self.assertTrue(h.update(V, True, entering(0.3)))

  def test_release_needs_half_a_second_under_the_release_level(self):
    h = ch.LaneChangeCurveHold()
    self.assertTrue(h.update(V, True, entering(0.8)))
    for _ in range(40):                      # between the levels: stays held
      self.assertTrue(h.update(V, True, entering(0.25)))
    n = int(round(ch.RELEASE_TIME / DT))
    for _ in range(n - 1):
      self.assertTrue(h.update(V, True, entering(0.1)))
    self.assertFalse(h.update(V, True, entering(0.1)))
    self.assertFalse(h.update(V, True, entering(0.25)))   # not held again below the hold level

  def test_release_timer_restarts_when_the_curve_comes_back(self):
    h = ch.LaneChangeCurveHold()
    h.update(V, True, entering(0.8))
    for _ in range(5):
      h.update(V, True, entering(0.1))
    self.assertTrue(h.update(V, True, entering(0.22)))
    n = int(round(ch.RELEASE_TIME / DT))
    for _ in range(n - 1):
      self.assertTrue(h.update(V, True, entering(0.1)))
    self.assertFalse(h.update(V, True, entering(0.1)))

  def test_entering_the_curve_ends_the_wait(self):
    h = ch.LaneChangeCurveHold()
    self.assertTrue(h.update(V, True, entering(1.0)))
    n = int(round(ch.RELEASE_TIME / DT))
    results = [h.update(V, True, curve(1.0)) for _ in range(n)]   # in the curve now: same turning now and ahead
    self.assertEqual(results, [True] * (n - 1) + [False])

  def test_below_min_speed_no_wait_begins(self):
    h = ch.LaneChangeCurveHold()
    for _ in range(20):
      self.assertFalse(h.update(24.9, True, entering(1.5)))
    self.assertIsNone(h.entry)
    self.assertTrue(h.update(25.0, True, entering(1.5)))

  def test_a_speed_dip_or_a_bad_plan_never_ends_a_wait(self):
    nan_plan = (T_IDXS, [V] * 33, [float("nan")] * 33)
    for name, v, p in (("speed dip", 24.0, STRAIGHT), ("unusable plan", V, nan_plan), ("no plan", V, None)):
      with self.subTest(name):
        h = ch.LaneChangeCurveHold()
        self.assertTrue(h.update(V, True, entering(1.0)))
        for _ in range(20):                                   # 1 s of dip / bad plans: still waiting
          self.assertTrue(h.update(v, True, p))
        self.assertEqual(h.under_release, 0.0)                # and none of it counts toward the release
        n = int(round(ch.RELEASE_TIME / DT))
        results = [h.update(V, True, STRAIGHT) for _ in range(n)]
        self.assertEqual(results, [True] * (n - 1) + [False])

  def test_a_long_wait_becomes_nudge_only(self):
    h = ch.LaneChangeCurveHold()
    n = int(round(ch.MAX_HOLD / DT))
    results = [h.update(V, True, entering(1.0)) for _ in range(n)]
    self.assertTrue(all(results))
    self.assertTrue(h.nudge_only)
    for p in (STRAIGHT, curve(1.0), entering(-1.0), None):     # nothing brings the automatic start back
      for _ in range(30):
        self.assertTrue(h.update(V, True, p))
    h.reset()
    self.assertFalse(h.nudge_only)
    self.assertFalse(h.update(V, True, STRAIGHT))

  def test_just_under_the_limit_still_goes_on_its_own(self):
    h = ch.LaneChangeCurveHold()
    n_rel = int(round(ch.RELEASE_TIME / DT))
    n_wait = int(round(ch.MAX_HOLD / DT)) - n_rel        # waiting frames + release frames - 1 = 59 frames held
    for _ in range(n_wait):
      self.assertTrue(h.update(V, True, entering(1.0)))
    results = [h.update(V, True, curve(1.0)) for _ in range(n_rel)]
    self.assertEqual(results, [True] * (n_rel - 1) + [False])
    self.assertFalse(h.nudge_only)

  def test_waiting_adds_up_over_the_blinker(self):
    h = ch.LaneChangeCurveHold()
    n_rel = int(round(ch.RELEASE_TIME / DT))
    for _ in range(30):                                   # 1.5 s waiting
      h.update(V, True, entering(1.0))
    for _ in range(n_rel):                                # released after 0.5 s more
      h.update(V, True, curve(1.0))
    self.assertFalse(h.held)
    self.assertAlmostEqual(h.hold_time, (30 + n_rel - 1) * DT)
    left = int(round((ch.MAX_HOLD - h.hold_time) / DT))
    results = [h.update(V, True, entering(2.0)) for _ in range(left)]   # a second curve entry, same blinker
    self.assertTrue(all(results))
    self.assertTrue(h.nudge_only)

  def test_curve_bending_away_never_holds(self):
    h = ch.LaneChangeCurveHold()
    for _ in range(50):
      self.assertFalse(h.update(V, True, entering(-2.0)))
      self.assertFalse(h.update(V, False, entering(2.0)))

  def test_reset(self):
    h = ch.LaneChangeCurveHold()
    for _ in range(80):
      h.update(V, True, entering(1.0))
    self.assertTrue(h.nudge_only)
    h.reset()
    self.assertFalse(h.held)
    self.assertFalse(h.nudge_only)
    self.assertIsNone(h.entry)
    self.assertEqual(h.under_release, 0.0)
    self.assertEqual(h.hold_time, 0.0)

  def test_real_lane_changes_from_the_truck(self):
    for name, prof, right, expect in (("433 right into a curve", REAL_433_RIGHT_INTO_CURVE, True, True),
                                       ("411 right into a tightening curve", REAL_411_RIGHT_INTO_CURVE, True, True),
                                       ("433 left on a straight", REAL_433_LEFT_STRAIGHT, False, False)):
      with self.subTest(name):
        self.assertEqual(ch.LaneChangeCurveHold().update(35.0, right, real_plan(prof, right)), expect)
        # the same plan seen from the other side is a curve bending away: never held
        self.assertFalse(ch.LaneChangeCurveHold().update(35.0, not right, real_plan(prof, right)))
    self.assertAlmostEqual(ch.curve_entry(True, real_plan(REAL_433_RIGHT_INTO_CURVE, True)), 1.051, places=3)  # 7.66 s
    self.assertAlmostEqual(ch.curve_entry(True, real_plan(REAL_411_RIGHT_INTO_CURVE, True)), 1.524 - 1.118, places=3)


def _desire_helper():
  """Import DesireHelper with a stand-in Params. Skips when cereal is not importable here."""
  try:
    from cereal import log  # noqa: F401
  except Exception as e:  # pragma: no cover - depends on the machine
    raise unittest.SkipTest(f"cereal not available here: {e}")

  class FakeParams:
    values = {"AutoLaneChangeTimer": 2, "LaneTurnValue": 19.0}

    def get(self, key, return_default=False):
      return self.values.get(key)

    def get_bool(self, key):
      return False

  fake = types.ModuleType("openpilot.common.params")
  fake.Params = FakeParams
  saved = sys.modules.get("openpilot.common.params")
  sys.modules["openpilot.common.params"] = fake
  try:
    for m in ("openpilot.selfdrive.controls.lib.desire_helper", "openpilot.sunnypilot.selfdrive.controls.lib.auto_lane_change",
              "openpilot.sunnypilot.selfdrive.controls.lib.lane_turn_desire"):
      sys.modules.pop(m, None)
    import openpilot.selfdrive.controls.lib.desire_helper as dh
  finally:
    if saved is not None:
      sys.modules["openpilot.common.params"] = saved
    else:
      sys.modules.pop("openpilot.common.params", None)
  return dh


def carstate(v=V, right=True, blinker=True, pressed=False, torque=0.0, blind=False, brake=False):
  return types.SimpleNamespace(vEgo=v, leftBlinker=blinker and not right, rightBlinker=blinker and right,
                               steeringPressed=pressed, steeringTorque=torque, leftBlindspot=blind and not right,
                               rightBlindspot=blind and right, brakePressed=brake)


class DesireHelperCurveHoldTests(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    cls.dh = _desire_helper()
    cls.S = cls.dh.LaneChangeState
    cls.D = cls.dh.LaneChangeDirection

  def run_frames(self, DH, n, cs, model_plan, lane_change_prob=0.0):
    states = []
    for _ in range(n):
      DH.update(cs, True, lane_change_prob, model_plan)
      states.append(DH.lane_change_state)
    return states

  def first_start(self, states):
    return next((k for k, s in enumerate(states) if s == self.S.laneChangeStarting), None)

  def fresh(self, right=True, v=V):
    DH = self.dh.DesireHelper()
    DH.update(carstate(v=v, right=right, blinker=False), True, 0.0)
    return DH

  def test_stock_call_without_a_plan_starts_after_the_half_second_timer(self):
    DH = self.fresh()
    states = []
    for _ in range(40):
      DH.update(carstate(), True, 0.0)
      states.append(DH.lane_change_state)
    k = self.first_start(states)
    self.assertIsNotNone(k)
    self.assertLessEqual(k * DT, 0.7)

  def test_straight_plan_starts_like_stock(self):
    for right in (True, False):
      with self.subTest(right=right):
        stock, held = self.fresh(right), self.fresh(right)
        s1 = self.run_frames(stock, 40, carstate(right=right), None)
        s2 = self.run_frames(held, 40, carstate(right=right), STRAIGHT)
        self.assertEqual(s1, s2)
        self.assertIsNotNone(self.first_start(s2))

  def test_steady_curve_does_not_wait(self):
    for right in (True, False):
      with self.subTest(right=right):
        stock, held = self.fresh(right), self.fresh(right)
        self.assertEqual(self.run_frames(stock, 40, carstate(right=right), None),
                         self.run_frames(held, 40, carstate(right=right), curve(1.2 if right else -1.2)))

  def test_automatic_start_waits_for_a_curve_entry_toward_its_side_then_goes(self):
    for right in (True, False):
      with self.subTest(right=right):
        DH = self.fresh(right)
        states = self.run_frames(DH, 40, carstate(right=right), entering(0.8 if right else -0.8))    # 2 s
        self.assertNotIn(self.S.laneChangeStarting, states)
        self.assertEqual(states[-1], self.S.preLaneChange)
        self.assertTrue(DH.lane_change_curve_held)
        after = self.run_frames(DH, 30, carstate(right=right), curve(0.8 if right else -0.8))      # in the curve
        self.assertEqual(self.first_start(after), int(round(0.5 / DT)) - 1)
        self.assertEqual(DH.lane_change_direction, self.D.right if right else self.D.left)
        self.assertFalse(DH.lane_change_curve_held)

  def test_a_long_wait_leaves_it_to_a_nudge(self):
    for right in (True, False):
      with self.subTest(right=right):
        DH = self.fresh(right)
        toward = 0.8 if right else -0.8
        states = self.run_frames(DH, 80, carstate(right=right), entering(toward))                   # 4 s
        states += self.run_frames(DH, 60, carstate(right=right), curve(toward))                     # in the curve
        states += self.run_frames(DH, 60, carstate(right=right), STRAIGHT)                          # and past it
        self.assertNotIn(self.S.laneChangeStarting, states)
        self.assertTrue(DH.curve_hold.nudge_only)
        DH.update(carstate(right=right, pressed=True, torque=-1.0 if right else 1.0), True, 0.0, STRAIGHT)
        self.assertEqual(DH.lane_change_state, self.S.laneChangeStarting)

  def test_the_real_message_builder_lists_work(self):
    from cereal import log
    msg = log.Event.new_message()
    msg.init('modelV2')
    mv = msg.modelV2
    p = real_plan(REAL_433_RIGHT_INTO_CURVE, True)
    mv.orientationRate.t = p[0]
    mv.velocity.x = p[1]
    mv.orientationRate.z = p[2]
    built = (mv.orientationRate.t, mv.velocity.x, mv.orientationRate.z)   # what the model processes pass
    self.assertAlmostEqual(ch.curve_entry(True, built), 1.051, places=4)
    DH = self.fresh()
    states = self.run_frames(DH, 20, carstate(v=35.0), built)
    self.assertNotIn(self.S.laneChangeStarting, states)
    self.assertTrue(DH.lane_change_curve_held)

  def test_curve_bending_away_does_not_wait(self):
    states = self.run_frames(self.fresh(), 40, carstate(right=True), entering(-1.5))
    self.assertIsNotNone(self.first_start(states))

  def test_driver_nudge_starts_at_once_before_a_curve(self):
    for right in (True, False):
      with self.subTest(right=right):
        DH = self.fresh(right)
        toward = entering(1.0 if right else -1.0)
        self.run_frames(DH, 20, carstate(right=right), toward)
        self.assertEqual(DH.lane_change_state, self.S.preLaneChange)
        DH.update(carstate(right=right, pressed=True, torque=-1.0 if right else 1.0), True, 0.0, toward)
        self.assertEqual(DH.lane_change_state, self.S.laneChangeStarting)

  def test_blind_spot_still_blocks_after_the_wait_ends(self):
    DH = self.fresh()
    self.run_frames(DH, 20, carstate(), entering(1.0))
    self.assertTrue(DH.lane_change_curve_held)
    self.assertNotIn(self.S.laneChangeStarting, self.run_frames(DH, 40, carstate(blind=True), STRAIGHT))
    self.assertFalse(DH.lane_change_curve_held)               # the wait ended; the blind spot alone blocked
    DH.update(carstate(), True, 0.0, STRAIGHT)
    self.assertEqual(DH.lane_change_state, self.S.laneChangeStarting)

  def test_no_wait_carries_into_the_next_waiting_phase(self):
    DH = self.fresh()
    self.run_frames(DH, 80, carstate(), entering(1.0))
    self.assertTrue(DH.curve_hold.nudge_only)
    DH.update(carstate(pressed=True, torque=-1.0), True, 1.0, entering(1.0))    # nudge: the lane change starts
    self.assertEqual(DH.lane_change_state, self.S.laneChangeStarting)
    states = self.run_frames(DH, 60, carstate(), STRAIGHT, lane_change_prob=0.0)  # finishes, blinker still on
    self.assertIn(self.S.laneChangeFinishing, states)
    self.assertEqual(states[-1], self.S.preLaneChange)
    self.assertFalse(DH.curve_hold.nudge_only)
    self.assertFalse(DH.curve_hold.held)
    self.assertEqual(DH.curve_hold.hold_time, 0.0)

  def test_a_lane_change_under_way_is_not_touched(self):
    DH = self.fresh()
    self.assertIsNotNone(self.first_start(self.run_frames(DH, 20, carstate(), STRAIGHT, lane_change_prob=1.0)))
    after = self.run_frames(DH, 40, carstate(), entering(2.0), lane_change_prob=1.0)
    self.assertTrue(all(s == self.S.laneChangeStarting for s in after))
    self.assertFalse(DH.lane_change_curve_held)

  def test_below_min_speed_does_not_wait(self):
    states = self.run_frames(self.fresh(v=24.0), 40, carstate(v=24.0), entering(2.0))
    self.assertIsNotNone(self.first_start(states))

  def test_wait_resets_when_the_blinker_goes_off(self):
    DH = self.fresh()
    self.run_frames(DH, 10, carstate(), entering(1.0))
    self.assertTrue(DH.lane_change_curve_held)
    DH.update(carstate(blinker=False), True, 0.0, entering(1.0))
    self.assertEqual(DH.lane_change_state, self.S.off)
    self.assertFalse(DH.lane_change_curve_held)
    self.assertFalse(DH.curve_hold.held)


class WiringTests(unittest.TestCase):
  MODELDS = ("selfdrive/modeld/modeld.py", "sunnypilot/modeld/modeld.py", "sunnypilot/modeld_v2/modeld.py")

  def test_every_model_process_passes_its_plan(self):
    for rel in self.MODELDS:
      with self.subTest(rel):
        src = (_ROOT / rel).read_text()
        calls = re.findall(r"DH\.update\((.*?)\)\)", src, re.S)
        self.assertEqual(len(calls), 1)
        self.assertIn("model_plan=(mv2.orientationRate.t, mv2.velocity.x, mv2.orientationRate.z", calls[0])
        self.assertIn("mv2 = modelv2_send.modelV2", src)
        self.assertLess(src.index("fill_model_msg(drivingdata_send, modelv2_send"), src.index("DH.update("))

  def test_desire_helper_gates_only_the_automatic_start(self):
    src = (_ROOT / "selfdrive/controls/lib/desire_helper.py").read_text()
    self.assertIn("(torque_applied or (self.alc.auto_lane_change_allowed and not self.lane_change_curve_held))", src)
    self.assertEqual(src.count("self.curve_hold.update("), 1)


if __name__ == "__main__":
  unittest.main()
