"""Limit the rate of change of requested curvature during a lane change: gently for the swing into the new lane, faster
for everything after it.

controlsd calls this smoother at 100 Hz, before stock curvature clipping, using
the current model action and the previously applied curvature request. Smoothing
starts when the model reports laneChangeStarting or laneChangeFinishing at or
above LC_MIN_SPEED. It continues for LC_TAIL_S after the flag clears. Dropping
below LC_MIN_SPEED immediately clears the tail and passes through the request;
so does lateral control turning off (controlsd calls pause()).

Two limits:
  - LC_MAX_LAT_JERK, 0.75 m/s^3: only for the request moving toward the lane-change side during the first swing into
    the new lane (the gentle start Lisa chose);
  - LC_MAX_LAT_JERK_BACK, 2.5 m/s^3: every other change. That covers the steer back once the truck reaches the new
    lane, the release of the counter-steer that follows it, any later change in either direction (the tail, a curve),
    and both directions when the side is unknown.
Stock allows 5.0 m/s^3 everywhere, and clip_curvature still applies after this.

The first swing ends, for good in that lane change, at the first of:
  - the model's request coming back by half of the largest swing it made toward the lane-change side, measured from
    the curvature in use when the lane change started (so a lane change begun in a curve is measured from the curve);
    swings under LC_MIN_SWING (m/s^2) are too small to tell from noise and do not count;
  - the model reporting laneChangeFinishing (a backstop for a curve building toward the side during the lane change);
  - a pause: speed under LC_MIN_SPEED or lateral control off. Coming back inside the same lane change does not start a
    new first swing, so a short dip can not re-arm the gentle limit in the middle of the counter-steer.

Why: the first version (a05d929) used 0.75 both ways. On 2026-11-30 that held back the steer back after the truck
entered the new lane, and at highway speed the truck overshot the new lane's centre (worst 1.28 m; 4 of 27 lane
changes put the truck's side over the far line, against 1 of 44 on stock). An offline replay of the recorded lane
changes gave a median steer-back delay of 0.29 s (0.71 s for 9 in 10) for 0.75 both ways and 0.01 s for stock.
A limit that is only direction-based (0.75 toward the side all the way through) still slowed the release of the
counter-steer, holding the truck toward the lane it left; hence the first-swing rule.
Report: ram-advisor-private/rampilot/incidents-2026-11-30.

Side: from modelV2.meta.laneChangeDirection, as LC_RIGHT or LC_LEFT. openpilot's curvature is positive to the right
(latcontrol_angle steers to -desired_curvature, and a positive steering angle is a left turn); on 110 recorded lane
changes the logged side matched the way the request moved every time. The side is kept through the tail, because the
model clears it on the tick the lane change ends.

Replaying recorded model inputs measures changes to steering requests, not the truck's path: the effect on the path,
lane completion time, driver comfort and warnings is measured only on the road.
"""
from __future__ import annotations

LC_MAX_LAT_JERK = 0.75       # m/s^3, the first swing toward the lane-change side (stock limit everywhere: 5.0)
LC_MAX_LAT_JERK_BACK = 2.5   # m/s^3, every other change during a lane change and its tail
LC_MIN_SWING = 0.2           # m/s^2, a smaller swing toward the side never ends the first swing
LC_TAIL_S = 1.0              # the limits stay this long after the lane change ends
LC_MIN_SPEED = 9.0           # m/s (about 20 mph); below this the stock behaviour is unchanged
MIN_SPEED = 1.0              # same floor as drive_helpers.MIN_SPEED
DT_CTRL = 0.01               # controlsd runs at 100 Hz

LC_RIGHT = 1                 # curvature sign of a lane change to the right
LC_LEFT = -1
LC_NONE = 0


class LaneChangeSmoother:
    def __init__(self, max_lat_jerk: float = LC_MAX_LAT_JERK, tail_s: float = LC_TAIL_S,
                 min_speed: float = LC_MIN_SPEED, max_lat_jerk_back: float = LC_MAX_LAT_JERK_BACK,
                 min_swing: float = LC_MIN_SWING):
        if not (0.0 < max_lat_jerk <= max_lat_jerk_back):
            raise ValueError("the faster limit must be at least the gentle one, both above 0")
        self.max_lat_jerk = max_lat_jerk
        self.max_lat_jerk_back = max_lat_jerk_back
        self.min_swing = min_swing
        self.tail_s = tail_s
        self.min_speed = min_speed
        self.reset()

    def reset(self) -> None:
        """Forget everything (a fresh start)."""
        self._tail = 0.0
        self._direction = LC_NONE
        self._base = 0.0          # curvature in use when this lane change's side became known
        self._peak = 0.0          # largest swing of the request toward the side, from _base (1/m)
        self._first_swing = False
        self._was_in_lane_change = False

    def pause(self, in_lane_change: bool, direction: int = LC_NONE) -> None:
        """Pass-through period (speed under LC_MIN_SPEED, or lateral control off): no tail, no first swing. The lane
        change itself and its side are remembered while it lasts, so coming back inside it is not taken for a new one."""
        self._tail = 0.0
        self._first_swing = False
        self._was_in_lane_change = in_lane_change
        if not in_lane_change:
            self._direction = LC_NONE
        elif direction in (LC_RIGHT, LC_LEFT):
            self._direction = direction

    @property
    def active(self) -> bool:
        return self._tail > 0.0

    @property
    def direction(self) -> int:
        return self._direction

    @property
    def first_swing(self) -> bool:
        return self._first_swing

    def update(self, in_lane_change: bool, v_ego: float, prev_curvature: float, new_curvature: float,
               dt: float = DT_CTRL, direction: int = LC_NONE, finishing: bool = False) -> float:
        """The request for this cycle: `new_curvature`, rate-limited while a lane change is active or in its tail.

        `direction` is the current model frame's lane-change side (LC_RIGHT, LC_LEFT or LC_NONE); `finishing` is True
        while the model reports laneChangeFinishing."""
        if not (v_ego >= self.min_speed):
            self.pause(in_lane_change, direction)
            return new_curvature
        if in_lane_change:
            self._tail = self.tail_s
            new_side = direction != LC_NONE and self._direction != LC_NONE and direction != self._direction
            starting = not self._was_in_lane_change or new_side
            if direction in (LC_RIGHT, LC_LEFT) and starting:   # a lane change starts, or changes side
                self._direction = direction
                self._base = prev_curvature
                self._peak = 0.0
                self._first_swing = True
            elif direction in (LC_RIGHT, LC_LEFT) and self._direction == LC_NONE:
                self._direction = direction   # side learned mid lane change (after a pause, or a first frame with no side): no first swing, so the faster limit
        elif self._tail > 0.0:
            self._tail = max(0.0, self._tail - dt)
        else:
            self.reset()
            return new_curvature
        self._was_in_lane_change = in_lane_change

        v2 = max(v_ego, MIN_SPEED) ** 2
        if self._first_swing:
            swing = (new_curvature - self._base) * self._direction
            self._peak = max(self._peak, swing)
            if finishing or (self._peak * v2 >= self.min_swing and swing <= self._peak / 2.0):
                self._first_swing = False   # the model is steering back: no more gentle limit in this lane change

        toward = self.max_lat_jerk * dt / v2
        fast = self.max_lat_jerk_back * dt / v2
        up = down = fast
        if self._first_swing:
            if self._direction == LC_RIGHT:
                up = toward
            else:
                down = toward
        out = min(max(new_curvature, prev_curvature - down), prev_curvature + up)
        if not in_lane_change and self._tail == 0.0:   # last tail tick: the next lane change starts afresh
            self.reset()
        return out
