"""RamPilot: how hard the Ram 1500 pushes back on small lane-centring errors: softer on the highway, in full at 45-55 mph.

Why. On 12/17/2026 Mark steered by hand from 8:35 to 8:48 with cruise on, and RamPilot steered on the same roads before
and after. His driving is the comfort target. The camera's request was not the problem: while he drove it asked for no
more than his own corrections. The truck's own reply to small errors was: side pushes of 0.3 m/s^2 or more came 11.6
times a minute on the highway with RamPilot against 8.1 with Mark, and pushes of 0.45 or more 5.1 against 1.4. The
steering sticks (the wheel stays still until the torque passes about a tenth of full, then jumps), so every small push
back breaks it loose, the truck overshoots a little, and the camera asks back the other way: the ping-pong Mark felt.
Since the winter tires (12/15) the truck turns about a tenth more for the same torque (learned factor 1.40-1.53 before,
1.56-1.68 after), which makes the same push back stronger still.

What it does. Only the proportional part of the torque controller is changed, and only for small errors:
  - below E0 (0.3 m/s^2 between the request and the truck's measured turn) it pushes back with K0 (70 %) of the stock
    strength; from E1 (0.8 m/s^2) on it is the stock strength; in between it grows in a straight line. A real drift,
    a gust, a bump that moves the truck, or a turn-in that the truck lags behind still gets the full push.
  - stock below BLEND_V[0] (about 40 mph); from BLEND_V[1] (about 45 mph) up to HIGH_V[0] (about 55 mph) small errors get
    K0_MID; from HIGH_V[1] (about 65 mph) on K0 (70 %); in a straight line between each. K0_MID is 1.28 because the whole
    push back is also multiplied by PUSH_SHARE 0.78 (rampilot_pose_feedback.py): together small errors get the full stock
    push there, and errors from E1 on 0.78 of it, as on 2346cfd.
    The replays cover 45 to 86 mph only.
The integrator, feed-forward, friction, the bend extra (rampilot_bend_strength.py) and the hand-off
(rampilot_handoff.py) are unchanged, so steady bends, banking and crosswind are held as before. Only the push back toward
the request changes, so the output moves by at most MAX_CHANGE. The controller's output limit,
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

Depth (12/21/2026 offline research, PR #65, not road-tested). The 12/21 full-detail logs showed the cost of K0 = 0.5 on
the road: on the same straight 1 km stretches, same direction, slow drift in the lane (0.06-0.24 Hz) was about 1.5x the
level of 99fe323, the last build without it: commute 7.03 (4fd26a0) vs 4.45 cm, larger on 22/22 stretches; drive home
4.16 (48cb508) vs 2.80 cm, 20/27. Quick swings on 12/21 were the smallest of any recorded drive. K0 = 0.7 sits between
those two road-tested settings (1.0 and 0.5). Replay on drives other than the two reserved for the final check
(46d, 462): slow drift -16 % at 62-86 mph (47/51 windows better) and -17 % at 45-62 mph (7/8); quick swings +8 and
+11 %; request jitter 0.75-1.5 Hz +17 and +15 % (higher in every tuning window); bend exits about 2 cm wider on the
tuning bends. Reserved drives, scored once after the value was frozen: slow drift better on 9/9, 8/10 and 3/3
windows, request jitter +15 to +21 %, bend exits no wider (0/5). Seven changed truck models (slower, much slower, double play, stickier,
looser, 20 % stronger or weaker): slow drift better on 44-49 of 51 windows each, request jitter +13 to +24 %.

Mid speed (12/22/2026 offline research, PR #65, not road-tested). On the commute, 30 s hands-off stretches by speed (lane
weave, slow band, cm, median): 45-50 mph 6.85 on 99fe323/ca30163 (n 32) vs 16.86 on 59f3892 (n 33); 50-55 mph 7.40 vs
14.40; 75-81 mph 3.48 vs 4.02. The driver reported the 12/22 morning as weaving in the lane. A first fix (0846846: stock
push back and no 0.78 share below about 55 mph) was held after peer review: request jitter about +40 %, and a fixed
delay model left its validity range from 400 ms on one 54 mph stretch. This step is smaller: 80 % instead of 70 % from
about 45 to 55 mph, the 0.78 share and the motion-sensor reading as on 59f3892, and 59f3892 from about 65 mph.
Closed-loop replay, 25 s clips (59f3892 -> this): 45-55 mph tuning drives (11 clips) slow drift 4.87 -> 4.55 cm, quick
swings 2.80 -> 2.94, request jitter 7.57 -> 8.17; drives held out, including the weaving one (7 clips) slow drift mean
6.09 -> 5.56 (better on 6/7), quick 2.37 -> 2.55, jitter 7.62 -> 8.06; 52-68 mph across the ramp (13) slow 4.37 -> 4.07,
quick 2.55 -> 2.55, jitter 7.68 -> 7.96; bends 57-80 mph (8) exit peak 31.6 -> 31.6 cm. With 150 ms more delay: held out
slow 7.96 -> 6.78, quick 2.97 -> 3.61; across the ramp slow 5.50 -> 6.03, quick 2.91 -> 3.86. No clip left the model's
validity bound at any setting up to 250 ms more delay. The replay understated the road's difference at 45-55 mph.

Full push at mid speed (12/29/2026 offline research, PR #65, not road-tested). 80 % of 0.78 left small errors with about
half of the Dec 7 strength at 45-60 mph (121-143 units per m/s^2 against 258), and the road showed no gain: lane weave at
40-62 mph 5-8 cm on the 12/16-12/18 builds, 10-11 on 59f3892, 7-11 on 2346cfd. This step gives small errors the full
stock push at 45-55 mph (K0_MID 1.28 x 0.78), easing to the highway setting by 65 mph as before. Replay of 45-62 mph
straights on six drives (2346cfd -> this): weave 7.1-8.2 -> 5.3-6.2 cm on five (-23 to -31 %) and 6.5 -> 5.9 on one
(-10 %); request jitter +15 to +25 % on all six; quick swings 1.0-2.2 -> 1.2-3.2. With 150 ms more delay than the fitted
truck quick swings reach 5.4 (2.8 on 2346cfd) at 45-50 mph. It must not go without rampilot_limit_unwind.py: on the
12/26 ramp the stronger push alone makes the swing a little wider.
"""
import math

