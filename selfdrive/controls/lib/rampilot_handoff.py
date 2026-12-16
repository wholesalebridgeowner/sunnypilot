"""RamPilot: the Ram 1500's steering gives way when the driver steers against it, and comes back by itself afterwards.

Stock has no such step on this truck: its torque limits look at the steering motor, not at the driver, so the controller
keeps pulling toward its own path with whatever the path error asks for, up to full torque. Other brands in opendbc (GM,
Hyundai, Volkswagen, Subaru, Mazda, Rivian) reduce the torque in proportion to the driver's.

Separately for torque to the left and torque to the right:
  - the driver's hand torque against that side fades it: nothing up to PUSH_START, all of it at PUSH_FULL. The sensor value is
    followed with PUSH_TAU, so bumps do little (about half of the readings over the override threshold last under 0.1 s).
  - it does not come back against a steady push, however long it lasts, unless the plan shows a bend that way. What is left of
    a full fade then, besides the bend (below): FAR_KEPT of what the controller asks for, once the truck is FAR_M or more
    from the lane's centre on the side the driver pushes to, so that it can take over sooner after he lets go. It takes up
    to ASIDE_S to count. Not in a lane change, and not without two clear lines a lane apart.
  - when he eases off it comes back over RETURN_S, also under a hand that just rests on the wheel. The further the truck is
    from the path or the lane's centre and the freer the wheel, the faster: with BIG_ERROR or FAR_M and no hand torque over
    RETURN_FAST_S.
Torque in the direction the driver steers is never touched.

"All of it" stops at the torque for the bend: the larger of what the truck's present bend and the road's bend take, each with
its share of rampilot_bend_strength's extra. The road's bend is the larger of rampilot_bend_strength's slowly followed
request and the bend of the planned path AHEAD_T seconds ahead, so a bend that is just beginning counts. While torque is held
back the first of the two grows only as far as the plan does, and slowly, because after a few seconds it would take the pull
back to the lane for a bend. A lane change shows up in both only in part. Without that floor, a hard push toward the outside
of a bend took the truck far out of the lane in simulation. It is still further out than with stock, which resists the push
more (numbers in RAMPILOT.md).

It only ever makes the torque smaller: the result has the controller's sign and at most its size. It runs before the
torque, rate and Panda limits, which are unchanged (they let the torque follow at 6 units per step, full torque in about
1.2 s), and leaves the steering-active bit alone (the steering motor faults when that bit comes back too soon). What counts
as a driver override (steeringPressed), the disengagement rules and driver monitoring are unchanged. While it holds torque
back the integrator is frozen (latcontrol_torque.py), as stock does during an override, so nothing builds up to be released
afterwards.

A hand reading over HOLD that does not change at all for STUCK_S counts as no hand: a real one never stands still (longest
0.34 s in 2.5 hours of logs), and a sensor frozen on one value must not take the steering away. A wrong but moving reading is
not recognised.

While steering is off it follows the hand at once in both directions: steering that turns on with a hand against it starts
faded, with quiet hands it starts at full strength. Off with the neural-network lateral control (that path has its own
integrator, which would keep running), and for every other car.
"""
import math

from openpilot.selfdrive.controls.lib.rampilot_bend_strength import applies, same_side  # noqa: F401  (applies: Ram 1500, torque controller)

DT_CTRL = 0.01       # controlsd runs at 100 Hz
PUSH_START = 100.0   # steering column torque, sensor units; steeringPressed is 120 (STEER_THRESHOLD)
PUSH_FULL = 200.0
PUSH_TAU = 0.1       # s
HOLD = 50.0
STUCK_S = 1.0        # s
NEAR_M = 0.3         # m between the truck and the lane's centre
FAR_M = 0.6          # 2 ft
FAR_KEPT = 0.35      # of the torque against the driver, when he pushes the truck further than FAR_M from the lane's centre
ASIDE_S = 1.0        # s, the fastest the distance takes full effect or loses it: lane lines come and go
LINE_PROB = 0.5      # both lane lines at least this certain, else the distance is unknown
LANE_M = (2.5, 4.5)  # a lane's width; at an exit the far line is another lane's
FADE_S = 0.2         # s from full strength to none, at the fastest
RETURN_S = 1.5       # s from none to full strength
RETURN_FAST_S = 0.3  # s
CALM_ERROR = 0.2     # m/s^2 between the requested and the actual lateral acceleration
BIG_ERROR = 0.8
AHEAD = (14, 19)     # points of the driving model's path: 1.9 and 3.5 s ahead
ROAD_RATE = 1.0      # m/s^3, the fastest the road's bend grows while torque is held back: one odd plan must not stick
AHEAD_T = tuple(10.0 * (i / 32) ** 2 for i in AHEAD)
LEFT, RIGHT = 1.0, -1.0


def unit(x: float, lo: float, hi: float) -> float:
  """0 at or below lo, 1 at or above hi, a straight line in between."""
  return min(max((x - lo) / (hi - lo), 0.0), 1.0)


