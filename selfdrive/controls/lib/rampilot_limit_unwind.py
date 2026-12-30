"""RamPilot: the Ram 1500's steering lets go in time when it is at, or running after, its own limit.

Why. The truck's steering torque may only move 6 units per 50 Hz message (0.86 of full torque per second), so going from
full right to full left takes about 2.3 s. On 12/26/2026, coming off a tight ramp at 47 mph, the controller asked for
full torque, then for full torque the other way, faster than that. The torque sent ran 1-2 s behind the request, every
correction arrived late, and the truck swung over the left line (about 44 cm) and then the right (about 31 cm). Capping
the request changes nothing: the torque sent already moves as fast as it may. It has to turn round earlier.

What it does, on the finished torque request (after rampilot_handoff.py), from BLEND_V[1] (about 45 mph) on, not at all
below BLEND_V[0] (about 40 mph), in a straight line between:
  1. Look ahead. The driving model's path says how much the bend changes over the next 0.6-1.5 s. The request is held to
     what can still be unwound to that at PACE. PACE is a little faster than the real limit, so this only acts when the
     path needs the torque to fall faster than the truck is able to. The controller's own push back is taken to fade over
     FADE_S, as the truck gets to the path.
  2. Turn round. When the torque sent is still climbing after a request (more than BEHIND short of it) that is falling
     faster than FALLING and will be down to the torque sent within REACH_S, it starts back down now instead of climbing
     on. A request that is falling but still far above, as when the driver lets go in a bend, is followed as before.
It can only make the request smaller, never larger, never past zero to the other side. The torque, step and Panda limits,
the "Turn Exceeds Steering Limit" warning, driver override and disengagement are unchanged. Off until the truck has steered
on its own for ALONE_S: with the driver's hand on the wheel, while the hand-off holds torque back, right after either, after
switching on and after a lane change the torque sent is behind for another reason and has to come up (12/16/2026, 81 mph,
hand off in a bend). Off with the neural-network lateral control, on bad or old data, and for every other car. It does not help where the bend simply
needs more than the steering has (12/27/2026, 62-67 mph): only a lower speed does.

Evidence (offline research, PR #65, not road-tested; rampilot/research/preview_20261220/claude_nextgen/rampfix_20261229):
this file in a closed loop that reproduces the 12/26 swing on its own (six fits, R2 0.94-0.99), in eleven versions of the
truck and the camera, against 2346cfd. Furthest from the lane's centre: median 131 -> 55 cm, worst 227 -> 71. Still swinging
7 s later: median 122 -> 8 cm, worst 313 -> 89. Full-effort reversals: up to 3 -> 0. A wrong path takes away part of the gain:
if it sees 70 % of the bend's change 57 / worst 98 cm, if it sees 130 % 92 / worst 114 cm. The cost: letting go early lets
the truck run wider out of a sudden bend exit, and where it would not have swung anyway (truck 20 % stronger) that is all
that is left, 26 -> 36 cm (100 with the path 130 %). On twelve recorded drives (259 min above 40 mph) it would have taken more
than 10 units off for at most 0.13 % of the time. Outside the 12/26 swing that is 72 moments; the truck would have gone 0.2 cm
farther out at the median and 13 cm at most in the next 2 s, over no lane line. The 12/18 event (34 mph) is below its speed range.
"""
import math

from openpilot.selfdrive.controls.lib.rampilot_bend_strength import applies  # noqa: F401  (same car and controller)

DT = 0.01                      # s, controlsd's cycle
BLEND_V = (18.0, 20.0)         # m/s, about 40 and 45 mph
STEP_RATE = 6 * 50 / 350       # full torque per s: STEER_DELTA 6 units per 50 Hz message, STEER_MAX 350
PACE = 1.1 * STEP_RATE         # full torque per s the look-ahead counts on
AHEAD = tuple((i, 10.0 * (i / 32) ** 2) for i in range(8, 13))   # points of the model's path: 0.6 to 1.4 s ahead
NOW_T = 0.5                    # s ahead the present request already aims
FADE_S = 0.6                   # s over which the push back is taken to fade
FALLING = 0.7                  # full torque per s
FALL_TAU = 0.05                # s, smoothing of the request for part 2
BEHIND = 0.06                  # of full torque (21 units)
REACH_S = 0.6                  # s
LET_GO = 0.02                  # of full torque (7 units, just over one message's step)
ALONE_S = 2.0                  # s, the hand-off's slowest return is 1.5 s
PATH_STALE_S = 0.15            # s, three missed model paths; the longest gap in 593,125 logged ones is 0.135 s
SENT_STALE_S = 0.05            # s, five missed messages of the torque sent


