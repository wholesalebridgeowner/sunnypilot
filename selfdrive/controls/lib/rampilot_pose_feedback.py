"""RamPilot: the Ram 1500's steering reads the truck's quick turning from the comma's motion sensor, not the wheel sensor.

Why. Mark felt no oscillation on the Dec 7 evening drive, and the ping-pong began with the winter tires (12/15). A model
of the truck's steering fitted to each period (highway, 62-86 mph) shows what changed:
  - the truck turns 1.46 m/s^2 per full torque on Dec 7, 1.73 on 12/16-12/17 and 1.86 on 12/18: 18-27 % harder;
  - the wheel sensor shows more play (+-0.06 m/s^2 on Dec 7, +-0.10 after): it reports the truck's turning later.
The controller's strength is fixed, so each correction lands harder, and the steering learns of it late: it overshoots
and corrects back, every 1.4-4 s. On the same roads the simulated quick back-and-forth is 3.81 with the Dec 7 steering on
the new truck against 2.90 on the Dec 7 truck; 48cb508 (soft push-back) brings it to 3.27.

What it does, from BLEND_V[1] (about 45 mph) on, stock below BLEND_V[0] (about 40 mph), in a straight line between:
  - the push back (proportional and integral) is PUSH_SHARE (0.78 = 1.46 / 1.86) of what it was, at every speed, so the
    stronger truck gets the correction it got on Dec 7. Feed-forward, friction, bend extra and limits are unchanged.
  - up to FADE_V (about 75 mph, gone by 80) the controller also measures the truck's turn as the motion sensor's
    (livePose) yaw rate / speed for everything quicker than SLOW_TAU (3 s), and the wheel reading for everything slower.
    Steady bends, banking and the angle offset are set by the wheel reading exactly as before; only the quick part comes
    from the motion sensor, which has no play. Above 75 mph the replays showed no gain from it, only more fast jiggle
    and side pushes, while the softer push alone was the best of everything tried there.
  - during a lane change, and whenever livePose is late (older than STALE_S by the messages' own monotonic times) or
    says its inputs, sensors, vision or yaw are not good, or the camera is not calibrated, both parts go back to
    48cb508: the motion sensor's part at once, the push back over LC_TAU (0.5 s, no step); below OFF_BELOW they are 0,
    which is 48cb508 to the last bit. They come back the same way after.
  - the two readings may differ by at most MAX_SHIFT (0.5 m/s^2); on the recorded drives they differ by more 0.02-0.11 %
    of the time.
The logged actualLateralAccel stays the wheel reading, so the hand-off (rampilot_handoff.py) and the drive reviewer see
what they saw before. Off with the neural-network lateral control, and for every other car. Driver override,
disengagement, the controller's output limit, torque, rate and Panda limits are unchanged.

Evidence (closed loop on the truck model, livePose timing; private reports ram-advisor-private/rampilot/
drive-2026-12-17-manual/GAP-TO-DEC7-2026-12-19.md and V2-2026-12-19.md). The simulation reproduces Dec 7 (quick
back-and-forth 2.66 against 2.64 recorded). Quick 1.4-4 s / faster than 1.4 s / side pushes of 0.3 m/s^2 or more a minute:
  - 45-62 mph: 48cb508 3.92 / 1.49 / 11.1 -> 2.60 / 1.52 / 7.1;
  - 62-75 mph: 48cb508 4.39 / 2.17 / 9.6  -> 3.29 / 2.32 / 6.4 (the fast jiggle is the cost);
  - 75-86 mph: 48cb508 2.65 / 3.41 / 8.6  -> 2.50 / 3.42 / 7.8 (4fd26a0, motion sensor at every speed: 2.66 / 3.83 / 11.6);
  - 16 highway lane changes: jerk 1.63-1.74 (48cb508) -> 1.58-1.66; push in and back unchanged.
Replays measure the model of the truck; the road decides.
"""
import math

from openpilot.selfdrive.controls.lib.rampilot_bend_strength import applies  # noqa: F401  (same car and controller)