def bend_ahead(yaws, v_ego: float) -> float:
  """Lateral acceleration of the planned path AHEAD_T seconds ahead, right positive like the request. yaws: the model's
  planned heading (modelV2.orientation.z). 0 without a plan."""
  return (yaws[AHEAD[1]] - yaws[AHEAD[0]]) / (AHEAD_T[1] - AHEAD_T[0]) * v_ego if len(yaws) > AHEAD[1] else 0.0


def lane_offset(model) -> float:
  """How far the lane's centre is to the right of the truck, m (modelV2). 0 when the lane lines are not clear or
  do not make a lane."""
  lines, probs = model.laneLines, model.laneLineProbs
  if len(lines) < 3 or len(probs) < 3 or min(probs[1], probs[2]) < LINE_PROB or not len(lines[1].y) or not len(lines[2].y):
    return 0.0
  left, right = lines[1].y[0], lines[2].y[0]
  return (left + right) / 2.0 if LANE_M[0] <= right - left <= LANE_M[1] else 0.0


class Handoff:
  def __init__(self):
    self.hand = 0.0
    self.faded = {LEFT: 0.0, RIGHT: 0.0}  # 0 = full strength, 1 = none above the floor
    self.aside = 0.0  # 0 = near the lane's centre, 1 = FAR_M or more to its left, -1 to its right
    self.road = 0.0  # the road's bend, m/s^2, right positive
    self.holding_back = False
    self.last_reading = 0.0
    self.same_reading = 0.0  # s

  def update(self, active: bool, steering_torque: float, torque: float, now: float, road: float, path_error: float,
             ahead: float = 0.0, offset: float = 0.0) -> float:
    """The torque to ask for; torques are left positive. steering_torque: the driver's, sensor units. torque: the
    controller's. now, road, ahead: the torque for the truck's present bend, the road's bend and the bend ahead.
    path_error: requested minus actual lateral acceleration. offset: lane_offset()."""
    if not all(math.isfinite(x) for x in (steering_torque, torque, now, road, path_error, ahead, offset)):
      self.holding_back = False
      return torque
    self.same_reading = self.same_reading + DT_CTRL if steering_torque == self.last_reading and abs(steering_torque) > HOLD else 0.0
    self.last_reading = steering_torque
    if self.same_reading > STUCK_S:
      steering_torque = 0.0
    self.hand += DT_CTRL / (PUSH_TAU + DT_CTRL) * (steering_torque - self.hand)
    aside = math.copysign(unit(abs(offset), NEAR_M, FAR_M), offset)
    self.aside += min(max(aside - self.aside, -DT_CTRL / ASIDE_S), DT_CTRL / ASIDE_S)
    hurry = max(unit(abs(path_error), CALM_ERROR, BIG_ERROR), abs(self.aside))

    for side in (LEFT, RIGHT):
      push = max(-side * self.hand, 0.0)
      target = unit(push, PUSH_START, PUSH_FULL)
      if not active:
        self.faded[side] = target
      elif target > self.faded[side]:
        self.faded[side] = min(self.faded[side] + DT_CTRL / FADE_S, target)
      else:
        rush = hurry * max(1.0 - push / HOLD, 0.0)  # only with a free wheel
        self.faded[side] = max(self.faded[side] - DT_CTRL / (RETURN_S + rush * (RETURN_FAST_S - RETURN_S)), target)

    side = LEFT if torque > 0.0 else RIGHT
    size = abs(torque)
    spare = size - max(side * now, side * road, side * ahead, 0.0)  # above what the bend takes
    beyond = max(-side * self.aside, 0.0)  # on the side the driver pushes to
    held_back = self.faded[side] * (1.0 - FAR_KEPT * beyond) * spare if active else 0.0
    self.holding_back = held_back > 0.0
    return side * (size - held_back) if self.holding_back else torque

  def apply(self, active: bool, steering_torque: float, steer: float, lac_log, roll_accel: float, slow_bend: float, bend_ahead: float,
            extra: float, factor: float, offset: float) -> float:
    """update() for controlsd. steer: as the torque controller returned it, left positive. lac_log: its log entry, whose
    lateral accelerations and integrator are right positive, like roll_accel (the road's banking, roll * g), slow_bend
    (BendStrength.slow), bend_ahead and extra (what rampilot_bend_strength adds in a bend). factor: lateral acceleration
    per full torque."""
    request = lac_log.desiredLateralAccel
    slow = same_side(slow_bend, request)
    if max(self.faded.values()) > 0.0:
      # part of the request is the way back to the lane by now: a bend only as far as it was one before or is planned
      before = abs(same_side(slow, self.road))
      self.road = math.copysign(min(max(before, abs(same_side(slow, bend_ahead))), before + ROAD_RATE * DT_CTRL), slow)
    else:
      self.road = slow

    def torque_for(bend):
      share = min(max(bend / slow, 0.0), 1.0) if slow else 0.0  # of the extra, which is for all of slow
      return -(bend - roll_accel + lac_log.i + share * extra) / factor
    now, road, ahead = (torque_for(bend) for bend in (lac_log.actualLateralAccel, self.road, bend_ahead))
    return self.update(active, steering_torque, steer, now, road, request - lac_log.actualLateralAccel, ahead, offset)
