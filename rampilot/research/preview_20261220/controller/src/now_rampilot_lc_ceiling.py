"""RamPilot: during a lane change the Ram 1500 pushes toward the new lane with at most CAP more than the road's own bend,
and builds that push no faster than BUILD. The push back is never limited.

Why. On 12/17/2026 Mark changed lanes by hand five times: his push toward the new lane peaked at 0.49 m/s^2 with a
lateral jerk of 1.04 m/s^3, crossing the line after 2.5 s. RamPilot's 21 lane changes on the same roads peaked at 0.92 and
2.22, crossing after 2.0 s. The rate limit in rampilot_lane_change.py (0.75 m/s^3 for the first swing) makes the start
gentle but not the size: the model keeps building the push for longer.

What it does, after the rate limit in rampilot_lane_change.py and before stock curvature clipping, in controlsd:
  - starts only at the start of a lane change (laneChangeStarting or laneChangeFinishing with a known side, after
    neither), at START_V (about 56 mph) or faster, with a confident lane line (LINE_PROB) seen in the last LINE_FRESH_S.
    A lane change already under way when steering comes back or the truck speeds up is left alone. The replays cover
    lane changes from 60 mph.
  - the push toward the new lane is the request minus the road. The road is the request held before the lane change
    (running mean over BASE_TAU), or the lane lines' bend when that bends further toward the new lane: the bend here
    (NEAR_X) or the bend coming (FAR_X, which on the recorded drives matched the bend the truck met 1.5 to 3.5 s later at
    0.82 to 0.96, at about full size). So a bend toward the new lane is followed in full, also one that starts during the
    lane change, and the ceiling only ever loosens with the road, never tightens.
  - lane lines count only when confident. The camera drops their confidence for about 2 to 3 s in the middle of every
    lane change, and their shape then swings by up to 0.5 m/s^2 on straight road; the last confident reading is held
    through that, and the far reading covers the road the truck meets meanwhile.
  - that push is held to CAP, and it may grow by at most BUILD per second (from the push actually sent, so after an
    easing it builds again from there). Everything else passes as it is: the push back toward the old lane, any easing,
    any request on the old lane's side. The driver's own steering and override are untouched.
  - it lifts at RELEASE per second (the same as the lane-change smoother's other limit) until the request is under it,
    then hands back: TAIL_S after the lane change ends, below STOP_V, when the side changes, when no confident lane line
    has been seen for ROAD_LOST_S, or when the request pulls more than LIFT_ABOVE past the road (a bend the lines miss;
    the recorded lane changes asked for at most 0.99).
    Lateral control turning off (pause) hands back at once.
Nothing here adds torque or changes a limit: the output is always between the road and the request.

Evidence (private report ram-advisor-private/rampilot/drive-2026-12-17-manual; this file run as controlsd calls it):
  - every recorded lane change at 56 mph or more on six drives (12/15-12/17), request replayed as logged: 35 of 43 are
    limited, their push toward the new lane 0.57-0.99 m/s^2 -> 0.50; outside lane changes the request is unchanged
    (largest difference 4.4e-16); where a bend toward the new lane began during the lane change, the bend was followed;
  - closed loop on the truck model fitted to the 12/16-12/17 drives, 16 lane changes above 60 mph, together with
    rampilot_soft_pushback.py: push toward the new lane 0.87 -> 0.73 m/s^2 typical, 1.25 -> 1.08 strongest (the truck's
    own response adds to the capped request); jerk 2.14 -> 1.63 m/s^3 (Mark's own: 0.49 and 1.04); the steer back is
    unchanged (0.41); the truck is behind the old path by 0.12 m typically, 0.42 m at most.
Replays measure requests and the model of the truck; lane completion time and comfort are measured on the road.
"""
from __future__ import annotations

import math

from openpilot.selfdrive.controls.lib.rampilot_bend_strength import applies  # noqa: F401  (same car and controller)

