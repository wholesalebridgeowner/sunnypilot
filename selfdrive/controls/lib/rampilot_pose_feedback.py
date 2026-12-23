"""RamPilot: the Ram 1500's steering reads the truck's quick turning from the comma's motion sensor, not the wheel sensor.

Why. Mark felt no oscillation on the Dec 7 evening drive, and the ping-pong began with the winter tires (12/15). A model
of the truck's steering fitted to each period (highway, 62-86 mph) shows what changed:
  - the truck turns 1.46 m/s^2 per full torque on Dec 7, 1.73 on 12/16-12/17 and 1.86 on 12/18: 18-27 % harder;
  - the wheel sensor shows more play (+-0.06 m/s^2 on Dec 7, +-0.10 after): it reports the truck's turning later.
The controller's strength is fixed, so each correction lands harder, and the steering learns of it late: it overshoots
and corrects back, every 1.4-4 s. On the same roads the simulated quick back-and-forth is 3.81 with the Dec 7 steering on
the new truck against 2.90 on the Dec 7 truck; 48cb508 (soft push-back) brings it to 3.27.

What it does, from BLEND_V[1] (about 45 mph) on, stock below BLEND_V[0] (about 40 mph), in a straight line between:
  - the controller measures the truck's turn as the motion sensor's (livePose) yaw rate / speed for everything quicker
    than SLOW_TAU (3 s), and the wheel reading for everything slower. Steady bends, banking and the angle offset are set
    by the wheel reading exactly as before; only the quick part comes from the motion sensor, which has no play.
  - the push back (proportional and integral) is PUSH_SHARE (0.78 = 1.46 / 1.86) of what it was, so the stronger truck
    gets the correction it got on Dec 7. Feed-forward, friction, bend extra and limits are unchanged.
  - during a lane change it hands back to the wheel reading over LC_TAU (0.5 s), and comes back the same way after: lane
    changes stay as 48cb508 (the motion sensor alone made them a little jerkier in the replays).
  - the motion sensor is used only while livePose is fresh (under STALE_S) and says its inputs, sensors, vision and yaw
    are good and the camera is calibrated; otherwise it drops to the wheel reading at once. The two readings may differ
    by at most MAX_SHIFT (0.5 m/s^2); on the recorded drives they differ by more 0.02-0.11 % of the time.
Highway fade (12/23 research candidate). From FADE_V[0] (about 70 mph) to FADE_V[1] (about 78 mph) the motion-sensor
part and the softer push back both ease out in a straight line, so from about 78 mph the controller reads the wheel only
with the stock push back share (the soft push-back's small-error scale in rampilot_soft_pushback.py is unchanged). Why:
a 1 Hz shake at about 80 mph (10 s bins of sent command 0.7-3 Hz RMS over 25 units) shows on 4 of 6 motion-sensor drives
(46b, 472, 473, 474; up to 42 units) and on 1 of 5 earlier full-log drives (45d, 28 units; Dec 7: none, max 21). In the
fitted 62-86 mph truck model over those 13 shake windows the fade lowers the shake 40-57 % and the truck's 0.7-2.45 Hz
motion 2-16 % in every window; on 69 ordinary 62-86 mph straights slow lane drift is unchanged (+1 %) and quick motion
+3 %. Fading the sensor alone (push share kept) lowered the shake more but added 17 % slow drift. Below 70 mph nothing
changes. Model results, not road results.
The logged actualLateralAccel stays the wheel reading, so the hand-off (rampilot_handoff.py) and the drive reviewer see
what they saw before. Off with the neural-network lateral control, and for every other car. Driver override,
disengagement, the controller's output limit, torque, rate and Panda limits are unchanged.

Evidence (closed loop on the truck model; private report ram-advisor-private/rampilot/drive-2026-12-17-manual/
GAP-TO-DEC7-2026-12-19.md). The simulation reproduces Dec 7 (quick back-and-forth 2.66 against 2.64 recorded).
  - highway, 12/18 roads, new truck: quick back-and-forth 3.27 (48cb508) -> 2.64 (Dec 7 truck: 2.58-2.90); lane range
    0.26 -> 0.24 m; bends held the same (0.98); motion sensor timing as livePose (20 Hz, 0.05 s behind the gyro);
  - 45-62 mph: 3.92 -> 2.59, side pushes of 0.3 m/s^2 or more 11.1 -> 7.2 a minute;
  - better than 48cb508 with the truck model stickier or looser by 40 %, 0.1 s slower, 20 % stronger or weaker, and the
    Dec 7 truck; the cost is a little more quick jiggle (faster than 1.4 s): 2.66 -> 2.97, under Dec 7's 3.54;
  - 16 highway lane changes: jerk 1.63-1.74 (48cb508) -> 1.66.
Replays measure the model of the truck; the road decides.
"""
import math

