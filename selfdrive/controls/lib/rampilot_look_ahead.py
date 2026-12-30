"""RamPilot: on straight road at 40 to 62 mph the Ram 1500 aims a little further along the camera's path, and pushes back
softer on small errors while it does. OFFLINE RESEARCH CANDIDATE, 12/30/2026, not road-tested.

Why. The driver reports weaving in the lane at 40-62 mph. On the recorded drives nearly all of that slow weave is the
steering: it delivers 67-78 % of a slow request, about a second late (88 % and 0.2 s on the 12/7 drive at 62+ mph). The
steering sticks: a truck model with stick was closer than a linear one on 112 of 121 unseen pieces. The present request
looks about 0.45 s ahead, so by the time the truck answers, the request is out of date. Stronger small corrections
reduce the weave but add quick motion and request jitter.

What it does.
  - The camera's path already says how much more or less turn it wants SOON s ahead than NOW_T s ahead. That difference,
    never more than CAP (0.05 m/s^2, about 2.5 % of full torque in feed-forward), is added to the requested curvature.
    Measured on 52 pieces of 12 drives, the path further ahead reacts more to sideways speed: it asks to stop the drift
    earlier.
  - While that is on, small errors get K0_STRAIGHT (50 %) of the stock push back instead of 80 % (rampilot_soft_pushback).
    The softer push alone makes the weave worse, so the two always come and go together (`straight`).
Only on straight road: full below STRAIGHT[0] of requested lateral acceleration, nothing from STRAIGHT[1], held off for
about BEND_TAU s after a bend. Speed: nothing below about 40 mph, all from 45 to 62, nothing from 65. Off, over RAMP_S,
with the driver's hands on the wheel, or when the camera path is old, missing or not usable: then the controller is
2346cfd to the last bit. In a lane change nothing is added from the first cycle until the lane-change step is done; its
rate limit covers the change. Off at once when steering is off, off with the neural-network lateral control, and
for every other car.

Evidence (closed-loop replay, this file's code, against 2346cfd; cap, times and push chosen on 4 drives, bend fade on
those drives' bends). Slow weave 0.06-0.24 Hz on 8 other drives, 22 pieces of 25 s: -33 %, better on 20; quick motion
-9 %, request jitter -1 %, largest swing -14 %; 10 bends there: slow -10 %, up to 7 cm further inside, 5 cm outside.
Pieces with faint lane lines, 44: -9 % by the lane reading, which is itself noisy there, -25 % by the truck's own turning.
-25 to -34 % on nine changed truck and camera models. LIMIT: it works only if the camera reacts further ahead as measured. With
under about a quarter of that reaction it makes the weave worse (+21 % with none). It was there on all 12 drives on
clear lines (at least 0.7 of the fit), but only about 0.3 of it could be measured on faint lines. The road decides.

The shifted request goes through clip_curvature like every other request; the torque, rate and Panda limits, driver
override, monitoring and disengagement are unchanged.
"""
import math

from openpilot.selfdrive.controls.lib.rampilot_bend_strength import applies  # noqa: F401  (same car and controller)

DT = 0.01                  # s, controlsd's cycle
NOW_T = 0.45               # s ahead the present request aims
SOON = 0.9                 # s ahead this one looks
CAP = 0.05                 # m/s^2, most the request is moved
STRAIGHT = (0.15, 0.35)    # m/s^2 of requested lateral acceleration: all -> nothing
BEND_TAU = 1.0             # s, how slowly the size of the request is forgotten after a bend
LOW_V = (18.0, 20.0)       # m/s, about 40 and 45 mph: nothing -> all
HIGH_V = (27.7, 29.0)      # m/s, about 62 and 65 mph: all -> nothing
RAMP_S = 0.5               # s to come in or go out
PATH_STALE_S = 0.15        # s, three missed camera paths
MIN_PATH_V = 5.0           # m/s, a path that goes slower than this is not usable
POINTS = 11                # points of the path used, 0 to 0.98 s
T_IDXS = tuple(10.0 * (i / 32) ** 2 for i in range(POINTS))


