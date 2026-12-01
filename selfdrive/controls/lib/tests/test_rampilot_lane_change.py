"""RamPilot lane-change smoother: only the rate of the request is limited, only during a lane change and its tail;
gently for the first swing into the new lane, faster for everything after it.
Runs without cereal or a device: python -m unittest from this folder, or pytest."""
import ast
import importlib.util
import math
import pathlib
import re
import unittest
from types import SimpleNamespace

_HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("rampilot_lane_change", _HERE.parent / "rampilot_lane_change.py")
rlc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rlc)
LaneChangeSmoother = rlc.LaneChangeSmoother
RIGHT, LEFT, NONE = rlc.LC_RIGHT, rlc.LC_LEFT, rlc.LC_NONE

V = 30.0                      # m/s
DT = rlc.DT_CTRL
STEP = rlc.LC_MAX_LAT_JERK / V ** 2 * DT             # gentle, per tick
STEP_FAST = rlc.LC_MAX_LAT_JERK_BACK / V ** 2 * DT   # everything else, per tick


def jerk(out, prev=0.0, v=V):
    return (out - prev) * v ** 2 / DT


def clip(prev, new, v=V):
    """Stock clip_curvature's rate limit (5 m/s^3), which runs after the smoother in controlsd."""
    step = 5.0 / v ** 2 * DT
    return min(max(new, prev - step), prev + step)


def drive(smoother, requests, side, v=V, in_lc_ticks=None):
    """controlsd's loop: smoother, then the stock limit, previous command fed back. Returns the commands."""
    prev, out = 0.0, []
    for k, req in enumerate(requests):
        in_lc = k < (in_lc_ticks if in_lc_ticks is not None else len(requests))
        new = smoother.update(in_lc, v, prev, req, direction=side if in_lc else NONE) if smoother else req
        prev = clip(prev, new, v)
        out.append(prev)
    return out


def model_lane_change(side, peak=1.0, period=4.0, after=3.0, v=V, base=0.0):
    """A model-style request (lateral acceleration, m/s^2): one sine period, toward the side then the counter-steer,
    then straight. Returned as curvature; `base` is a curve the lane change happens in."""
    n, m = int(round(period / DT)), int(round(after / DT))
    acc = [side * peak * math.sin(2 * math.pi * k / n) for k in range(n)] + [0.0] * m
    return [(a + base) / v ** 2 for a in acc], n


