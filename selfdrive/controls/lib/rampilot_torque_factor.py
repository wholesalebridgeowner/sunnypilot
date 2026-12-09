"""RamPilot: the Ram 1500 steers with the learned lateral-acceleration factor at highway speed, held to a fixed range.

The torque controller works in lateral acceleration (request, error, P, I and feed-forward) and turns its output into
steering torque by dividing by a factor. The Ram 1500's factor is fixed at 2.0 (opendbc torque_data/override.toml).
The truck matched it in early November (steady bends reached 99-101 % of the request); on most drives since it needs
more torque for the same cornering (the comma's steering learner, torqued, read 1.96 then, 1.49 in December and 1.40
on 12/8, which is torqued's own floor), so the controller falls short in bends and steady bends reach 90-97 %. Torque
sent equals torque requested and the steering motor follows it, so nothing downstream trims the torque.

torqued already learns the factor on the truck; stock openpilot applies its values only for Toyota, Hyundai, Rivian
and Honda. Here the Ram 1500 applies the learned factor only:
  - held between FACTOR_MIN and FACTOR_MAX. FACTOR_MAX 2.0 is the fixed value, so the controller is never weaker
    than before. FACTOR_MIN 1.5 caps it at 2.0 / 1.5 = 1.33 times: for a given request and error, the whole torque
    (feed-forward, P and I) is at most 1.33 times what the fixed factor gives.
  - at speed. torqued collects data only at 15 m/s and faster, so the fixed factor is used at and below BLEND_V[0],
    the learned one from BLEND_V[1], and a straight-line blend in between.
  - not with sunnypilot's neural-network lateral control on (off on this truck): that path keeps the fixed factor.
Friction and offset stay the fixed values (the learned friction sits at its upper bound on every drive, so it is not
a measurement); friction stays 0.05 of torque whatever the factor. The maximum steering torque, its rate limits and
the Panda limits are unchanged: the controller's output is clipped to the same full torque.
"""
import math

RAM_1500 = "RAM_1500_5TH_GEN"
FACTOR_MIN = 1.5
FACTOR_MAX = 2.0
BLEND_V = (15.0, 20.0)  # m/s: fixed factor at and below the first, learned factor from the second
# The controller stores the factor as a 32-bit float (1.6 reads back as 1.6000000238); smaller differences than this
# are not a change, so an unchanged factor does not reconfigure the controller every cycle.
SAME = 1e-4


def applies(CP) -> bool:
  """True for the Ram 1500 on the torque controller."""
  return CP.brand == "chrysler" and CP.carFingerprint == RAM_1500 and CP.lateralTuning.which() == "torque"


def bounded_factor(learned) -> float | None:
  """The learned factor held to [FACTOR_MIN, FACTOR_MAX]; None when it is not a usable number."""
  try:
    x = float(learned)
  except (TypeError, ValueError):
    return None
  if not math.isfinite(x) or x <= 0.0:
    return None
  return min(max(x, FACTOR_MIN), FACTOR_MAX)


def factor_for(learned, fixed_factor: float, v_ego: float) -> float:
  """The factor to use at this speed: fixed at and below BLEND_V[0], the bounded learned one from BLEND_V[1], a
  straight-line blend in between; the fixed one whenever the learned value is unusable."""
  b = bounded_factor(learned)
  if b is None:
    return fixed_factor
  w = min(max((float(v_ego) - BLEND_V[0]) / (BLEND_V[1] - BLEND_V[0]), 0.0), 1.0) if math.isfinite(v_ego) else 0.0
  return fixed_factor + w * (b - fixed_factor)


def apply_learned_factor(lac, learned, fixed_factor: float, v_ego: float) -> float:
  """Set the torque controller's factor for this cycle. Friction and offset are left as they are. Returns the factor
  in use."""
  if getattr(lac.extension, "_nnlc_enabled", False):
    factor = fixed_factor   # the neural-network path keeps the stock factor
  else:
    factor = factor_for(learned, fixed_factor, v_ego)
  if abs(factor - lac.torque_params.latAccelFactor) > SAME:
    lac.update_live_torque_params(factor, lac.torque_params.latAccelOffset, lac.torque_params.friction)
    lac.extension.update_limits()
  return factor
