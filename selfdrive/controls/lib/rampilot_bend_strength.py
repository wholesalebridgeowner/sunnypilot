"""RamPilot: the Ram 1500 steers with more torque in real bends at highway speed, and adds nothing on straight road.

The torque controller turns lateral acceleration into steering torque by dividing by a factor, fixed at 2.0 for the
Ram 1500. Most drives since early November need more torque than that for the same cornering, so steady bends reach
90-97 % of the request. From 12/9 to 12/15/2026 the whole controller used the factor torqued measures on the truck
(commit 6e514bb). Bends improved, but every small correction on straight road got stronger too. The steering sticks: the
wheel stays still until the torque passes about a tenth of full, then jumps. The stronger corrections broke it loose
more in the replays, the driving model steered back, and the truck went side to side.

This module leaves the controller at 2.0 and adds feed-forward only for the bend itself:
  - nothing until the request passes BEND_START, and above that only for the part beyond it. Straight road and lane
    centring stay below it. (For a few seconds after a bend the total torque still differs a little from the stock
    controller's, because the integrator settled at another value in the bend.)
  - on a slowly followed copy of the request (BEND_TAU), so quick turn-in corrections inside a bend do not get stronger.
    Never for more than the request asks now, so the extra goes down with the request when the bend opens or the model
    eases off.
  - never for more than the torque the bend needs after the road's banking is taken off.
  - sized by torqued's factor, held to [FACTOR_MIN, 2.0]: none at 2.0, at most a third more at 1.5. The size moves
    slowly (GAIN_RATE), so a lost or jumping learner message does not step the steering.
  - not at or below BLEND_V[0], fully from BLEND_V[1]: there is little recorded bend data in between.
  - when a lane change starts, the slow copy is cut to the bend the truck is in at that moment; during the lane change and
    LC_TAIL_S after it, it can only go down. The manoeuvre itself adds nothing.
  - at most EXTRA_MAX.
Friction, offset, P and I stay stock. The sum still goes through the controller's own output limit, its windup guard and
its saturation warning, and the torque limits, rate limits and Panda limits are unchanged. Off with the neural-network
lateral control (that path has its own feed-forward), and for every other car. A driver steering against a bend feels the
extra as more resistance, at most a fifth of full torque; when the driver's hand counts as an override is unchanged.
"""
import math

RAM_1500 = "RAM_1500_5TH_GEN"
DT_CTRL = 0.01          # controlsd runs at 100 Hz
BEND_START = 0.3        # m/s^2 of requested lateral acceleration
BEND_TAU = 2.0          # s
FACTOR_MIN = 1.5
BLEND_V = (20.0, 25.0)  # m/s, about 45 and 56 mph
GAIN_RATE = 0.1         # per s; the gain is fixed factor / learned factor - 1, so 0 to 0.33
EXTRA_MAX = 0.4         # m/s^2, a fifth of full torque at the fixed factor
LC_TAIL_S = 1.0


def applies(CP) -> bool:
  """True for the Ram 1500 on the torque controller."""
  return CP.brand == "chrysler" and CP.carFingerprint == RAM_1500 and CP.lateralTuning.which() == "torque"


def target_gain(learned, fixed_factor: float) -> float:
  """Extra strength per unit of bend for this learned factor; 0 when it is not a usable number."""
  try:
    x = float(learned)
  except (TypeError, ValueError):
    return 0.0
  if not math.isfinite(x) or x <= 0.0:
    return 0.0
  return fixed_factor / min(max(x, FACTOR_MIN), fixed_factor) - 1.0


def same_side(a: float, b: float) -> float:
  """The smaller of the two in size, when both point the same way; otherwise 0."""
  if a * b <= 0.0:
    return 0.0
  return math.copysign(min(abs(a), abs(b)), a)


class BendStrength:
  def __init__(self, fixed_factor: float):
    self.fixed_factor = fixed_factor
    self.gain = 0.0
    self.reset()

  def reset(self) -> None:
    self.slow = 0.0
    self.lc_tail = 0.0

  def update(self, active: bool, v_ego: float, desired_lateral_accel: float, roll_accel: float, learned,
             in_lane_change: bool) -> float:
    """Extra feed-forward in m/s^2, same sign as the request. learned is None when torqued's message is not valid.
    roll_accel is the road's banking in the same sign convention (roll * g), as the controller subtracts it."""
    step = GAIN_RATE * DT_CTRL
    self.gain += min(max(target_gain(learned, self.fixed_factor) - self.gain, -step), step)

    if not active or not all(math.isfinite(x) for x in (v_ego, desired_lateral_accel, roll_accel)):
      self.reset()
      return 0.0

    if in_lane_change and self.lc_tail <= 0.0:
      self.slow = same_side(self.slow, desired_lateral_accel)
    self.lc_tail = LC_TAIL_S if in_lane_change else max(self.lc_tail - DT_CTRL, 0.0)
    slow = self.slow + DT_CTRL / (BEND_TAU + DT_CTRL) * (desired_lateral_accel - self.slow)
    self.slow = slow if self.lc_tail <= 0.0 else same_side(self.slow, slow)

    bend = same_side(same_side(self.slow, desired_lateral_accel), desired_lateral_accel - roll_accel)
    speed = min(max((v_ego - BLEND_V[0]) / (BLEND_V[1] - BLEND_V[0]), 0.0), 1.0)
    extra = min(max(abs(bend) - BEND_START, 0.0) * self.gain * speed, EXTRA_MAX)
    return math.copysign(extra, bend)
