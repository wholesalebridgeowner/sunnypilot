"""RamPilot: at 45-62 mph the Ram 1500's steering reads part of the truck's quick turning from the comma's motion sensor.

Why. Mark felt no oscillation on the Dec 7 evening drive, and the ping-pong began with the winter tires (12/15). A model
of the truck's steering fitted to each period (highway, 62-86 mph) shows what changed:
  - the truck turns 1.46 m/s^2 per full torque on Dec 7, 1.73 on 12/16-12/17 and 1.86 on 12/18: 18-27 % harder;
  - the wheel sensor shows more play (+-0.06 m/s^2 on Dec 7, +-0.10 after): it reports the truck's turning later.
The controller's strength is fixed, so each correction lands harder, and the steering learns of it late: it overshoots
and corrects back, every 1.4-4 s. On the same roads the simulated quick back-and-forth is 3.81 with the Dec 7 steering on
the new truck against 2.90 on the Dec 7 truck; 48cb508 (soft push-back) brings it to 3.27.

What it does, from BLEND_V[1] (about 45 mph) to FADE_V[0] (about 62 mph); 48cb508's settings below BLEND_V[0] (about
40 mph) and from FADE_V[1] (about 66 mph), in a straight line between. Every hand-over is a walk, not a switch, and the
integral carries on from its value, so the first moments after one are not 48cb508's to the bit:
  - the controller measures MOTION_MAX (0.6) of the truck's quick turn (quicker than SLOW_TAU, 3 s) from the motion
    sensor (livePose yaw rate / speed), the rest from the wheel reading. Steady bends, banking and the angle offset are
    set by the wheel reading exactly as before; only part of the quick turn comes from the sensor, which has no play.
    The push back, feed-forward, friction, bend extra and limits are 48cb508's.
  - why only there: the first drive on 4fd26a0 (all of the quick turn from the sensor, push back 0.78 at every speed)
    brought the 45-62 mph back-and-forth down to Dec 7's level, gained nothing at 62-70 and made 75-86 worse; in the
    replays the softer push raised the slow 7-20 s wander and let the truck run closer to a line below 62 mph, and all of
    the quick turn from the sensor raised the faster-than-1.4 s jiggle more than 10 % in most windows (0.6: a few).
  - during a lane change the sensor's part walks out at 1/LC_TAU per second (0.3 s from 0.6) and back after; whenever
    livePose is late (older than STALE_S against controlsd's other inputs, against this device's own monotonic clock,
    which locationd stamps it with, or since it last arrived), stamped more than AHEAD_S (20 ms) ahead of either (up to
    20 ms ahead counts as fresh), says its inputs, sensors, vision or yaw are not good, or the camera is not calibrated,
    it drops out at once (the wheel reading only) and walks back in at the same rate when good again. A replay on
    another clock is not used unless that clock happens to sit within STALE_S behind or AHEAD_S ahead of the stamps. Changes in speed walk the same
    straight line, never faster than LC_TAU end to end. The integral carries on from its value, as it does through
    every other change.
  - the two readings may differ by at most MAX_SHIFT (0.5 m/s^2); on the recorded drives they differ by more 0.02-0.11 %
    of the time.
The logged actualLateralAccel stays the wheel reading, so the hand-off (rampilot_handoff.py) and the drive reviewer see
what they saw before. Off with the neural-network lateral control, and for every other car. Driver override,
disengagement, the controller's output limit, torque, rate and Panda limits are unchanged.

Evidence (closed loop on the truck model, livePose timing; private reports ram-advisor-private/rampilot/
drive-2026-12-17-manual/GAP-TO-DEC7-2026-12-19.md and V2-2026-12-19.md). The simulation reproduces Dec 7 (quick
back-and-forth 2.66 against 2.64 recorded). Quick 1.4-4 s / faster than 1.4 s / side pushes of 0.3 m/s^2 or more a minute,
48cb508 -> this, 20 s windows scored from 10 s (replay scripts repo_pf15.py on this file, lcship3c.py):
  - 45-62 mph: 3.92 / 1.49 / 9.4 -> 3.10 / 1.51 / 4.9 (slow wander 3.52 -> 3.52). Closest approach to a line, window by
    window against 48cb508 on two fits of the truck: 4-5 of 34 windows closer by more than 3 cm (worst 9.9 cm), 7-8
    further by more than 3 cm; the six closest approaches overall 96-111 cm center to line against 97-112 (repo_pf19.py).
    A shorter SLOW_TAU, less sensor or a smoothed sensor did not remove those losses (repo_pf16.py, repo_pf18.py);
  - 62-75 and 75-86 mph: 48cb508 (4.39 / 2.17 / 7.8 -> 4.38 / 2.18 / 7.8 at 62-75 from the fade's tail);
  - highway lane changes (16 above 60 mph): push in 0.73-0.74 and back 0.41-0.44 as 48cb508, jerk 1.63-1.74 ->
    1.60-1.65.
Replays measure the model of the truck; the road decides.
"""
import math

from openpilot.selfdrive.controls.lib.rampilot_bend_strength import applies  # noqa: F401  (same car and controller)

