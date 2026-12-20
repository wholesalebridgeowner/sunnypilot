"""RamPilot: the Ram 1500 pushes back on small lane-centring errors at half strength, and on larger ones at full strength.

Why. On 12/17/2026 Mark steered by hand from 8:35 to 8:48 with cruise on, and RamPilot steered on the same roads before
and after. His driving is the comfort target. The camera's request was not the problem: while he drove it asked for no
more than his own corrections. The truck's own reply to small errors was: side pushes of 0.3 m/s^2 or more came 11.6
times a minute on the highway with RamPilot against 8.1 with Mark, and pushes of 0.45 or more 5.1 against 1.4. The
steering sticks (the wheel stays still until the torque passes about a tenth of full, then jumps), so every small push
back breaks it loose, the truck overshoots a little, and the camera asks back the other way: the ping-pong Mark felt.
Since the winter tires (12/15) the truck turns about a tenth more for the same torque (learned factor 1.40-1.53 before,
1.56-1.68 after), which makes the same push back stronger still.

What it does. Only the proportional part of the torque controller is changed, and only for small errors:
  - below E0 (0.3 m/s^2 between the request and the truck's measured turn) it pushes back with K0 (half) of the stock
    strength; from E1 (0.8 m/s^2) on it is the stock strength; in between it grows in a straight line. A real drift,
    a gust, a bump that moves the truck, or a turn-in that the truck lags behind still gets the full push.
  - stock below BLEND_V[0] (about 40 mph), fully on from BLEND_V[1] (about 45 mph), in a straight line between. The
    replays cover 45 to 86 mph only.
The integrator, feed-forward, friction, the bend extra (rampilot_bend_strength.py) and the hand-off
(rampilot_handoff.py) are unchanged, so steady bends, banking and crosswind are held as before. Only the push back toward
the request gets smaller, so the output moves away from the request's correction by at most MAX_CHANGE (when that push
back was working against the feed-forward, the total torque can be that much larger). The controller's output limit,
windup guard and saturation warning, the torque limits, rate limits and Panda limits are unchanged. Driver override and
disengagement are untouched. Off with the neural-network lateral control, and for every other car.

Evidence (closed-loop replay on the truck model fitted to the 12/16-12/17 drives; private report
ram-advisor-private/rampilot/drive-2026-12-17-manual):
  - this file, 12/16-12/17 straight-road windows: highway side pushes >= 0.3 m/s^2 per minute 9.7 -> 8.1, >= 0.45:
    2.6 -> 2.3; 45-62 mph 16.2 -> 13.4 and 7.5 -> 3.1; bump episodes (four or more quick swings in a row after a road
    bump) 1 -> 0; lane position range over 20 s 0.18 -> 0.21 m highway, 0.26 -> 0.32 m at 45-62 mph (Mark's own: 0.31 m);
  - the same rule on a wider window set: steering request reversals per minute 17.8 -> 8.4; bump episodes 3 -> 0;
    a side gust moves the truck no further (0.48 m both), and it takes 8.8 s instead of 7.0 s to settle back;
  - checked with the truck stickier, looser, slower, 20 % weaker or stronger and a stronger camera: better or equal in
    all but three 45-62 mph cases (looser by 40 %, 20 % stronger, camera 30 % stronger), and 10 % stronger is still better
    than today's controller on that truck. Replays measure the model of the truck; the road decides.
"""
import math

from openpilot.selfdrive.controls.lib.rampilot_bend_strength import applies  # noqa: F401  (same car and controller)

K0 = 0.5                # share of the stock push back for small errors
E0 = 0.3                # m/s^2 of error up to which K0 holds
E1 = 0.8                # m/s^2 of error from which the stock push back holds
BLEND_V = (18.0, 20.0)  # m/s, about 40 and 45 mph
# Largest change of the controller's output, m/s^2 (a tenth of full torque at the fixed factor 2.0): the most that is
# taken off the push back is (1 - share) * error * (1 + low-speed factor / v^2), largest at an error of 0.4 m/s^2 and
# 20 m/s: 0.4 * 0.4 * 1.25 = 0.2.
MAX_CHANGE = 0.2


def p_scale(error_lat_accel: float, v_ego: float) -> float:
  """Share of the stock proportional term for this error (request minus measured turn, m/s^2) and speed; 1 = stock."""
  try:
    e = abs(float(error_lat_accel))
    v = float(v_ego)
  except (TypeError, ValueError):
    return 1.0
  if not (math.isfinite(e) and math.isfinite(v)):
    return 1.0
  speed_share = min(max((v - BLEND_V[0]) / (BLEND_V[1] - BLEND_V[0]), 0.0), 1.0)
  size_share = min(max((e - E0) / (E1 - E0), 0.0), 1.0)
  k = K0 + (1.0 - K0) * size_share
  return 1.0 - speed_share * (1.0 - k)
