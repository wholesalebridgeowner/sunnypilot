"""RamPilot: on straight road at about 45 to 55 mph the Ram 1500 steers the way the 12/16-12/18 builds did.

Why. The driver reported weaving in the lane and no improvement since. On the same road, same direction, closest speed
within 2 mph, hands off, the builds since 12/19 weave more at 44-56 mph than the 12/16-12/18 builds: x1.56 to x1.86 by the
lane lines and x1.40 to x1.94 by the gyro, over two stretch lengths and four reference drives (PR #65, weave_20261230
section 10). 2346cfd alone is x1.08 to x1.66 by the lane lines, on 4 to 8 stretches. Three things changed on 12/18-12/19:
the softer push on small errors (rampilot_soft_pushback.py), the 0.78 push share and the motion-sensor reading
(rampilot_pose_feedback.py). Which of them did it is not known, so here all three go back together.

What it does. One number, the share of today's steering (2346cfd): 1 = 2346cfd to the last bit, 0 = none of the three, in
a straight line between. It is the larger of two:
  - speed: 0 up to SPEED_V[0] (about 55 mph), 1 from SPEED_V[1] (about 65 mph) on. Below about 40 mph all three are off
    anyway, as on the truck now.
  - bend: 0 while the request and the truck's turn are both under BEND_A[0] (0.35 m/s^2), 1 from BEND_A[1] (0.7 m/s^2);
    it rises with the turn and falls back over HOLD_TAU (1 s), so a swing through straight ahead still counts as a bend.
The bend part is there because of the 12/26 ramp at 47 mph: in the replay the full push and the wheel reading take the
truck 14-24 cm farther out there than 2346cfd does. With it the ramp is steered by 2346cfd.
The share moves over SHARE_TAU (0.3 s), so neither speed nor a bend makes a step.

Nothing else changes: feed-forward, friction, integrator gain, bend extra, hand-off, lane-change limits, the controller's
output limit, torque, rate and Panda limits, driver monitoring, override and disengagement. Off with the neural-network
lateral control and for every other car (both files it scales are).

Not known: how it drives. The play in the wheel reading is not known, so no simulator here can clear steering by the wheel
reading alone. The builds since 12/19 have less quick back-and-forth (x0.58 to x0.97); some of it can come back.
"""
import math

DT = 0.01                # s, controlsd's cycle
SPEED_V = (24.6, 29.0)   # m/s, about 55 and 65 mph
BEND_A = (0.35, 0.7)     # m/s^2 of request or turn
HOLD_TAU = 1.0           # s
SHARE_TAU = 0.3          # s


def _ramp(x: float, lo: float, hi: float) -> float:
  return min(max((x - lo) / (hi - lo), 0.0), 1.0)


class MidSpeed:
  def __init__(self):
    self.turn = None    # m/s^2: the larger of request and turn, held over HOLD_TAU
    self.share = 1.0    # of 2346cfd's three changes; 1 = 2346cfd

  def reset(self):
    self.turn = None
    self.share = 1.0

  def update(self, active: bool, v_ego: float, desired_lat_accel: float, wheel_lat_accel: float) -> float:
    """Share of 2346cfd's softer push back, push share and motion-sensor reading to use now (1 = all of it)."""
    try:
      v, want, have = float(v_ego), float(desired_lat_accel), float(wheel_lat_accel)
    except (TypeError, ValueError):
      self.reset()
      return 1.0
    if not active or not (math.isfinite(v) and math.isfinite(want) and math.isfinite(have)):
      self.reset()
      return 1.0
    now = max(abs(want), abs(have))
    first = self.turn is None
    self.turn = now if first else max(now, self.turn + DT / (HOLD_TAU + DT) * (now - self.turn))
    target = max(_ramp(v, *SPEED_V), _ramp(self.turn, *BEND_A))
    self.share = target if first else self.share + DT / (SHARE_TAU + DT) * (target - self.share)
    return self.share
