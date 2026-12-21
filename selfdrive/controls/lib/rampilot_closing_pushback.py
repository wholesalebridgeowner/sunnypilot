"""RamPilot (offline research candidate, PR #65, not for installation): the softer push back of rampilot_soft_pushback.py
applies only to the part of a small error the truck is already closing; the rest of the error gets the stock push back.

Why. The soft push back (48cb508, kept in 4fd26a0) halves the proportional push on every error under 0.3 m/s^2. That calmed
the quick back-and-forth the driver felt (1.4-4 s swings), but it also halves the push on slow drift, where the steering
needs the torque to get past its own friction. Since the winter tires (12/15) the steering model fitted to the drives is
stickier (friction torque about a third larger) and the slow 4-17 s lane weave grew:
  - same road, Dec 20 (4fd26a0) against Dec 7 (8c0f838): slow lane weave 7.0 vs 5.4 cm, larger in 9 of 10 windows; the
    gyro's own path weave larger in 9 of 10; the slow proportional push 6.9 vs 18.1 (350-scale);
  - slow-band tracking (truck's turn over the request, 0.07-0.23 Hz): 0.56 on Dec 20 vs 0.73 on Dec 7, phase alike.
The stock controller has no rate term, so it does not see that the truck is already moving toward the request. This file
gives it that view, and only for the one thing it changes: whether the soft push back applies.

What it does, every cycle while lateral control is active:
  - the measured turn (lateral acceleration, with 4fd26a0's quick part from the motion sensor) is differenced and
    filtered at RATE_HZ: how fast the truck's turn is moving now (m/s^3);
  - closing share = (rate x T_AHEAD) / error, kept between 0 and 1: the part of the error the truck will close within
    T_AHEAD at its present rate. 0 when it is moving away from the request, standing still, or the error is tiny;
  - proportional share = 1 - (1 - soft share) x closing share. Between the soft share (4fd26a0) and 1 (stock): the soft
    push back on the closing part, the stock push back on the rest.
Nothing else changes: the integrator, feed-forward, friction, push share, bend extra, hand-off, lane-change limits,
controller output limit, torque and rate limits, Panda limits, driver monitoring, override and disengagement are untouched.
The proportional term can only move back toward stock, so the output change against 4fd26a0 is at most what the soft push
back takes off (rampilot_soft_pushback.MAX_CHANGE) and never goes past stock. Off below 40 mph (where the soft push back is
off), with the neural-network lateral control, and for every other car, exactly as the soft push back.

Evidence (closed-loop replay on truck models fitted to the drives; scratch tools nextgen*.py, see the research report):
  - winter truck, 62-86 mph straights (33 windows): slow lane weave 4.46 -> 3.57 cm (Dec 7 controller 3.12, 48cb508 4.50,
    v4 4.43); quick swings 2.73 -> 3.03 (Dec 7 3.67); faster 0.7-1.5 s jiggle 3.18 -> 3.50 (Dec 7 3.09);
  - winter truck, 45-62 mph (11 windows): slow 5.80 -> 3.82 (Dec 7 3.55); quick 3.04 -> 3.86 (Dec 7 6.47);
  - slow weave better than 4fd26a0 in all 14 stressed models (stickier, looser, 0.1 s slower, 20 % stronger or weaker,
    double sensor play; both speed bands); quick swings stay below the Dec 7 controller's in all 14.
  - cost: the 0.7-1.5 s jiggle rises 3-22 % over 4fd26a0 on the highway models. Replays measure the model; the road
    decides. Not validated on the truck.
"""
import math

T_AHEAD = 0.5    # s: closing within this, at the present rate, counts as already under way
RATE_HZ = 2.0    # Hz: low-pass on the measured turn's rate of change
DT = 0.01        # s: controlsd's cycle
MAX_RATE = 20.0  # m/s^3: a measured rate beyond this is not trusted (a jump in the reading, not motion)
MIN_ERROR = 1e-3  # m/s^2: below this the error is too small to share out; the share is 0 (stock, on almost nothing)

_ALPHA = DT / (1.0 / (2.0 * math.pi * RATE_HZ) + DT)


class ClosingGate:
  """How much of the present error the truck is already closing on its own, 0..1."""

  def __init__(self):
    self.prev = None    # last measured lateral acceleration, m/s^2
    self.rate = 0.0     # filtered rate of change of it, m/s^3
    self.share = 0.0    # last closing share (for logs and tests)

  def reset(self):
    self.prev = None
    self.rate = 0.0
    self.share = 0.0

  def update(self, active: bool, measured_lat_accel: float, error_lat_accel: float) -> float:
    """measured_lat_accel: the turn the controller works from (m/s^2); error_lat_accel: request minus that (m/s^2), the
    same error the soft push back is sized on. Returns the closing share; 0 (stock) when inactive or on bad numbers."""
    try:
      m, e = float(measured_lat_accel), float(error_lat_accel)
    except (TypeError, ValueError):
      self.reset()
      return 0.0
    if not active or not (math.isfinite(m) and math.isfinite(e)):
      self.reset()
      return 0.0
    if self.prev is None:
      self.prev = m
      self.share = 0.0
      return 0.0
    raw = (m - self.prev) / DT
    self.prev = m
    if not math.isfinite(raw) or abs(raw) > MAX_RATE:
      self.rate = 0.0       # a jump in the reading: start the rate over, no closing credit
      self.share = 0.0
      return 0.0
    self.rate += _ALPHA * (raw - self.rate)
    if abs(e) < MIN_ERROR:
      self.share = 0.0
    else:
      self.share = min(max(self.rate * T_AHEAD / e, 0.0), 1.0)
    return self.share


def p_share(soft_share: float, closing_share: float) -> float:
  """Proportional share to use: soft_share (rampilot_soft_pushback.p_scale) on the closing part, 1 (stock) on the rest.
  Always between soft_share and 1; stock (1) on bad numbers."""
  try:
    s, c = float(soft_share), float(closing_share)
  except (TypeError, ValueError):
    return 1.0
  if not (math.isfinite(s) and math.isfinite(c)):
    return 1.0
  s = min(max(s, 0.0), 1.0)
  c = min(max(c, 0.0), 1.0)
  return 1.0 - (1.0 - s) * c