def path_fresh(now_ns: int, log_mono_time: int) -> bool:
  """Camera path no older than PATH_STALE_S by the clock messages are stamped with (time.monotonic(), ns)."""
  return log_mono_time > 0 and 0.0 <= (now_ns - log_mono_time) * 1e-9 <= PATH_STALE_S


def path_shift(yaw_rates, speeds) -> float | None:
  """How much more curvature (1/m) the path wants SOON s ahead than NOW_T s ahead; None when the path is unusable."""
  try:
    if len(yaw_rates) < POINTS or len(speeds) < POINTS:
      return None
    rates, v = [float(yaw_rates[i]) for i in range(POINTS)], [float(speeds[i]) for i in range(POINTS)]
  except (TypeError, ValueError):
    return None
  if not all(math.isfinite(r) and math.isfinite(s) and s >= MIN_PATH_V for r, s in zip(rates, v, strict=True)):
    return None
  k = [r / s for r, s in zip(rates, v, strict=True)]
  turn = [0.0]             # integral of the curvature over time
  for i in range(1, POINTS):
    turn.append(turn[-1] + (k[i] + k[i - 1]) / 2 * (T_IDXS[i] - T_IDXS[i - 1]))

  def mean_ahead(t):       # 2 * turn(t) / t, as get_curvature_from_plan does with the yaw
    i = next(j for j in range(1, POINTS) if T_IDXS[j] >= t)
    part = (t - T_IDXS[i - 1]) / (T_IDXS[i] - T_IDXS[i - 1])
    return 2 * (turn[i - 1] + part * (turn[i] - turn[i - 1])) / t
  return mean_ahead(SOON) - mean_ahead(NOW_T)


def _ramp(x: float, lo: float, hi: float) -> float:
  return min(max((x - lo) / (hi - lo), 0.0), 1.0)


class LookAhead:
  def __init__(self) -> None:
    self.reset()

  def reset(self) -> None:
    self.on = 0.0          # 0..1, comes and goes over RAMP_S
    self.size = None       # m/s^2, recent size of the request
    self.shift = 0.0       # 1/m, last usable path_shift()
    self.straight = 0.0    # 0..1 for rampilot_soft_pushback

  def update(self, active: bool, v_ego: float, request: float, shift: float | None, hands_on: bool, lane_change: bool) -> float:
    """active: steering on; request: curvature asked for (1/m); shift: path_shift(), None when unusable;
    lane_change: from its start until the lane-change step has finished with the request. Then nothing is added from the
    first cycle, so that step's own rate limit takes out what was there; only the push back fades. With hands on, or
    without a path, the last shift fades out and no new one is taken. Returns the curvature to add, sets `straight`."""
    if not (active and math.isfinite(v_ego) and math.isfinite(request)):
      self.reset()
      return 0.0
    a = abs(request) * v_ego ** 2
    self.size = a if self.size is None else max(a, self.size + DT / (BEND_TAU + DT) * (a - self.size))
    usable = shift is not None and math.isfinite(shift) and not hands_on and not lane_change
    if usable:
      self.shift = shift
    step = DT / RAMP_S if usable else -DT / RAMP_S
    self.on = min(max(self.on + step, 0.0), 1.0)
    self.straight = self.on * (1.0 - _ramp(self.size, *STRAIGHT))
    if not LOW_V[0] < v_ego < HIGH_V[1]:
      self.straight = 0.0   # the push back is the same with and without at both ends, so no step
    amount = self.straight * _ramp(v_ego, *LOW_V) * (1.0 - _ramp(v_ego, *HIGH_V))
    if amount <= 0.0 or lane_change:
      return 0.0
    return amount * min(max(self.shift * v_ego ** 2, -CAP), CAP) / v_ego ** 2