from openpilot.selfdrive.controls.lib.rampilot_bend_strength import applies  # noqa: F401  (same car and controller)

K0 = 0.7                # share of the stock push back for small errors from about 65 mph (0.5 on the truck 12/18-12/21)
K0_MID = 1.28           # the same from about 45 to 55 mph; x PUSH_SHARE 0.78 = the full stock push (0.8 on 2346cfd)
E0 = 0.3                # m/s^2 of error up to which K0 holds
E1 = 0.8                # m/s^2 of error from which the stock push back holds
BLEND_V = (18.0, 20.0)  # m/s, about 40 and 45 mph: stock -> K0_MID
HIGH_V = (24.6, 29.0)   # m/s, about 55 and 65 mph: K0_MID -> K0
# Largest change of the controller's output, m/s^2 (about 6 % of full torque at the fixed factor 2.0), before PUSH_SHARE:
# |k - 1| * (1 - size share) * error * (1 + low-speed factor / v^2), largest at an error of 0.4 m/s^2, so |k - 1| * 0.32 *
# (1 + low-speed factor / v^2). At 20 m/s it is 0.28 * 0.32 * 1.25 = 0.112 (more push), at 29 m/s 0.3 * 0.32 * 1.036 =
# 0.0995 (less push).
MAX_CHANGE = 0.115


def p_scale(error_lat_accel: float, v_ego: float) -> float:
  """Share of the stock proportional term for this error (request minus measured turn, m/s^2) and speed; 1 = stock."""
  try:
    e = abs(float(error_lat_accel))
    v = float(v_ego)
  except (TypeError, ValueError):
    return 1.0
  if not (math.isfinite(e) and math.isfinite(v)):
    return 1.0
  low = min(max((v - BLEND_V[0]) / (BLEND_V[1] - BLEND_V[0]), 0.0), 1.0)
  high = min(max((v - HIGH_V[0]) / (HIGH_V[1] - HIGH_V[0]), 0.0), 1.0)
  k_small = 1.0 - low * (1.0 - K0_MID) - high * (K0_MID - K0)
  size_share = min(max((e - E0) / (E1 - E0), 0.0), 1.0)
  return k_small + (1.0 - k_small) * size_share