DT = 0.01                # s, controlsd's cycle
BLEND_V = (18.0, 20.0)   # m/s, about 40 and 45 mph (same as the soft push-back): on from here
FADE_V = (27.7, 29.5)    # m/s, about 62 and 66 mph: the motion sensor's part fades out here; 48cb508 from 66 mph
MOTION_MAX = 0.6         # share of the quick part taken from the motion sensor (the rest stays the wheel reading)
SLOW_TAU = 3.0           # s: the wheel reading sets everything slower than this
LC_TAU = 0.5             # s: hand over to the wheel reading (lane change, speed), and back after it, in a straight
                         #    line: 0.5 s end to end, never longer
MAX_SHIFT = 0.5          # m/s^2: the most the reading used may differ from the wheel reading
STALE_S = 0.2            # s: livePose older than this is not used (it comes 20 times a second)
AHEAD_S = 0.02           # s: livePose stamped further ahead of controlsd's newest input than this is not used


def _ramp(v: float, lo: float, hi: float) -> float:
  return min(max((v - lo) / (hi - lo), 0.0), 1.0)


def motion_share(v_ego: float) -> float:
  """Share of the quick turn this speed takes from the motion sensor: MOTION_MAX from BLEND_V to FADE_V, 0 outside,
  in a straight line between."""
  try:
    v = float(v_ego)
  except (TypeError, ValueError):
    return 0.0
  if not math.isfinite(v):
    return 0.0
  return _ramp(v, *BLEND_V) * (1.0 - _ramp(v, *FADE_V)) * MOTION_MAX


def age_s(now_ns: int, pose_ns: int) -> float:
  """Seconds from livePose's send time to controlsd's newest input (selfdriveState, carState), by the messages' own
  monotonic times; inf before the first one, and for a pose stamped more than AHEAD_S ahead of them."""
  try:
    now, then = int(now_ns), int(pose_ns)
  except (TypeError, ValueError):
    return math.inf
  if now <= 0 or then <= 0 or then - now > AHEAD_S * 1e9:
    return math.inf
  return max(now - then, 0) * 1e-9


def received_age_s(now_s: float, received_s: float) -> float:
  """Seconds since controlsd received livePose, both on controlsd's own monotonic clock (SubMaster's recv_time):
  catches a livePose that stopped arriving even when the other inputs stopped with it. inf before the first one,
  and for a receive time ahead of now."""
  try:
    now, then = float(now_s), float(received_s)
  except (TypeError, ValueError):
    return math.inf
  if not (math.isfinite(now) and math.isfinite(then)) or then <= 0.0 or then > now:
    return math.inf
  return now - then


def pose_usable(fresh_s: float, checks_ok: bool, inputs_ok: bool, sensors_ok: bool, posenet_ok: bool, yaw_valid: bool,
                calibrated: bool) -> bool:
  """livePose can be trusted for the truck's turning."""
  return bool(math.isfinite(fresh_s) and fresh_s <= STALE_S and checks_ok and inputs_ok and sensors_ok and posenet_ok
              and yaw_valid and calibrated)


class PoseFeedback:
  def __init__(self):
    self.weight = 0.0   # motion sensor's part of the quick turn: 0 = the wheel reading, as 48cb508
    self.bias = None    # wheel minus motion sensor, curvature, averaged over SLOW_TAU
    self.shift = 0.0    # last change made to the measured turn, m/s^2 (for logs and tests)

  def reset(self):
    self.weight = 0.0
    self.bias = None
    self.shift = 0.0

  @staticmethod
  def _walk(w: float, target: float) -> float:
    step = DT / LC_TAU    # a straight line: the whole way in LC_TAU, ends exactly on target
    return min(w + step, target) if target > w else max(w - step, target)

  def update(self, active: bool, v_ego: float, wheel_curvature: float, yaw_rate: float, pose_ok: bool,
             lane_change: bool) -> float:
    """Change to add to the wheel reading's curvature (1/m) for the controller's measurement; 0 = stock."""
    try:
      v, wheel, yaw = float(v_ego), float(wheel_curvature), float(yaw_rate)
    except (TypeError, ValueError):
      self.reset()
      return 0.0
    if not active or not (math.isfinite(v) and math.isfinite(wheel)) or v < 1.0:
      self.reset()
      return 0.0
    good = bool(pose_ok) and math.isfinite(yaw)
    self.weight = self._walk(self.weight, motion_share(v) if good and not lane_change else 0.0)

    if not good:
      self.bias = None    # a bad or late motion sensor: the wheel reading at once
      self.shift = 0.0
      return 0.0

    pose = yaw / v
    gap = wheel - pose
    if self.bias is None:
      self.bias = gap     # starts on the wheel reading exactly
    else:
      self.bias += DT / (SLOW_TAU + DT) * (gap - self.bias)

    limit = MAX_SHIFT / v ** 2
    diff = min(max(pose + self.bias - wheel, -limit), limit)
    change = self.weight * diff
    self.shift = change * v ** 2
    return change