CAP = 0.5            # m/s^2, most push toward the new lane above the road (Mark's own: 0.49)
BUILD = 0.8          # m/s^3, how fast that push may grow (Mark's own jerk: 1.04)
RELEASE = 2.5        # m/s^3, how fast the ceiling lifts when it hands back
TAIL_S = 1.0         # s after the lane change ends
START_V = 25.0       # m/s, about 56 mph
STOP_V = 20.0        # m/s, about 45 mph
BASE_TAU = 1.0       # s, running mean of the request before a lane change
ROAD_TAU = 0.5       # s, smoothing of the lane lines' bend
LINE_FRESH_S = 0.5   # s: a lane change is held only with a confident lane line this recent at its start
ROAD_LOST_S = 4.0    # s without a confident lane line (the mid-lane-change dropouts last 2 to 3 s)
LIFT_ABOVE = 1.2     # m/s^2 of push past the road: a bend the lines miss (recorded lane changes peak at 0.99)
LINE_PROB = 0.5      # lane lines used from this probability
NEAR_X = (5.0, 60.0)    # m, the stretch the bend here is read from
FAR_X = (40.0, 120.0)   # m, the stretch the bend coming is read from
MIN_SPEED = 1.0      # same floor as drive_helpers.MIN_SPEED
DT_CTRL = 0.01       # controlsd runs at 100 Hz

LC_RIGHT = 1         # curvature sign of a lane change to the right (as rampilot_lane_change.py)
LC_LEFT = -1
LC_NONE = 0

IDLE, HOLDING, LIFTING = 0, 1, 2

_fit_rows: dict[tuple, tuple[list[int], list[float]] | None] = {}


def _bend_row(xs: tuple[float, ...], span: tuple[float, float]) -> tuple[list[int], list[float]] | None:
  """Indices and weights that give the second-order coefficient of a least-squares quadratic over `span` (cached)."""
  key = (span, xs)
  if key in _fit_rows:
    return _fit_rows[key]
  _fit_rows[key] = None
  idx = [i for i, x in enumerate(xs) if span[0] <= x <= span[1]]
  if len(idx) < 4:
    return None
  # normal equations for y = a + b x + c x^2, solved for the row that gives c
  pts = [xs[i] for i in idx]
  s = [sum(x ** k for x in pts) for k in range(5)]
  m = [[s[0], s[1], s[2]], [s[1], s[2], s[3]], [s[2], s[3], s[4]]]
  det = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0]) +
         m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
  if abs(det) < 1e-12:
    return None
  # third row of the inverse (cofactors of the third column, transposed)
  inv2 = [(m[1][0] * m[2][1] - m[1][1] * m[2][0]) / det, -(m[0][0] * m[2][1] - m[0][1] * m[2][0]) / det,
          (m[0][0] * m[1][1] - m[0][1] * m[1][0]) / det]
  w = [inv2[0] + inv2[1] * x + inv2[2] * x * x for x in pts]
  _fit_rows[key] = (idx, w)
  return _fit_rows[key]


def road_curvature(lane_lines, probs, span: tuple[float, float] = NEAR_X) -> float:
  """The road's bend over `span` (1/m, positive to the right like desiredCurvature) from the camera's lane lines: twice
  the quadratic term of each confident line, weighted by its probability. nan when no line is confident."""
  try:
    total = weight = 0.0
    for line, p in zip(lane_lines, probs, strict=False):
      p = float(p)
      if not (p >= LINE_PROB):
        continue
      xs, ys = tuple(float(x) for x in line.x), line.y
      row = _bend_row(xs, span)
      if row is None or len(ys) != len(xs):
        continue
      c = sum(w * float(ys[i]) for i, w in zip(*row, strict=True))
      if not math.isfinite(c):
        continue
      total += 2.0 * c * p
      weight += p
    return total / weight if weight > 0.0 else math.nan
  except (TypeError, ValueError, AttributeError):
    return math.nan


def road_curvatures(lane_lines, probs) -> tuple[float, float]:
  """(bend here, bend coming) from this model frame's lane lines; nan where no line is confident."""
  return road_curvature(lane_lines, probs, NEAR_X), road_curvature(lane_lines, probs, FAR_X)