DT = 0.01                # s, controlsd's cycle
BLEND_V = (18.0, 20.0)   # m/s, about 40 and 45 mph (same as the soft push-back): both parts on from here
FADE_V = (33.5, 36.0)    # m/s, about 75 and 80 mph: the motion-sensor part fades out here (the softer push stays)
MOTION_MAX = 1.0         # largest share of the quick part taken from the motion sensor
SLOW_TAU = 3.0           # s: the wheel reading sets everything slower than this
LC_TAU = 0.5             # s: hand over to the wheel reading (lane change, bad sensor, speed), and back after it
PUSH_SHARE = 0.78        # share of the stock push back (proportional and integral) from about 45 mph, pose good
MAX_SHIFT = 0.5          # m/s^2: the most the reading used may differ from the wheel reading
STALE_S = 0.2            # s: livePose older than this is not used (it comes 20 times a second)
OFF_BELOW = 1e-3         # weight under this, heading to 0, is 0: exactly 48cb508


def _ramp(v: float, lo: float, hi: float) -> float:
  return min(max((v - lo) / (hi - lo), 0.0), 1.0)


def speed_shares(v_ego: float) -> tuple[float, float]:
  """(softer push, motion sensor) this speed gets: both 0 below BLEND_V and 1 above it; the motion sensor's goes
  back to 0 past FADE_V."""
  try:
    v = float(v_ego)
  except (TypeError, ValueError):
    return 0.0, 0.0
  if not math.isfinite(v):
    return 0.0, 0.0
  on = _ramp(v, *BLEND_V)
  return on, on * (1.0 - _ramp(v, *FADE_V)) * MOTION_MAX


def age_s(now_ns: int, pose_ns: int) -> float:
  """Seconds since livePose was sent, from the messages' own monotonic times; inf before the first one."""
  try:
    now, then = int(now_ns), int(pose_ns)
  except (TypeError, ValueError):
    return math.inf
  if now <= 0 or then <= 0:
    return math.inf
  return max(now - then, 0) * 1e-9


def pose_usable(fresh_s: float, checks_ok: bool, inputs_ok: bool, sensors_ok: bool, posenet_ok: bool, yaw_valid: bool,
                calibrated: bool) -> bool:
  """livePose can be trusted for the truck's turning."""
  return bool(math.isfinite(fresh_s) and fresh_s <= STALE_S and checks_ok and inputs_ok and sensors_ok and posenet_ok
              and yaw_valid and calibrated)


class PoseFeedback:
  def __init__(self):
    self.weight = 0.0   # motion sensor's part of the quick turn: 0 = the wheel reading, as 48cb508
    self.soft = 0.0     # softer push back: 0 = stock push back, as 48cb508; 1 = PUSH_SHARE
    self.bias = None    # wheel minus motion sensor, curvature, averaged over SLOW_TAU
    self.shift = 0.0    # last change made to the measured turn, m/s^2 (for logs and tests)
    self.share = 1.0    # push back (proportional and integral) to use, share of stock

  def reset(self):
    self.weight = 0.0
    self.soft = 0.0
    self.bias = None
    self.shift = 0.0
    self.share = 1.0

  @staticmethod
  def _walk(w: float, target: float) -> float:
    w += DT / (LC_TAU + DT) * (target - w)
    return 0.0 if target == 0.0 and w < OFF_BELOW else w

  def update(self, active: bool, v_ego: float, wheel_curvature: float, yaw_rate: float, pose_ok: bool,
             lane_change: bool) -> float:
    """Change to add to the wheel reading's curvature (1/m) for the controller's measurement; 0 = stock.
    Also sets self.share, the push back to use."""
    try:
      v, wheel, yaw = float(v_ego), float(wheel_curvature), float(yaw_rate)
    except (TypeError, ValueError):
      self.reset()
      return 0.0
    if not active or not (math.isfinite(v) and math.isfinite(wheel)) or v < 1.0:
      self.reset()
      return 0.0
    good = bool(pose_ok) and math.isfinite(yaw)
    soft_target, motion_target = speed_shares(v) if good and not lane_change else (0.0, 0.0)
    self.soft = self._walk(self.soft, soft_target)
    self.weight = self._walk(self.weight, motion_target)
    self.share = 1.0 - self.soft * (1.0 - PUSH_SHARE)

    if not good:
      self.bias = None    # a bad or late motion sensor: the wheel reading at once; the push back follows over LC_TAU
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