class SmootherTests(unittest.TestCase):
    def test_default_rates(self):
        self.assertEqual(rlc.LC_MAX_LAT_JERK, 0.75)
        self.assertEqual(rlc.LC_MAX_LAT_JERK_BACK, 2.5)
        self.assertEqual(rlc.LC_MIN_SWING, 0.2)

    def test_first_swing_toward_the_side_is_gentle_and_the_other_way_is_faster(self):
        for side in (RIGHT, LEFT):
            with self.subTest(side=side):
                s = LaneChangeSmoother()
                self.assertAlmostEqual(jerk(s.update(True, V, 0.0, side * 0.004, direction=side)), side * 0.75)
                self.assertTrue(s.first_swing)
                s = LaneChangeSmoother()
                self.assertAlmostEqual(jerk(s.update(True, V, 0.0, -side * 0.004, direction=side)), -side * 2.5)

    def test_unknown_direction_uses_the_faster_limit_both_ways(self):
        for target in (-0.004, 0.004):
            s = LaneChangeSmoother()
            self.assertAlmostEqual(jerk(s.update(True, V, 0.0, target)), math.copysign(2.5, target))
            self.assertEqual(s.direction, NONE)
            self.assertFalse(s.first_swing)

    def test_outside_a_lane_change_the_request_passes_unchanged(self):
        s = LaneChangeSmoother()
        self.assertEqual(s.update(False, V, 0.0, 0.004, direction=RIGHT), 0.004)
        self.assertFalse(s.active)
        self.assertEqual(s.direction, NONE)

    def test_during_a_lane_change_only_the_rate_is_limited(self):
        s = LaneChangeSmoother()
        prev, target = 0.0, 0.8 / V ** 2          # a 0.8 m/s^2 request toward the new lane appearing at once
        out = s.update(True, V, prev, target, direction=RIGHT)
        self.assertAlmostEqual(out, STEP)
        for _ in range(200):                      # 2 s later the full request is reached: no cap on size
            prev = s.update(True, V, prev, target, direction=RIGHT)
        self.assertAlmostEqual(prev, target)

    def test_jerk_in_lateral_acceleration_is_the_limit(self):
        for side, step_jerk in ((RIGHT, rlc.LC_MAX_LAT_JERK), (LEFT, rlc.LC_MAX_LAT_JERK_BACK)):
            s = LaneChangeSmoother()
            prev = 0.0
            for _ in range(10):                   # 0.1 s of a rightward request
                prev = s.update(True, V, prev, 1.0 / V ** 2, direction=side)
            self.assertAlmostEqual(prev * V ** 2, step_jerk * 0.1, places=9)

    def test_whole_lane_change_counter_steer_is_released_at_the_fast_rate(self):
        """Review finding: with a direction-only rule the release of the counter-steer (moving back toward the side)
        stayed at 0.75 and held the truck toward the lane it left. Run the whole lane change: entry gentle, then the
        command follows the model's steer back AND the release of the counter-steer."""
        for side in (RIGHT, LEFT):
            with self.subTest(side=side):
                req, n = model_lane_change(side)
                s = LaneChangeSmoother()
                out = drive(s, req, side, in_lc_ticks=n)
                acc = [o * V ** 2 for o in out]
                model = [r * V ** 2 for r in req]
                rise = [(acc[k] - acc[k - 1]) * side / DT for k in range(1, n // 4)]
                self.assertLessEqual(max(rise), 0.75 + 1e-9)            # the swing in stays gentle
                # once the model is past its first peak and steering back, the command never lags it by more than
                # the fast limit's catch-up: within 0.01 m/s^2 from 2.6 s on (counter-steer and its release)
                lag = max(abs(acc[k] - model[k]) for k in range(int(2.6 / DT), len(req)))
                self.assertLess(lag, 0.01)
                # sideways speed the command adds versus the model after the steer back: none (open loop). The only
                # difference left is the gentle entry, identical to the first version's.
                dv_after = sum(acc[k] - model[k] for k in range(int(2.6 / DT), len(req))) * DT
                self.assertLess(abs(dv_after), 0.005)
                first = [o * V ** 2 for o in drive(LaneChangeSmoother(max_lat_jerk_back=0.75), req, side, in_lc_ticks=n)]
                self.assertEqual(acc[:n // 4], first[:n // 4])
                self.assertTrue(abs(acc[n + 50]) < 0.02)            # straight 0.5 s after the model is

    def test_direction_only_rule_would_hold_the_counter_steer(self):
        """The rejected rewrite (0.75 for any move toward the side, all the way through) is this smoother with a first
        swing that never ends. It keeps asking for counter-steer after the model lets go: what the review caught."""
        req, n = model_lane_change(RIGHT)
        acc = [o * V ** 2 for o in drive(LaneChangeSmoother(min_swing=1e9), req, RIGHT, in_lc_ticks=n)]
        model = [r * V ** 2 for r in req]
        dv_after = sum(acc[k] - model[k] for k in range(int(2.6 / DT), len(req))) * DT
        self.assertLess(dv_after, -0.1)            # toward the old lane

    def test_first_version_symmetric_setting_holds_the_counter_steer(self):
        """The same lane change through 0.75 both ways (the first version): the command still asks for counter-steer
        well after the model has let go. Documents what the fix changes."""
        req, n = model_lane_change(RIGHT)
        out = drive(LaneChangeSmoother(max_lat_jerk_back=0.75), req, RIGHT, in_lc_ticks=n)
        acc = [o * V ** 2 for o in out]
        model = [r * V ** 2 for r in req]
        self.assertGreater(max(abs(acc[k] - model[k]) for k in range(int(2.6 / DT), len(req))), 0.3)

    def test_the_first_swing_ends_at_half_the_peak_and_never_restarts_in_that_lane_change(self):
        s = LaneChangeSmoother()
        prev = 0.0
        for a in (0.2, 0.6, 1.0, 0.8, 0.51):     # m/s^2 requests toward the right
            prev = s.update(True, V, prev, a / V ** 2, direction=RIGHT)
            self.assertTrue(s.first_swing)
        s.update(True, V, prev, 0.5 / V ** 2, direction=RIGHT)
        self.assertFalse(s.first_swing)
        s.update(True, V, prev, 2.0 / V ** 2, direction=RIGHT)    # a later request toward the side: still fast
        self.assertFalse(s.first_swing)
        self.assertAlmostEqual(s.update(True, V, 0.0, 1.0, direction=RIGHT), STEP_FAST)

    def test_a_swing_below_the_minimum_never_ends_the_first_swing(self):
        s = LaneChangeSmoother()
        for a in (0.1, 0.19, 0.0, -0.1, 0.15, 0.0):
            s.update(True, V, 0.0, a / V ** 2, direction=RIGHT)
        self.assertTrue(s.first_swing)

    def test_a_lane_change_in_a_curve_is_measured_from_the_curve(self):
        """A right lane change in a left-hand curve (-0.5 m/s^2): the swing in rises through zero and must stay
        gentle the whole way; the steer back to the curve is fast."""
        base = -0.5 / V ** 2
        s = LaneChangeSmoother()
        prev = base
        for a in (-0.4, -0.2, 0.0, 0.2, 0.4):     # still the first swing, though the curvature changes sign
            out = s.update(True, V, prev, 2.0 / V ** 2, direction=RIGHT)
            self.assertAlmostEqual(out - prev, STEP)
            prev = a / V ** 2
        self.assertTrue(s.first_swing)
        s.update(True, V, prev, base, direction=RIGHT)          # back to the curve: past half the swing
        self.assertFalse(s.first_swing)

    def test_the_limits_and_direction_hold_for_the_tail_then_release(self):
        s = LaneChangeSmoother()
        s.update(True, V, 0.0, 0.0, direction=RIGHT)
        steps = int(round(rlc.LC_TAIL_S / DT))
        for _ in range(steps - 1):                # the model clears the direction when the lane change ends
            self.assertAlmostEqual(s.update(False, V, 0.0, 0.01, direction=NONE), STEP)   # tiny swing: still first
            self.assertEqual(s.direction, RIGHT)
        s.update(False, V, 0.0, 0.01)
        self.assertEqual(s.direction, NONE)       # forgotten with the tail
        self.assertFalse(s.first_swing)
        self.assertEqual(s.update(False, V, 0.0, 0.01), 0.01)   # released

    def test_in_the_tail_after_the_steer_back_both_ways_are_fast(self):
        s = LaneChangeSmoother()
        s.update(True, V, 0.0, 1.0 / V ** 2, direction=RIGHT)
        s.update(True, V, 0.0, 0.0, direction=RIGHT)              # the model turns back
        self.assertFalse(s.first_swing)
        self.assertAlmostEqual(s.update(False, V, 0.0, 0.01), STEP_FAST)
        self.assertAlmostEqual(s.update(False, V, 0.0, -0.01), -STEP_FAST)

    def test_a_new_lane_change_the_other_way_takes_its_own_direction(self):
        s = LaneChangeSmoother()
        s.update(True, V, 0.0, 0.0, direction=RIGHT)
        for _ in range(20):
            s.update(False, V, 0.0, 0.0)          # in the right lane change's tail
        self.assertAlmostEqual(s.update(True, V, 0.0, -0.01, direction=LEFT), -STEP)
        self.assertEqual(s.direction, LEFT)
        self.assertTrue(s.first_swing)

    def test_a_second_lane_change_the_same_way_inside_the_tail_starts_afresh(self):
        s = LaneChangeSmoother()
        s.update(True, V, 0.0, 1.0 / V ** 2, direction=RIGHT)
        s.update(True, V, 0.0, 0.0, direction=RIGHT)              # first swing over
        for _ in range(20):
            s.update(False, V, 0.0, 0.0)          # tail
        self.assertAlmostEqual(s.update(True, V, 0.0, 0.01, direction=RIGHT), STEP)
        self.assertTrue(s.first_swing)

    def test_a_frame_without_direction_inside_a_lane_change_keeps_the_known_one(self):
        s = LaneChangeSmoother()
        s.update(True, V, 0.0, 0.0, direction=LEFT)
        self.assertAlmostEqual(s.update(True, V, 0.0, -0.01, direction=NONE), -STEP)
        self.assertEqual(s.direction, LEFT)
        self.assertAlmostEqual(s.update(True, V, 0.0, -0.01, direction=LEFT), -STEP)   # not a restart
        self.assertTrue(s.first_swing)

    def test_below_the_minimum_speed_nothing_changes(self):
        s = LaneChangeSmoother()
        self.assertEqual(s.update(True, rlc.LC_MIN_SPEED - 0.1, 0.0, 0.01, direction=RIGHT), 0.01)
        self.assertFalse(s.active)
        self.assertFalse(s.first_swing)
        self.assertEqual(s.direction, RIGHT)      # the lane change is remembered while it lasts

    def test_crossing_below_threshold_clears_smoothing_during_change_and_tail(self):
        below = math.nextafter(rlc.LC_MIN_SPEED, -math.inf)
        for in_lane_change in (True, False):
            with self.subTest(in_lane_change=in_lane_change):
                s = LaneChangeSmoother()
                prev = s.update(True, V, 0.0, 0.01, direction=RIGHT)
                if not in_lane_change:
                    prev = s.update(False, V, prev, 0.01)
                self.assertTrue(s.active)
                self.assertEqual(s.update(in_lane_change, below, prev, -0.01, direction=RIGHT), -0.01)
                self.assertFalse(s.active)
                self.assertFalse(s.first_swing)
                self.assertEqual(s.direction, RIGHT if in_lane_change else NONE)
                self.assertEqual(s.update(False, V, -0.01, 0.02), 0.02)

    def test_back_above_the_threshold_inside_the_same_lane_change_uses_the_fast_limit(self):
        """Review finding: a dip under 9 m/s mid lane change must not re-arm the gentle limit (it would hold the
        counter-steer). Coming back at exactly the threshold continues the lane change with the fast limit both ways."""
        s = LaneChangeSmoother()
        prev = s.update(True, V, 0.0, 0.01, direction=LEFT)
        prev = s.update(True, math.nextafter(rlc.LC_MIN_SPEED, -math.inf), prev, 0.01, direction=LEFT)
        fast = rlc.LC_MAX_LAT_JERK_BACK / rlc.LC_MIN_SPEED ** 2 * DT
        for target in (-0.01, 0.03):
            self.assertAlmostEqual(s.update(True, rlc.LC_MIN_SPEED, prev, target, direction=LEFT),
                                   prev + math.copysign(fast, target))
        self.assertTrue(s.active)
        self.assertFalse(s.first_swing)

    def test_speed_dip_during_the_counter_steer_release(self):
        """The reviewer's case: a 4 s right lane change at 9.2 m/s with a 30 ms dip to 8.95 m/s at 3.5 s. The command
        must not lag the model after the dip, and must not add sideways speed toward the old lane."""
        v_lc = 9.2
        req, n = model_lane_change(RIGHT, v=v_lc)
        s = LaneChangeSmoother()
        prev, acc, model = 0.0, [], []
        for k, r in enumerate(req):
            v = 8.95 if 350 <= k < 353 else v_lc
            in_lc = k < n
            new = s.update(in_lc, v, prev, r, direction=RIGHT if in_lc else NONE)
            prev = clip(prev, new, v)
            acc.append(prev * v_lc ** 2)
            model.append(r * v_lc ** 2)
        lag = max(abs(acc[k] - model[k]) for k in range(353, len(req)))
        dv_after = sum(acc[k] - model[k] for k in range(353, len(req))) * DT
        self.assertLess(lag, 0.05)
        self.assertLess(abs(dv_after), 0.01)

    def test_a_lane_change_started_under_the_threshold_gets_no_first_swing_later(self):
        """Lane changes start from 20 mph (8.94 m/s): one that starts under 9 m/s and speeds up past it is mid-way,
        so it continues with the fast limit, never the gentle one from a wrong starting point."""
        s = LaneChangeSmoother()
        below = rlc.LC_MIN_SPEED - 0.06
        s.update(True, below, 0.0, 0.005, direction=RIGHT)
        s.update(True, below, 0.0, 0.0, direction=RIGHT)
        out = s.update(True, rlc.LC_MIN_SPEED, 0.0, 0.01, direction=RIGHT)
        self.assertAlmostEqual(out, rlc.LC_MAX_LAT_JERK_BACK / rlc.LC_MIN_SPEED ** 2 * DT)
        self.assertFalse(s.first_swing)

    def test_lateral_off_for_a_moment_inside_a_lane_change_does_not_re_arm(self):
        s = LaneChangeSmoother()
        s.update(True, V, 0.0, 0.0, direction=RIGHT)
        self.assertTrue(s.first_swing)
        s.pause(True, RIGHT)                      # controlsd: lateral control off for a tick
        self.assertAlmostEqual(s.update(True, V, 0.0, 0.01, direction=RIGHT), STEP_FAST)
        self.assertFalse(s.first_swing)
        s.pause(False)                            # lateral off and the lane change over: a later one starts afresh
        self.assertEqual(s.direction, NONE)
        self.assertAlmostEqual(s.update(True, V, 0.0, 0.01, direction=RIGHT), STEP)
        self.assertTrue(s.first_swing)

    def test_finishing_ends_the_first_swing(self):
        """Backstop for a curve building toward the side during the lane change, where the request never comes back
        by half: once the model reports laneChangeFinishing, the gentle limit is over."""
        s = LaneChangeSmoother()
        prev = 0.0
        for k in range(300):                      # a right curve building to 2 m/s^2 plus the lane change's swing
            req = (2.0 * k / 300 + 0.6) / V ** 2
            prev = s.update(True, V, prev, req, direction=RIGHT)
        self.assertTrue(s.first_swing)            # the swing never came back by half
        s.update(True, V, prev, prev, direction=RIGHT, finishing=True)
        self.assertFalse(s.first_swing)
        self.assertAlmostEqual(s.update(True, V, 0.0, 0.01, direction=RIGHT), STEP_FAST)

    def test_noisy_requests_neither_hold_the_counter_steer_nor_bias_much(self):
        import random
        rng = random.Random(7)
        req, n = model_lane_change(RIGHT)
        noisy = []
        hold = 0.0
        for k, r in enumerate(req):               # the model updates at 20 Hz: noise held for 5 ticks
            if k % 5 == 0:
                hold = rng.gauss(0.0, 0.1) / V ** 2
            noisy.append(r + hold)
        acc = [o * V ** 2 for o in drive(LaneChangeSmoother(), noisy, RIGHT, in_lc_ticks=n)]
        model = [r * V ** 2 for r in noisy]
        after = range(int(2.6 / DT), len(req))
        dv_after = sum(acc[k] - model[k] for k in after) * DT
        self.assertLess(abs(dv_after), 0.05)
        bias = sum(acc[k] - model[k] for k in after) / len(after)
        self.assertLess(abs(bias), 0.02)

    def test_reset_ends_the_tail_and_forgets_the_lane_change(self):
        s = LaneChangeSmoother()
        s.update(True, V, 0.0, 0.0, direction=RIGHT)
        s.reset()
        self.assertEqual(s.direction, NONE)
        self.assertFalse(s.first_swing)
        self.assertEqual(s.update(False, V, 0.0, 0.01), 0.01)

    def test_the_fast_limit_can_never_be_slower_than_the_gentle_one(self):
        for gentle, fast in ((0.75, 0.5), (0.0, 2.5), (-1.0, 2.5)):
            with self.assertRaises(ValueError):
                LaneChangeSmoother(max_lat_jerk=gentle, max_lat_jerk_back=fast)
        LaneChangeSmoother(max_lat_jerk=0.75, max_lat_jerk_back=0.75)   # symmetric is allowed (first version)

    def test_symmetric_setting_is_the_first_version(self):
        """0.75 both ways must behave exactly like a05d929 (only the rate, symmetric), whatever the side."""
        req, n = model_lane_change(RIGHT)
        for side in (RIGHT, LEFT, NONE):
            out = drive(LaneChangeSmoother(max_lat_jerk_back=0.75), req, side, in_lc_ticks=n)
            prev, ref = 0.0, []
            tail = 0.0
            for k, r in enumerate(req):           # a05d929's update, inlined
                if k < n:
                    tail = rlc.LC_TAIL_S
                elif tail > 0.0:
                    tail = max(0.0, tail - DT)
                else:
                    prev = clip(prev, r); ref.append(prev); continue
                st = 0.75 / V ** 2 * DT
                prev = clip(prev, min(max(r, prev - st), prev + st)); ref.append(prev)
            self.assertEqual(out, ref)

    def test_controlsd_applies_it_before_the_stock_limits_and_never_flags_saturation(self):
        src = (_HERE.parents[1] / "controlsd.py").read_text(encoding="utf-8")
        hook = src.index("self.lc_smoother.update(")
        clip_at = src.index("clip_curvature(CS.vEgo, self.desired_curvature, new_desired_curvature")
        self.assertLess(hook, clip_at)            # before clip_curvature: stock limits still apply after it
        self.assertIsNone(re.search(r"curvature_limited\s*=.*lc_smoother", src))

    def test_controlsd_passes_the_model_lane_change_side(self):
        src = (_HERE.parents[1] / "controlsd.py").read_text(encoding="utf-8")
        self.assertIn("lc_direction = model_v2.meta.laneChangeDirection", src)
        self.assertRegex(src, r"LC_RIGHT if lc_direction == LaneChangeDirection\.right else "
                              r"LC_LEFT if lc_direction == LaneChangeDirection\.left else LC_NONE")
        self.assertRegex(src, r"self\.lc_smoother\.update\([^)]*direction=lc_side, finishing=lc_finishing\)")
        self.assertIn("lc_finishing = model_v2.meta.laneChangeState == LaneChangeState.laneChangeFinishing", src)
        self.assertIn("self.lc_smoother.pause(in_lane_change, lc_side)", src)   # lateral off: pause, not reset
        self.assertNotIn("self.lc_smoother.reset()", src)

    def test_controlsd_side_mapping_runs_as_written(self):
        """Execute controlsd's own lc_side line with stand-in values: right -> +1, left -> -1, none -> 0.
        The real pycapnp enum comparison is checked by the next test where cereal is available."""
        src = (_HERE.parents[1] / "controlsd.py").read_text(encoding="utf-8")
        line = next(ln.strip() for ln in src.splitlines() if ln.strip().startswith("lc_side = "))
        enum = type("LaneChangeDirection", (), {"none": "none", "left": "left", "right": "right"})
        for lc_direction, want in (("right", RIGHT), ("left", LEFT), ("none", NONE)):
            env = {"LaneChangeDirection": enum, "lc_direction": lc_direction, "LC_RIGHT": RIGHT, "LC_LEFT": LEFT,
                   "LC_NONE": NONE}
            exec(line, env)  # noqa: S102 - a single assignment copied from controlsd.py
            self.assertEqual(env["lc_side"], want)

    def test_controlsd_side_mapping_with_real_cereal(self):
        try:
            from cereal import log
        except Exception as e:  # noqa: BLE001 - cereal is built only on the device and in CI
            self.skipTest(f"cereal not available here: {e}")
        src = (_HERE.parents[1] / "controlsd.py").read_text(encoding="utf-8")
        line = next(ln.strip() for ln in src.splitlines() if ln.strip().startswith("lc_side = "))
        for name, want in (("right", RIGHT), ("left", LEFT), ("none", NONE)):
            msg = log.ModelDataV2.new_message()
            msg.meta.laneChangeDirection = name
            env = {"LaneChangeDirection": log.LaneChangeDirection, "lc_direction": msg.meta.laneChangeDirection,
                   "LC_RIGHT": RIGHT, "LC_LEFT": LEFT, "LC_NONE": NONE}
            exec(line, env)  # noqa: S102
            self.assertEqual(env["lc_side"], want)

    def test_curvature_is_positive_to_the_right_in_this_tree(self):
        """LC_RIGHT = +1 rests on openpilot's sign: the angle controller steers to -desired_curvature, and the vehicle
        model's positive steering angle is a left turn. On 110 recorded lane changes (incidents-2026-11-30 replay) the
        logged side matched the way the model's request moved every time. If these lines change, recheck."""
        lat_angle = (_HERE.parent / "latcontrol_angle.py").read_text(encoding="utf-8")
        self.assertIn("VM.get_steer_from_curvature(-desired_curvature", lat_angle)
        lat_torque = (_HERE.parent / "latcontrol_torque.py").read_text(encoding="utf-8")
        self.assertIn("measured_curvature = -VM.calc_curvature(", lat_torque)   # comma four (openpilot 0.11) name; the three's was actual_curvature
        controlsd = (_HERE.parents[1] / "controlsd.py").read_text(encoding="utf-8")
        self.assertIn("self.curvature = -self.VM.calc_curvature(", controlsd)


class FourControlsdSelectionTests(unittest.TestCase):
    """comma four: run controlsd's own request-selection statements (lane-change side and phase, then the choice between
    lateral off, a lateral maneuver plan and the model) with stand-in messages."""

    def setUp(self):
        source = _HERE.parents[1] / "controlsd.py"
        fn = next(n for n in ast.walk(ast.parse(source.read_text(encoding="utf-8")))
                  if isinstance(n, ast.FunctionDef) and n.name == "state_control")
        first = next(i for i, n in enumerate(fn.body) if isinstance(n, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == "in_lane_change" for t in n.targets))
        last = next(i for i, n in enumerate(fn.body) if isinstance(n, ast.If)
                    and any(isinstance(x, ast.Attribute) and x.attr == "lc_smoother" for x in ast.walk(n)))
        self.assertLess(first, last)
        self.code = compile(ast.Module(body=fn.body[first:last + 1], type_ignores=[]), str(source), "exec")

        class Messages(dict):
            valid = {"lateralManeuverPlan": False}
        self.sm = Messages(lateralManeuverPlan=SimpleNamespace(desiredCurvature=-0.02))
        self.ctrl = SimpleNamespace(sm=self.sm, curvature=0.01, desired_curvature=0.0, lc_smoother=LaneChangeSmoother())
        self.model = SimpleNamespace(meta=SimpleNamespace(laneChangeState=1, laneChangeDirection="right"),
                                     action=SimpleNamespace(desiredCurvature=0.03))
        self.env = dict(self=self.ctrl, CC=SimpleNamespace(latActive=True), model_v2=self.model, CS=SimpleNamespace(vEgo=V),
                        LaneChangeState=SimpleNamespace(off=0, laneChangeStarting=1, laneChangeFinishing=2),
                        LaneChangeDirection=SimpleNamespace(none="none", left="left", right="right"),
                        LC_RIGHT=RIGHT, LC_LEFT=LEFT, LC_NONE=NONE)

    def request(self):
        exec(self.code, self.env)  # noqa: S102 - statements copied from controlsd.py
        return self.env["new_desired_curvature"]

    def test_model_request_first_swing_is_gentle_on_the_lane_change_side(self):
        self.assertAlmostEqual(self.request(), STEP)                 # right, toward the side: gentle
        self.ctrl.lc_smoother = LaneChangeSmoother()
        self.model.meta.laneChangeDirection = "left"
        self.model.action.desiredCurvature = -0.03
        self.assertAlmostEqual(self.request(), -STEP)                # left, toward the side: gentle

    def test_a_maneuver_plan_passes_through_and_pauses_without_re_arming(self):
        self.assertAlmostEqual(self.request(), STEP)
        self.sm.valid["lateralManeuverPlan"] = True
        self.assertEqual(self.request(), -0.02)                      # the maneuver plan, untouched
        self.assertFalse(self.ctrl.lc_smoother.active)
        self.assertFalse(self.ctrl.lc_smoother.first_swing)
        self.assertEqual(self.model.action.desiredCurvature, 0.03)
        self.sm.valid["lateralManeuverPlan"] = False                 # back to the model inside the same lane change
        self.assertAlmostEqual(self.request(), STEP_FAST)            # no new first swing: the faster limit

    def test_lateral_off_passes_the_current_curvature_and_pauses(self):
        self.assertAlmostEqual(self.request(), STEP)
        self.env["CC"].latActive = False
        self.assertEqual(self.request(), self.ctrl.curvature)
        self.assertFalse(self.ctrl.lc_smoother.active)
        self.assertEqual(self.ctrl.lc_smoother.direction, RIGHT)     # still inside the lane change, side kept
        self.env["CC"].latActive = True
        self.assertAlmostEqual(self.request(), STEP_FAST)            # coming back is not a new first swing

    def test_outside_a_lane_change_the_model_request_passes_unchanged(self):
        self.model.meta.laneChangeState = 0
        self.model.meta.laneChangeDirection = "none"
        self.assertEqual(self.request(), 0.03)


def _stock_clip_curvature():
    """The tree's own clip_curvature. Imported normally where the whole tree imports; otherwise its definition, its
    helper and the module's numeric limits are loaded from drive_helpers.py itself (the import chain needs packages a
    plain PC test environment may lack)."""
    try:
        from openpilot.selfdrive.controls.lib.drive_helpers import clip_curvature
        return clip_curvature
    except Exception:  # noqa: BLE001
        pass
    import numpy as np
    tree = ast.parse((_HERE.parent / "drive_helpers.py").read_text(encoding="utf-8"))
    keep = [n for n in tree.body
            if (isinstance(n, ast.Assign) and all(isinstance(t, ast.Name) for t in n.targets)
                and isinstance(n.value, (ast.Constant, ast.UnaryOp, ast.BinOp)))
            or (isinstance(n, ast.FunctionDef) and n.name in ("clamp", "clip_curvature"))]
    constants = (_HERE.parents[2].parent / "common" / "constants.py").read_text(encoding="utf-8")
    gravity = float(re.search(r"^ACCELERATION_DUE_TO_GRAVITY = ([0-9.]+)", constants, re.M).group(1))
    env = {"np": np, "DT_CTRL": rlc.DT_CTRL, "ACCELERATION_DUE_TO_GRAVITY": gravity}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "drive_helpers.py", "exec"), env)  # noqa: S102
    return env["clip_curvature"]


class FourControlsdRealCerealTests(unittest.TestCase):
    """comma four, where cereal and the tree import (WSL or the device): controlsd's own statements, from the lane-change
    side through stock clip_curvature, run cycle by cycle over whole lane changes with real modelV2 messages."""

    @classmethod
    def setUpClass(cls):
        try:
            from cereal import log
        except Exception as e:  # noqa: BLE001 - cereal imports only on the device, CI or a set-up PC
            raise unittest.SkipTest(f"cereal not importable here: {e}")
        cls.log, cls.clip_curvature = log, staticmethod(_stock_clip_curvature())
        source = _HERE.parents[1] / "controlsd.py"
        fn = next(n for n in ast.walk(ast.parse(source.read_text(encoding="utf-8")))
                  if isinstance(n, ast.FunctionDef) and n.name == "state_control")
        first = next(i for i, n in enumerate(fn.body) if isinstance(n, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == "in_lane_change" for t in n.targets))
        last = next(i for i, n in enumerate(fn.body) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
                    and getattr(n.value.func, "id", "") == "clip_curvature")
        cls.first_line = fn.body[first]
        cls.code = compile(ast.Module(body=fn.body[first:last + 1], type_ignores=[]), str(source), "exec")

    def env(self, ctrl, msg, v, lat_active):
        return dict(self=ctrl, CC=SimpleNamespace(latActive=lat_active), model_v2=msg.as_reader(), CS=SimpleNamespace(vEgo=v),
                    lp=SimpleNamespace(roll=0.0), LaneChangeState=self.log.LaneChangeState,
                    LaneChangeDirection=self.log.LaneChangeDirection, LC_RIGHT=RIGHT, LC_LEFT=LEFT, LC_NONE=NONE,
                    clip_curvature=self.clip_curvature)

    def lane_change(self, side, peak=1.1):
        """(state, side, request) per tick: a model-style lane change, two seconds starting, two finishing, then three
        seconds straight. side: 'right' or 'left'."""
        sign = RIGHT if side == "right" else LEFT
        requests, n = model_lane_change(sign, peak=peak)
        return [("laneChangeStarting" if k < n // 2 else "laneChangeFinishing" if k < n else "off",
                 side if k < n else "none", req) for k, req in enumerate(requests)], n

    def cycles(self, seq, v=V, lat=lambda k: True, maneuver=lambda k: None):
        class Messages(dict):
            valid = {"lateralManeuverPlan": False}
        sm = Messages(lateralManeuverPlan=SimpleNamespace(desiredCurvature=0.0))
        ctrl = SimpleNamespace(sm=sm, curvature=0.0, desired_curvature=0.0, lc_smoother=LaneChangeSmoother())
        out, first_swing = [], []
        for k, (state, side, req) in enumerate(seq):
            msg = self.log.ModelDataV2.new_message()
            msg.meta.laneChangeState = state
            msg.meta.laneChangeDirection = side
            msg.action.desiredCurvature = req
            plan = maneuver(k)
            sm.valid["lateralManeuverPlan"] = plan is not None
            sm["lateralManeuverPlan"].desiredCurvature = plan or 0.0
            exec(self.code, self.env(ctrl, msg, v, lat(k)))  # noqa: S102 - statements copied from controlsd.py
            out.append(ctrl.desired_curvature)
            first_swing.append(ctrl.lc_smoother.first_swing)
        return out, first_swing

    def test_in_lane_change_only_for_starting_and_finishing(self):
        code = compile(ast.Module(body=[self.first_line], type_ignores=[]), "controlsd", "exec")
        for state in ("off", "preLaneChange", "laneChangeStarting", "laneChangeFinishing"):
            msg = self.log.ModelDataV2.new_message()
            msg.meta.laneChangeState = state
            env = {"model_v2": msg.as_reader(), "LaneChangeState": self.log.LaneChangeState}
            exec(code, env)  # noqa: S102
            self.assertEqual(env["in_lane_change"], state in ("laneChangeStarting", "laneChangeFinishing"), state)

    def test_whole_lane_changes_both_sides_through_stock_clip(self):
        for side, sign in (("right", RIGHT), ("left", LEFT)):
            seq, n = self.lane_change(side)
            out, first_swing = self.cycles(seq)
            jerks = [jerk(b, a) for a, b in zip([0.0] + out[:-1], out)]
            gentle = [k for k in range(n) if first_swing[k]]
            self.assertGreater(len(gentle), 50, side)                              # the first swing ran
            self.assertLessEqual(max(j * sign for j in jerks[:gentle[-1] + 1]), 0.75 + 1e-6, side)
            self.assertLessEqual(max(abs(j) for j in jerks), 2.5 + 1e-6, side)     # never more than the faster limit
            self.assertGreater(max(abs(j) for j in jerks[gentle[-1] + 1:]), 0.75 + 1e-6, side)  # steer back is faster
            self.assertAlmostEqual(out[-1], 0.0, places=9, msg=side)                # back to the straight request

    def test_lateral_dropout_mid_lane_change_does_not_re_arm(self):
        seq, n = self.lane_change("right")
        out, first_swing = self.cycles(seq, lat=lambda k: not (50 <= k < 70))
        self.assertTrue(first_swing[49])
        self.assertFalse(any(first_swing[50:n]))                                   # never gentle again in this one
        jerks = [jerk(b, a) for a, b in zip(out[69:139], out[70:140])]
        self.assertLessEqual(max(abs(j) for j in jerks), 2.5 + 1e-6)
        self.assertGreater(max(jerks), 0.75 + 1e-6)                                # catching up at the faster limit

    def test_a_maneuver_plan_is_followed_through_stock_clip_only(self):
        seq, n = self.lane_change("right")
        target = 0.5 / V ** 2
        out, first_swing = self.cycles(seq, maneuver=lambda k: target)
        stock, prev = [], 0.0
        for _ in seq:
            prev, _limited = self.clip_curvature(V, prev, target, 0.0)
            stock.append(prev)
        self.assertEqual(out, stock)
        self.assertFalse(any(first_swing))


if __name__ == "__main__":
    unittest.main()