from openpilot.selfdrive.controls.lib.rampilot_bend_strength import applies  # noqa: F401  (same car and controller)

DT = 0.01                # s, controlsd's cycle
BLEND_V = (18.0, 20.0)   # m/s, about 40 and 45 mph (same as the soft push-back)
FADE_V = (31.3, 34.9)    # m/s, about 70 and 78 mph: the motion-sensor part and the softer push back ease out here
SLOW_TAU = 3.0           # s: the wheel reading sets everything slower than this
LC_TAU = 0.5             # s: hand over to the wheel reading for a lane change, and back after it
PUSH_SHARE = 0.78        # share of the stock push back (proportional and integral) from BLEND_V[1] on
MAX_SHIFT = 0.5          # m/s^2: the most the reading used may differ from the wheel reading
STALE_S = 0.2            # s: livePose older than this is not used (it comes 20 times a second)


def _speed_share(v_ego: float) -> float:
  return min(max((v_ego - BLEND_V[0]) / (BLEND_V[1] - BLEND_V[0]), 0.0), 1.0)


def _motion_share(v_ego: float) -> float:
  """How much of the RamPilot change applies at this speed: 0 below BLEND_V, 1 from BLEND_V[1] to FADE_V[0], 0 from
  FADE_V[1], in straight lines between."""
  fade = min(max((v_ego - FADE_V[0]) / (FADE_V[1] - FADE_V[0]), 0.0), 1.0)
  return _speed_share(v_ego) * (1.0 - fade)


def push_share(v_ego: float) -> float:
  """Share of the stock push back (proportional and integral) at this speed; 1 = stock."""
  try:
    v = float(v_ego)
  except (TypeError, ValueError):
    return 1.0
  if not math.isfinite(v):
    return 1.0
  return 1.0 - _motion_share(v) * (1.0 - PUSH_SHARE)


def pose_usable(fresh_s: float, checks_ok: bool, inputs_ok: bool, sensors_ok: bool, posenet_ok: bool, yaw_valid: bool,
                calibrated: bool) -> bool:
  """livePose can be trusted for the truck's turning."""
  return bool(math.isfinite(fresh_s) and fresh_s <= STALE_S and checks_ok and inputs_ok and sensors_ok and posenet_ok
              and yaw_valid and calibrated)


class PoseFeedback:
  def __init__(self):
    self.weight = 0.0   # 0 = wheel reading, 1 = motion sensor for the quick part
    self.bias = None    # wheel minus motion sensor, curvature, averaged over SLOW_TAU
    self.shift = 0.0    # last change made to the measured turn, m/s^2 (for logs and tests)

  def reset(self):
    self.weight = 0.0
    self.bias = None
    self.shift = 0.0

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
    if not pose_ok or not math.isfinite(yaw):
      self.weight = 0.0   # a bad or late motion sensor: the wheel reading at once
      self.bias = None
      self.shift = 0.0
      return 0.0

    pose = yaw / v
    gap = wheel - pose
    if self.bias is None:
      self.bias = gap     # starts on the wheel reading exactly
    else:
      self.bias += DT / (SLOW_TAU + DT) * (gap - self.bias)
    target = 0.0 if lane_change else _motion_share(v)
    self.weight += DT / (LC_TAU + DT) * (target - self.weight)

    limit = MAX_SHIFT / v ** 2
    diff = min(max(pose + self.bias - wheel, -limit), limit)
    change = self.weight * diff
    self.shift = change * v ** 2
    return change
