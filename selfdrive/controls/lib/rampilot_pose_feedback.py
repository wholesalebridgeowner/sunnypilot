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
  - the two move together: the push back is 1 - (1 - PUSH_SHARE) x the sensor's share at every moment, and every
    hand-over below moves both. After any fault the sensor's share walks out within LC_TAU and stays out until livePose
    has been usable for REENTRY_S (1 s) without a break, so the softer push runs without the sensor's part for at most
    LC_TAU after a fault, also when livePose flickers between good and bad (in the replays the softer push alone let
    the truck wander and run closer to a line at highway speed). The 1 s is counted three ways and all must hold: 100
    controlsd cycles, 1 s between the first and the latest livePose since the fault by livePose's own send times, and
    at least REENTRY_SAMPLES (5) distinct livePose messages; a stamp missing or going backwards counts as a fault. On
    engaging it also waits REENTRY_S before walking in.
  - why it eases out above 70 mph: on the first drives on 4fd26a0 the 45-62 mph back-and-forth came down to Dec 7's level
    on matched road roughness, but above 75 mph the faster-than-1.4 s jiggle rose over 48cb508's. In the replays that
    jiggle comes with the sensor part (sensor alone 1.09-1.21 x 48cb508, push alone 0.98). Fading both between 70
    and 78 mph keeps 62-70 mph as 4fd26a0; at 75 mph 37.5 % of the sensor part is left, none from 78 mph. 70 and 78
    are a first choice from 10 replay windows at 62-75 mph, not a tuned optimum.
  - during a lane change both walk to 48cb508 at 1/LC_TAU per second (0.5 s end to end) and back after; whenever
    livePose is late (older than STALE_S against controlsd's other inputs, against this device's own monotonic clock,
    which locationd stamps it with, or since it last arrived), stamped more than AHEAD_S (20 ms) ahead of either (up to
    20 ms ahead counts as fresh), says its inputs, sensors, vision or yaw are not good, or the camera is not calibrated,
    from then until livePose has been usable for REENTRY_S without a break no new livePose is used: the sensor's last
    good part fades out over HELD_TAU (0.1 s; the Ram 1500's steering rate limit, 6 of 350 per 20 ms, takes about as
    long to pass on the same change in one step), so the request has no step and a stale part cannot work against the
    wheel reading for longer than that. The 0.1 s is counted in cycles and on controlsd's monotonic clock from the last
    cycle that used the sensor, whichever ends first, so a late or irregular loop ends it sooner, not later (a cycle
    0.1 s or more after that one has none of it); the walks in and out stay at most DT/LC_TAU per cycle, so a late
    cycle never steps the push or the share. The 0.1 s runs from the last cycle that used the sensor, not from
    livePose's own stamp: that cycle's sample can be up to STALE_S old, so a part is gone at most STALE_S + HELD_TAU
    (0.3 s) after the livePose it came from. The walk back to 48cb508's push is 50 cycles, about 0.5 s at the measured
    cadence, longer in wall time only if cycles come late; its share and the push walk back to 48cb508's over LC_TAU, and both walk back
    in from none after the wait. A replay on another clock is not used unless that clock happens to sit within
    STALE_S behind or AHEAD_S ahead of the stamps. Changes in speed walk the same straight line, never faster than LC_TAU
    end to end. The integral carries on from its value, as it does through every other change.
  - the two readings may differ by at most MAX_SHIFT (0.5 m/s^2); on the recorded drives they differ by more 0.02-0.11 %
    of the time.
The logged actualLateralAccel stays the wheel reading, so the hand-off (rampilot_handoff.py) and the drive reviewer see
what they saw before. Off with the neural-network lateral control, and for every other car. Driver override,
disengagement, the controller's output limit, torque, rate and Panda limits are unchanged.