class LimitUnwind:
  def __init__(self):
    self.slow = None   # the controller's request, unlimited and smoothed, right positive, full torque = 1
    self.own_s = 0.0   # s the truck has steered on its own
    self.cut = 0.0     # taken off the request in the last cycle, full torque = 1 (for tests)

  def update(self, active: bool, v_ego: float, steer: float, sent: float, want: float, push: float, desired_curvature: float,
             path=()) -> float:
    """The torque to ask for. steer, sent: requested and last sent torque, left positive, full = 1. want: the controller's
    request before its limit, push: its proportional part (both right positive, full torque = 1). path: (s ahead,
    planned change of torque) pairs, right positive."""
    self.cut = 0.0
    if not (active and all(math.isfinite(x) for x in (v_ego, steer, sent, want, push, desired_curvature))):
      self.slow = None
      return steer
    before = want if self.slow is None else self.slow
    self.slow = before + DT / (FALL_TAU + DT) * (want - before)
    share = min(max((v_ego - BLEND_V[0]) / (BLEND_V[1] - BLEND_V[0]), 0.0), 1.0)
    if share == 0.0 or steer == 0.0:
      return steer
    side = -1.0 if steer > 0.0 else 1.0   # the side it steers to, right positive
    size = abs(steer)
    keep = size
    for ahead, change in path:
      if math.isfinite(change):
        later = side * (want + change - push * (1.0 - math.exp(-(ahead - NOW_T) / FADE_S)))
        keep = min(keep, max(later + PACE * (ahead - NOW_T), 0.0))
    held = -side * sent                   # torque sent toward the same side
    trend = side * (self.slow - before) / DT
    if held > 0.0 and keep - held > BEHIND and trend < -FALLING and side * self.slow + trend * REACH_S < held:
      keep = max(held - LET_GO, 0.0)
    if keep >= size:
      return steer
    self.cut = share * (size - keep)
    return math.copysign(size - self.cut, steer)

  def apply(self, active: bool, v_ego: float, steer: float, sent: float, lac_log, lat_accel_factor: float,
            desired_curvature: float, model, hand: bool) -> float:
    """update() from controlsd's messages. model: modelV2, or None when it or carOutput is late or bad. Without a whole path
    both parts are off: the request goes through as it is, and the rule starts afresh when the path is back. hand: the driver
    steers, or the hand-off still holds torque back for the driver."""
    self.own_s = self.own_s + DT if active and not hand else 0.0
    path = []
    if self.own_s > ALONE_S and math.isfinite(lat_accel_factor) and lat_accel_factor > 0.0:
      path = path_changes(model, v_ego, desired_curvature, lat_accel_factor)
    if not path:
      self.slow, self.cut = None, 0.0
      return steer
    want = (lac_log.p + lac_log.i + lac_log.d + lac_log.f) / lat_accel_factor
    return self.update(active, v_ego, steer, sent, want, lac_log.p / lat_accel_factor, desired_curvature, path)


def age_s(now_ns: int, log_mono_time: int) -> float:
  """s since a message was sent, by the clock messages are stamped with (time.monotonic(), ns); infinite if there was none."""
  return (now_ns - log_mono_time) * 1e-9 if log_mono_time > 0 else math.inf


def fresh(path_age: float, sent_age: float) -> bool:
  """path_age, sent_age: age_s() of the last modelV2 and the last carOutput. A message from the future is not fresh."""
  return 0.0 <= path_age <= PATH_STALE_S and 0.0 <= sent_age <= SENT_STALE_S


def path_changes(model, v_ego: float, desired_curvature: float, lat_accel_factor: float) -> list:
  """(s ahead, change of torque the model's path needs from the present request), right positive. Empty without a whole path:
  too short, or any rate or speed in it that is not finite, or a speed that is not forward."""
  if model is None:
    return []
  rates, speeds = model.orientationRate.z, model.velocity.x
  if len(rates) <= AHEAD[-1][0] or len(speeds) <= AHEAD[-1][0]:
    return []
  if not all(math.isfinite(rates[i]) and math.isfinite(speeds[i]) and speeds[i] > 0.0 for i, _ in AHEAD):
    return []
  return [(t, (rates[i] / max(speeds[i], 1.0) - desired_curvature) * v_ego ** 2 / lat_accel_factor) for i, t in AHEAD]