class LaneChangeCeiling:
  def __init__(self, cap: float = CAP, build: float = BUILD, release: float = RELEASE):
    if not (0.0 < cap and 0.0 < build <= release):
      raise ValueError("cap and build above 0, release at least build")
    self.cap, self.build, self.release = cap, build, release
    self._base_mean = None     # running mean of the request while idle (1/m)
    self._road = [None, None]  # smoothed lane-line bend here and coming (1/m)
    self._road_age = math.inf  # s since the last confident lane line
    self._was_in_lane_change = False
    self._idle()

  def _idle(self) -> None:
    self.state = IDLE
    self._side = LC_NONE
    self._base0 = 0.0
    self._base_held = 0.0      # the road the push is measured from; only ever moves toward the new lane (1/m)
    self._push = 0.0           # the push toward the new lane actually sent last cycle (m/s^2)
    self._tail = 0.0

  @property
  def active(self) -> bool:
    return self.state != IDLE

  def pause(self, in_lane_change: bool) -> None:
    """Lateral control off: hand back at once and forget the request's history."""
    self._idle()
    self._base_mean = None
    self._was_in_lane_change = in_lane_change

  def _road_update(self, road, dt: float) -> None:
    try:
      near, far = (float(x) for x in road)
    except (TypeError, ValueError):
      near = far = math.nan
    fresh = self._road_age > ROAD_LOST_S
    seen = False
    for i, x in enumerate((near, far)):
      if math.isfinite(x):
        seen = True
        self._road[i] = x if self._road[i] is None or fresh else self._road[i] + dt / (ROAD_TAU + dt) * (x - self._road[i])
    if seen:
      self._road_age = 0.0
    else:
      self._road_age += dt
      if self._road_age > ROAD_LOST_S:
        self._road = [None, None]

  def base(self) -> float:
    """The road the push is measured from (1/m): the request before the lane change, or the lane lines' bend (here or
    coming) when that bends further toward the new lane. Within one lane change it only ever moves toward the new
    lane, so the ceiling never tightens."""
    b = self._base_held
    for x in self._road:
      if x is not None and x * self._side > b * self._side:
        b = x
    return b

  def update(self, in_lane_change: bool, v_ego: float, direction: int, curvature: float,
             road: tuple[float, float] = (math.nan, math.nan), dt: float = DT_CTRL) -> float:
    """The request for this cycle (1/m). `curvature` is the request after the lane-change rate limit; `road` is
    road_curvatures() of this cycle's model frame (nan where unknown)."""
    self._road_update(road, dt)
    if not (math.isfinite(curvature) and math.isfinite(v_ego)):
      self.pause(in_lane_change)
      return curvature
    starting = in_lane_change and not self._was_in_lane_change
    self._was_in_lane_change = in_lane_change

    if self.state == IDLE:
      if self._base_mean is None:
        self._base_mean = curvature
      if not (starting and direction in (LC_RIGHT, LC_LEFT) and v_ego >= START_V and self._road_age <= LINE_FRESH_S):
        self._base_mean += dt / (BASE_TAU + dt) * (curvature - self._base_mean)
        return curvature
      # the road before the lane change: the running mean of the request up to the previous cycle
      self.state, self._side, self._base0, self._push, self._tail = HOLDING, direction, self._base_mean, 0.0, TAIL_S
      self._base_held = self._base0

    v2 = max(v_ego, MIN_SPEED) ** 2
    b = self._base_held = self.base()
    push = (curvature - b) * self._side * v2

    if self.state == HOLDING:
      if in_lane_change:
        self._tail = TAIL_S
      else:
        self._tail = max(0.0, self._tail - dt)
      other_side = in_lane_change and direction in (LC_RIGHT, LC_LEFT) and direction != self._side
      if (self._tail <= 0.0 or v_ego < STOP_V or other_side or self._road_age > ROAD_LOST_S or push > LIFT_ABOVE):
        self.state = LIFTING

    if self.state == HOLDING:
      limit = min(self.cap, max(self._push, 0.0) + self.build * dt)
    else:
      limit = max(self._push, 0.0) + self.release * dt

    if push <= limit:
      self._push = push
      if self.state == LIFTING:
        self._idle()
        self._base_mean = curvature
      return curvature
    self._push = limit
    return b + limit * self._side / v2