Evidence (closed loop on the truck model, calibrated yaw at livePose timing; replay scripts repo_pf29.py and
repo_pf30.py (this file) in the private tools folder ram-advisor-private/rampilot/drive-2026-12-17-manual/tools). Quick
1.4-4 s / slow wander / faster than 1.4 s as a ratio to 48cb508; windows with the faster jiggle up more than 10 %;
windows whose closest approach to a line is more than 3 cm closer / further than 48cb508's, and the worst; two fits of
the truck where they exist:
  - 45-62 mph (34 windows): 0.62-0.64 / 0.99-1.05 / 0.98-1.01; 8-13; closer 6-7, further 10-13, worst 16.5-16.6 cm
    (4fd26a0: 0.62-0.64 / 1.01-1.06 / 0.98-1.01; 9-14; closer 7-8, worst 17.3-17.7 cm);
  - 62-75 mph (10 windows): 0.68-0.73 / 0.93-0.95 / 1.03-1.04; 1-2; closer 0-1, worst 2.3-3.4 cm (4fd26a0: 0.67-0.72 /
    0.77-0.84 / 1.05-1.06; 3-5; closer 0, worst 1.8-2.2 cm);
  - 68-82 mph (37 windows): 0.90 / 0.94 / 1.01; none; closer none, worst 2.8 cm (4fd26a0: 0.78 / 0.80 / 1.09; 18;
    closer 4, worst 7.2 cm);
  - 75-86 mph (19 windows): 0.99 / 0.97-0.99 / 1.00; none; closer none (4fd26a0: 0.98-0.99 / 0.75-0.82 / 1.14-1.15; 13;
    closer 1-2, worst 3.8-4.4 cm);
  - 16 highway lane changes with the lane-change limit (lcship4.py): push in 0.73-0.74, back 0.41-0.44, jerk 1.59-1.68
    (48cb508 1.63-1.74, 4fd26a0 1.66-1.67).
