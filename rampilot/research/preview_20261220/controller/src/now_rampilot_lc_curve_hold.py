"""RamPilot: an automatic lane change waits while the truck is about to enter a curve toward the lane-change side.

Why (Ram 1500 drive logs, 100 highway lane changes at 69-85 mph, routes 3f6 to 433): lane changes that ended in a
curve bending the same way as the lane change carried the truck past the new lane's centre. 25 of them ended in such a
curve and 4 of those 25 put the truck's side over the far line (1.28, 1.07, 0.74 and 0.59 m past centre); of the other
75, 2 crossed, both on the 11/30 smoother that 8c0f838 replaced. Lane changes made while the truck was already in a
steady curve came out like straight-road ones; the trouble is the curve's entry arriving as the lane change ends.
When each lane change started, the model's own plan already showed that curve 3 to 8 s ahead (correlation 0.89 with
the curve the truck met, 93 lane changes with full logs).

Rule, only while a lane change waits to start (preLaneChange):
- curve_entry = the largest lateral acceleration the model plans toward the lane-change side LOOK_AHEAD seconds ahead,
  minus what the plan has toward that side now (counted as 0 when the truck turns the other way now);
- a wait begins when curve_entry is HOLD_ACCEL or more, at MIN_SPEED or faster with a usable plan;
- the wait ends only when curve_entry has stayed under RELEASE_ACCEL for RELEASE_TIME on usable plans at MIN_SPEED or
  faster (the truck is in the curve, or the curve has passed). A speed dip or an unusable plan never ends a wait: it
  keeps waiting and does not count toward the release;
- waiting adds up over the blinker's waiting phase; once it reaches MAX_HOLD, the automatic start is off for that
  blinker (the stock "Steer ... to Start Lane Change Once Safe" prompt stays up; a nudge starts it). So the truck never
  starts a lane change on its own later than MAX_HOLD + the auto-lane-change timer after the waiting began; 3 s is the
  longest automatic delay stock sunnypilot offers;
- a driver's nudge on the wheel starts the lane change at once, as before (desire_helper keeps that path);
- a lane change already under way is never touched; without a usable plan, below MIN_SPEED, or with no lane-change
  side, no wait begins (stock behaviour).
Timers count model frames (DT_MDL each), like the stock auto-lane-change timer; dropped frames stretch them.

Replay on the logged plans of 93 highway lane changes (14 were driver nudges, never held): 9 of the 79 automatic
starts would have begun a wait, including 433's (12/7, CGWM, 0.74 m past centre, side 0.08 m over the line). By the
plan at the start (an estimate), 7 of the 9 needed more than MAX_HOLD to reach the curve and would have become
nudge-only, 433's among them; 2 would have gone on their own after about 1 and 2.7 s (411's, 11/30, 85 mph, a curve
that tightened, is the 1 s one). Straight-road and steady-curve lane changes do not wait.

Sign: in these logs the model's yaw rate, openpilot's curvature and the controller's desired lateral acceleration
are positive to the RIGHT (a right blinker gave a positive first swing on the checked lane changes), so the planned
lateral acceleration is velocity.x * orientationRate.z and "toward a right lane change" is positive.
No cereal import: the caller passes the plan as three equal-length sequences (time, forward speed, yaw rate)."""
import math

HOLD_ACCEL = 0.3        # m/s^2: the road ahead turns this much harder toward the side than the truck does now
RELEASE_ACCEL = 0.2     # m/s^2
RELEASE_TIME = 0.5      # s under RELEASE_ACCEL before the wait ends
MAX_HOLD = 3.0          # s of waiting per blinker; then the automatic start is off for that blinker (nudge only)
LOOK_AHEAD = (3.0, 8.0) # s along the model's plan
NOW_MAX_T = 0.1         # s: the plan's first point must be "now"
MIN_SPEED = 25.0        # m/s (56 mph)
DT_MDL = 0.05           # model rate, 20 Hz
_EPS = 1e-9


def curve_entry(toward_right, plan):
  """Planned lateral acceleration toward the lane-change side within LOOK_AHEAD, at its largest, minus the part toward
  that side now. None if unusable. plan = (t, vx, yaw_rate); toward_right True (right), False (left), None (no side)."""
  if toward_right is None or plan is None:
    return None
  try:
    t, vx, yaw_rate = plan
    n = min(len(t), len(vx), len(yaw_rate))
  except (TypeError, ValueError):
    return None
  if n < 2:
    return None
  side = 1.0 if toward_right else -1.0
  t0 = float(t[0])
  now = side * float(vx[0]) * float(yaw_rate[0])
  if not (math.isfinite(t0) and math.isfinite(now)) or not 0.0 <= t0 <= NOW_MAX_T:
    return None
  ahead = None
  for k in range(n):
    tk = float(t[k])
    if not math.isfinite(tk):
      return None
    if LOOK_AHEAD[0] <= tk <= LOOK_AHEAD[1]:
      a = side * float(vx[k]) * float(yaw_rate[k])
      if not math.isfinite(a):
        return None
      ahead = a if ahead is None else max(ahead, a)
  if ahead is None:
    return None
  return ahead - max(now, 0.0)


class LaneChangeCurveHold:
  """One per DesireHelper. update() once per model frame while the lane change waits to start; reset() when it stops
  waiting (desire_helper does this whenever the state is not preLaneChange)."""
  def __init__(self):
    self.reset()

  def reset(self):
    self.held = False          # a wait is on
    self.nudge_only = False    # the wait reached MAX_HOLD: no automatic start for this blinker
    self.hold_time = 0.0       # waiting so far in this waiting phase (s)
    self.under_release = 0.0   # time curve_entry has stayed under RELEASE_ACCEL (s)
    self.entry = None          # last curve_entry (m/s^2); for tests and post-drive checks, not published

  def update(self, v_ego, toward_right, plan):
    """Returns True while the automatic start must not happen."""
    e = curve_entry(toward_right, plan) if v_ego >= MIN_SPEED else None
    self.entry = e
    if self.nudge_only:
      return True
    if not self.held:
      if e is not None and e >= HOLD_ACCEL:
        self.held = True
        self.under_release = 0.0
      else:
        return False
    else:
      if e is None or e >= RELEASE_ACCEL:
        self.under_release = 0.0       # speed dip, unusable plan, or the curve still ahead: keep waiting
      else:
        self.under_release += DT_MDL
        if self.under_release >= RELEASE_TIME - _EPS:
          self.held = False
          self.under_release = 0.0
          return False
    self.hold_time += DT_MDL
    if self.hold_time >= MAX_HOLD - _EPS:
      self.nudge_only = True
    return True
