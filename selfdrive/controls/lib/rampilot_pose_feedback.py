"""RamPilot: up to 70 mph the Ram 1500's steering reads the truck's quick turning from the comma's motion sensor, with a
softer push back; from 70 to 78 mph both ease back to 48cb508, which they are from 78 mph on.

Why. Mark felt no oscillation on the Dec 7 evening drive, and the ping-pong began with the winter tires (12/15). A model
of the truck's steering fitted to each period (highway, 62-86 mph) shows what changed:
  - the truck turns 1.46 m/s^2 per full torque on Dec 7, 1.73 on 12/16-12/17 and 1.86 on 12/18: 18-27 % harder;
  - the wheel sensor shows more play (+-0.06 m/s^2 on Dec 7, +-0.10 after): it reports the truck's turning later.
The controller's strength is fixed, so each correction lands harder, and the steering learns of it late: it overshoots
and corrects back, every 1.4-4 s.

What it does, from BLEND_V[1] (about 45 mph) to FADE_V[0] (about 70 mph); 48cb508's settings below BLEND_V[0] (about
40 mph) and from FADE_V[1] (about 78 mph), in a straight line between. This is 4fd26a0 (on the truck from 12/19) up to
70 mph:
  - the controller measures the truck's quick turn (quicker than SLOW_TAU, 3 s) from the motion sensor (livePose yaw
    rate / speed) and everything slower from the wheel reading. Steady bends, banking and the angle offset are set by
    the wheel reading exactly as before; only the quick turn comes from the sensor, which has no play.
  - the push back (proportional and integral) is PUSH_SHARE (0.78 = 1.46 / 1.86) of 48cb508's, so the stronger truck
    gets the correction it got on Dec 7. Feed-forward, friction, bend extra and limits are 48cb508's.
  - the two move together: the push back is 1 - (1 - PUSH_SHARE) x the sensor's share at every moment, so the softer
    push never runs without the sensor (in the replays that alone let the truck wander and run closer to a line at
    highway speed), and every hand-over below moves both.
  - why it eases out above 70 mph: on the first drives on 4fd26a0 the 45-62 mph back-and-forth came down to Dec 7's level
    on matched road roughness, but above 75 mph the faster-than-1.4 s jiggle rose over 48cb508's. In the replays that
    jiggle comes with the sensor part (sensor alone 1.09-1.21 x 48cb508, push alone 0.98), and fading both between 70
    and 78 mph keeps 62-75 mph where 4fd26a0 has it while 75-86 mph is 48cb508.
  - during a lane change both walk to 48cb508 at 1/LC_TAU per second (0.5 s end to end) and back after; whenever
    livePose is late (older than STALE_S against controlsd's other inputs, against this device's own monotonic clock,
    which locationd stamps it with, or since it last arrived), stamped more than AHEAD_S (20 ms) ahead of either (up to
    20 ms ahead counts as fresh), says its inputs, sensors, vision or yaw are not good, or the camera is not calibrated,
    the sensor drops out at once (the wheel reading only), the push walks back to 48cb508's at the same rate, and both
    walk back in when it is good again. A replay on another clock is not used unless that clock happens to sit within
    STALE_S behind or AHEAD_S ahead of the stamps. Changes in speed walk the same straight line, never faster than LC_TAU
    end to end. The integral carries on from its value, as it does through every other change.
  - the two readings may differ by at most MAX_SHIFT (0.5 m/s^2); on the recorded drives they differ by more 0.02-0.11 %
    of the time.
The logged actualLateralAccel stays the wheel reading, so the hand-off (rampilot_handoff.py) and the drive reviewer see
what they saw before. Off with the neural-network lateral control, and for every other car. Driver override,
disengagement, the controller's output limit, torque, rate and Panda limits are unchanged.

Evidence (closed loop on the truck model, calibrated yaw at livePose timing; replay script repo_pf29.py in the private
tools folder ram-advisor-private/rampilot/drive-2026-12-17-manual/tools). Quick 1.4-4 s / slow wander / faster than
1.4 s as a ratio to 48cb508, windows with the faster jiggle up more than 10 %, two fits of the truck where they exist:
  - 45-62 mph (34 windows): as 4fd26a0, 0.62-0.64 / 1.01-1.06 / 0.98-1.01;
  - 62-75 mph (10 windows): 0.68-0.73 / 0.92-0.94 / 1.03, 1 window (4fd26a0: 0.67-0.72 / 0.77-0.84 / 1.05-1.06, 3-5);
  - 68-82 mph (37 windows): 0.90 / 0.94 / 1.01, none (4fd26a0: 0.78 / 0.80 / 1.09, 18);
  - 75-86 mph (19 windows): 0.99 / 0.97-0.98 / 1.00, none (4fd26a0: 0.98-0.99 / 0.75-0.82 / 1.14-1.15, 13).
Replays measure the model of the truck; the road decides.
"""
import math

from openpilot.selfdrive.controls.lib.rampilot_bend_strength import applies  # noqa: F401  (same car and controller)

DT = 0.01                # s, controlsd's cycle
BLEND_V = (18.0, 20.0)   # m/s, about 40 and 45 mph (same as the soft push-back): on from here
FADE_V = (31.3, 34.9)    # m/s, about 70 and 78 mph: the sensor part and the softer push fade out here; 48cb508 from 78
MOTION_MAX = 1.0         # share of the quick part taken from the motion sensor (the rest stays the wheel reading)
PUSH_SHARE = 0.78        # push back (proportional and integral) with the sensor fully in, share of 48cb508's
SLOW_TAU = 3.0           # s: the wheel reading sets everything slower than this
LC_TAU = 0.5             # s: hand over to the wheel reading (lane change, speed), and back after it, in a straight
                         #    line: 0.5 s end to end, never longer
MAX_SHIFT = 0.5          # m/s^2: the most the reading used may differ from the wheel reading
STALE_S = 0.2            # s: livePose older than this is not used (it comes 20 times a second)
AHEAD_S = 0.02           # s: livePose stamped further ahead of controlsd's newest input than this is not used


def _ramp(v: float, lo: float, hi: float) -> float:
  return min(max((v - lo) / (hi - lo), 0.0), 1.0)


def motion_share(v_ego: float) -> float:
  """Share of the quick turn this speed takes from the motion sensor: MOTION_MAX from BLEND_V to FADE_V, 0 below BLEND_V
  and above FADE_V, in a straight line between."""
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
    self.weight = 0.0   # motion sensor's part of the quick turn: 0 = the wheel reading and push back, as 48cb508
    self.bias = None    # wheel minus motion sensor, curvature, averaged over SLOW_TAU
    self.shift = 0.0    # last change made to the measured turn, m/s^2 (for logs and tests)

  @property
  def push_share(self) -> float:
    """Push back (proportional and integral) to use, share of 48cb508's: moves with the sensor's share, 1 = 48cb508."""
    part = self.weight / MOTION_MAX if MOTION_MAX > 0.0 else 0.0
    return 1.0 - min(max(part, 0.0), 1.0) * (1.0 - PUSH_SHARE)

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