Faults (tests): livePose good and bad in patterns from 1/1 to 20/60 ticks, warm or cold: the wheel reading and
48cb508's push within LC_TAU and on every tick after; back in from none 1 s after the last fault, not sooner for a
backlog or repeated copies of one message. A sensor drop with a 0.2 m/s^2 part in use moves the torque request by
under 0.015 a tick over HELD_TAU, against 0.109 in one tick for the same jump in the wheel reading; a part at the cap
(0.5 m/s^2) against a wheel reading reversed to -0.2 m/s^2 gives way to the wheel reading's direction within 60 ms, and
with the driver's hands on the wheel the request follows the wheel reading's direction from HELD_TAU on. With cycles
coming late or irregularly (5 to 160 ms apart, 40,000 cycles with faults), no part is left 0.1 s after the last cycle
that used the sensor by controlsd's clock; a first fault cycle 160 ms late (Codex #93) has none; a clock going
backwards or missing is a fault; coming back, the share and the push move at most DT/LC_TAU a cycle however late the
cycles are. The replays pass no clock and run on cycles alone. Measured cadence above 45 mph (full-rate logs of four
drives, 104 min, 12/16-12/18): controlsd cycle gaps median 9.9 ms, 99.9th percentile 13.9-14.8 ms, longest 28 ms, none
over 50 ms; livePose age at controlsd median 25-26 ms, 99.9th percentile 53-55 ms, longest 63 ms; livePose gaps longest
115 ms; livePose flags bad on no cycle.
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
REENTRY_S = 1.0          # s: unbroken usable livePose before the sensor (and with it the softer push) walks back in
REENTRY_SAMPLES = 5      # distinct livePose messages within that, by their send times (it comes 20 times a second)
HELD_TAU = 0.1           # s: after a fault the sensor's last good part fades out over this (no new livePose is used)
_REENTRY_TICKS = int(round(REENTRY_S / DT))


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
    self.good_ticks = 0  # controlsd cycles of unbroken usable livePose
    self.held = 0.0     # the sensor's last good difference from the wheel reading, curvature: faded out after a fault
    self.fade_ticks = 0  # controlsd cycles since the sensor stopped being used
    self.used_s = None   # controlsd's clock at the last cycle that used the sensor, and at the latest cycle
    self.call_s = None
    self.first_ns = None  # livePose send times since the last fault: first, latest, and how many distinct
    self.last_ns = None
    self.samples = 0

  @property
  def push_share(self) -> float:
    """Push back (proportional and integral) to use, share of 48cb508's: moves with the sensor's share, 1 = 48cb508."""
    part = self.weight / MOTION_MAX if MOTION_MAX > 0.0 else 0.0
    return 1.0 - min(max(part, 0.0), 1.0) * (1.0 - PUSH_SHARE)

  def reset(self):
    self.weight = 0.0
    self.bias = None
    self.shift = 0.0
    self.good_ticks = 0
    self.held = 0.0
    self.fade_ticks = 0
    self.used_s = None
    self.call_s = None
    self.first_ns = None
    self.last_ns = None
    self.samples = 0

  @staticmethod
  def _walk(w: float, target: float) -> float:
    step = DT / LC_TAU    # a straight line: the whole way in LC_TAU, ends exactly on target
    return min(w + step, target) if target > w else max(w - step, target)

  def update(self, active: bool, v_ego: float, wheel_curvature: float, yaw_rate: float, pose_ok: bool,
             lane_change: bool, pose_ns: int | None = None, now_s: float | None = None) -> float:
    """Change to add to the wheel reading's curvature (1/m) for the controller's measurement; 0 = stock. pose_ns is
    livePose's logMonoTime; when given, coming back after a fault also needs REENTRY_S between the first and the latest
    livePose since it, and REENTRY_SAMPLES distinct ones, by their own send times. now_s is controlsd's monotonic clock;
    when given, the last good part is gone HELD_TAU after the last cycle that used the sensor by that clock too, also
    when cycles come late, and a clock that is not a finite number, goes backwards, or stops coming after it came
    counts as a fault. None from the start (replays, unit tests) runs on cycles alone."""
    try:
      v, wheel, yaw = float(v_ego), float(wheel_curvature), float(yaw_rate)
    except (TypeError, ValueError):
      self.reset()
      return 0.0
    if not active or not (math.isfinite(v) and math.isfinite(wheel)) or v < 1.0:
      self.reset()
      return 0.0
    good = bool(pose_ok) and math.isfinite(yaw)
    clock_ok = True
    now = math.nan
    if now_s is None and self.call_s is not None:
      now_s = math.nan                    # the clock stopped coming after it came: a fault, not cycles-only mode
    if now_s is not None:                 # controlsd's own clock: elapsed time, whatever the cycles do
      try:
        now = float(now_s)
      except (TypeError, ValueError):
        now = math.nan
      clock_ok = math.isfinite(now) and (self.call_s is None or now >= self.call_s)
      if math.isfinite(now):
        self.call_s = now
      good = good and clock_ok
    if good and pose_ns is not None:      # livePose's own send times: elapsed time and distinct messages since a fault
      try:
        ns = int(pose_ns)
      except (TypeError, ValueError):
        ns = -1
      if ns <= 0 or (self.last_ns is not None and ns < self.last_ns):
        good = False                      # no stamp, or one going backwards: a fault
      elif self.first_ns is None:
        self.first_ns, self.last_ns, self.samples = ns, ns, 1
      elif ns > self.last_ns:
        self.last_ns, self.samples = ns, self.samples + 1
    if not good:
      self.first_ns, self.last_ns, self.samples = None, None, 0
    self.good_ticks = min(self.good_ticks + 1, _REENTRY_TICKS) if good else 0
    waiting = self.good_ticks < _REENTRY_TICKS or (pose_ns is not None and (
      self.samples < REENTRY_SAMPLES or self.last_ns - self.first_ns < REENTRY_S * 1e9))   # since a fault or engaging
    self.weight = self._walk(self.weight, motion_share(v) if not waiting and not lane_change else 0.0)

    limit = MAX_SHIFT / v ** 2
    diff = 0.0
    if good:
      pose = yaw / v
      gap = wheel - pose
      if self.bias is None:
        self.bias = gap   # starts on the wheel reading exactly
      else:
        self.bias += DT / (SLOW_TAU + DT) * (gap - self.bias)
      diff = min(max(pose + self.bias - wheel, -limit), limit)
    else:
      self.bias = None    # a bad or late motion sensor: start again from the wheel reading when it is good

    if waiting:           # nothing new from the sensor: its last good part fades out over HELD_TAU
      self.fade_ticks += 1
      fade = max(1.0 - self.fade_ticks * DT / HELD_TAU, 0.0)            # by cycles
      if now_s is not None:                                              # and by elapsed time, whichever is less
        if clock_ok and self.used_s is not None:
          elapsed = now - self.used_s
          fade = 0.0 if elapsed >= HELD_TAU - 1e-9 else min(fade, 1.0 - elapsed / HELD_TAU)   # 1e-9: clock rounding
        else:
          fade = 0.0
      if fade == 0.0 or self.weight == 0.0:
        self.held = 0.0
      change = self.weight * min(max(self.held, -limit), limit) * fade
    else:
      self.fade_ticks = 0
      self.used_s = now if now_s is not None else None
      self.held = diff
      change = self.weight * diff
    self.shift = change * v ** 2
    return change
