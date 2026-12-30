# Ramp swing fix and mid-speed push, 12/29/2026 (offline, not road-tested)

**Shelved, see section 6. The commits in the table below have a defect; the current ones are in section 5.**

Branch `research/claude-rampfix-65`, on top of 2346cfd65, two separate commits so each can be judged and installed alone:

| Commit | What |
|---|---|
| 9fef3c8cd | `rampilot_limit_unwind.py`: the final request lets go in time at the steering limit |
| 0330014f7 | small-error push at 45-55 mph from 0.62 to 1.0 of stock (K0_MID 0.8 -> 1.28, x PUSH_SHARE 0.78) |

Torque, step and Panda limits, warnings, monitoring, override and disengagement are untouched by both.

## 1. The rule (9fef3c8cd)

Capping the request does nothing: the sent torque already moves as fast as it may. It has to turn round earlier.

1. Look ahead: hold the request to what can still be unwound, at 1.1 x the step limit, to what the model's path needs
   0.6-1.4 s ahead (push back taken to fade over 0.6 s).
2. Turn round: sent torque stops climbing after a request that falls faster than 0.7 of full torque per s and reaches the
   sent torque within 0.6 s.

It only ever makes the request smaller, never past zero. Off below 40 mph (full from 45), in lane changes, with NNLC, on
late or bad modelV2.

### Dec 26 ramp exit, closed loop

The loop (truck, sticky steering, controller, step limit, camera reaction, a simple ramp) runs free from 1.5 s before the
exit; nothing recorded is fed back except speed and bank. Six independent fits: R2 accel 0.97-0.98, sent 0.99, request
0.95-0.96, lane offset 0.94. Then eleven versions (delay +50/+100 ms, truck +-20 %, camera reaction +-25 %, more stick,
combinations, camera 100 ms later). Shipping files loaded as they are. Lane line = 55 cm from centre.

| | widest median / worst | still swinging after 7 s, median / worst | full-effort reversals |
|---|---|---|---|
| 2346cfd | 131 / 227 cm | 122 / 313 cm | 0-3 |
| rule only (9fef3c8cd) | 54 / 73 | 10 / 21 | 0 |
| rule + push (0330014f7) | 55 / 71 | 8 / 89 | 0 |
| rule + push, path sees 70 % of the bend's change | 57 / 98 | 18 / 66 | 0-2 |
| rule + push, path sees 130 % | 92 / 114 | 13 / 50 | 0 |
| push without the rule | 135 / 232 | 137 / 309 | 0-4 |

Each part of the swing on its own, as Codex asked in #189 (fitted case, furthest left / right of centre in cm, + = right;
`results/dec26_phases_and_approach.txt` has all versions). The simulated start is the recorded state at -1.5 s: torque already
at the cap for about 2.5 s and the truck turning 0.5 m/s^2 less than asked.

| Seconds from the exit | recorded | 2346cfd | rule only | rule + push |
|---|---|---|---|---|
| 0 to 1.6, first run right | -42 / 54 | -27 / 43 | 40 / 58 | 40 / 57 |
| 1.6 to 4.0, swing left | -88 / 21 | -100 / 9 | 19 / 48 | 28 / 49 |
| 4.0 to 6.5, swing back right | 18 / 85 | 10 / 105 | 15 / 21 | 15 / 28 |
| 6.5 to 9.5 | -30 / 43 | -46 / 45 | 2 / 15 | 4 / 15 |

The first run to the right is not improved: 58 against 43 cm simulated and 54 recorded. What goes away is everything after it.
On the recorded approach the rule takes nothing off during the seconds at the cap (-4.5 to -0.5 s); it first acts at the exit.

### Limits of this result

- One recorded swing above 45 mph. The eleven versions are variations of that one event, not independent evidence.
- It still runs to about the lane line (57 cm in the fitted case), to the outside of the exit. In the version that does not
  swing today (truck 20 % stronger) the rule makes it wider, 26 -> 36 cm, and 100 cm if the path overstates the change by 30 %.
- Dec 18 (462, 34 mph): below the speed range, so unchanged. Simulated without the speed gate, the first left excursion up
  to the driver's hand is the same with and without the rule (-88 vs -89 cm): it comes from too little steering in the
  bend, not from the reversal. Codex #189 also shows the lane reference there is unreliable (lane width 3.1-5.4 m,
  confidence .13), so those offsets are not ground truth. What follows the driver's hand is not validated and not claimed.
- Dec 27 (483, 62-67 mph), negative control: the rule does nothing in the event. It is not a fix for running wide at the cap.
- Driver interaction: the rule sits after the hand-off and only takes torque away. There is no closed-loop model of the
  driver's hand here. A first version held the torque back for 1.3 s at 81 mph right after the driver let go in a bend (458,
  12/16 17:52:27); the 0.6 s condition was added for that and has its own test.

### Whole drives, open loop (logged controller terms, sent torque and the camera's own paths)

Twelve drives, 259 min above 40 mph: more than 10 units taken off for 0.002-0.17 % of the time
(`results/rule_on_whole_drives.txt`).

## 2. The push (0330014f7)

45-62 mph straights, 2346cfd -> this, median per drive:

| Drive (clips) | weave cm | quick | jitter |
|---|---|---|---|
| 472 (3) | 7.13 -> 5.51 | 1.71 -> 2.35 | 8.1 -> 10.1 |
| 475 (7) | 8.07 -> 6.21 | 1.02 -> 1.15 | 7.2 -> 8.3 |
| 47a (3) | 8.21 -> 5.93 | 2.19 -> 1.99 | 8.8 -> 10.8 |
| 480 (3) | 7.75 -> 5.37 | 1.30 -> 1.34 | 5.8 -> 6.9 |
| 486 (2) | 7.18 -> 5.28 | 1.27 -> 1.55 | 7.8 -> 9.8 |
| 473 (5) | 6.54 -> 5.89 | 2.23 -> 3.24 | 8.1 -> 9.5 |

Bends, 14 clips at 45-62 mph: median exit peak 25.5 -> 25.9, 34.0 -> 33.8, 21.8 -> 20.4 cm; six of 14 wider by more than 0.5 cm, at
most 3.8 cm. With 150 ms more delay than the fitted truck quick motion reaches 5.4 on 472 (2.8 on 2346cfd) and with 250 ms
4.8-5.8 on three drives (2.6-4.1).

Codex's native-timestamp replay disagrees on this part: for 0846846, the closest earlier setting, slow drift was worse in
13 and quick motion in 21 of 23 pairs. That is open. The rule does not depend on it.

## Tests

21 files on Linux: 2346cfd65 785 passed, 9fef3c8cd 832, 0330014f7 834, none failed (`results/tests_*.txt`).

Scripts expect the 100 Hz extracts and camera plans of the drives next to them; those are not published.

## 3. After Codex's review (#191), same day

**Defect, confirmed and fixed.** With modelV2 late or bad only the look-ahead stopped; the turn-round part still took torque off
a falling request (Codex's example: -0.38 instead of -0.71). The statement above that the rule is off without a good path was
wrong for 9fef3c8cd and 0330014f7. Now a missing, short or non-finite path, or a late carOutput, passes the request through and
the rule starts afresh. Codex's example is a test.

| Branch | Commit | What | Tests |
|---|---|---|---|
| `research/claude-ramprule-65` | 9ccb4f1d5 | the rule alone, fixed | 839 passed |
| `research/claude-rampfix-65` | dd3b51c15 | rule + push, fixed | 841 passed |

**Longer delays** (`delay480.py`; peak per phase 0-1.6 / 1.6-4 / 4-6.5 / 6.5-9.5 s, cm). Codex's numbers reproduce; 2346cfd at
the same delays is added here. Beyond the fitted delay these are stress cases, not predictions.

| Total delay | 2346cfd | rule only |
|---|---|---|
| 230 ms (fitted) | 43 / 100 / 105 / 46 | 58 / 48 / 21 / 15 |
| 450 ms | 48 / 210 / 266 / 275 | 47 / 70 / 71 / 66 |
| 550 ms | 55 / 269 / 303 / 380 | 46 / 122 / 199 / 157 |
| 650 ms | 60 / 331 / 318 / 518 | 45 / 83 / 351 / 339 |

**Is the path 30 % wrong in practice?** (`pathcheck.py`, 12 drives, bends over 1 m/s^2 whose path says at least 0.4 less soon.)
The change that then came was 1.00-1.02 of the predicted one at the median, and 0.44-1.42 from the 10th to the 90th percentile at 1-1.4 s
ahead. In 15-22 % of these plans the path overstated the change by more than 30 %. So early release on a wrong path is a real
cost, not a corner case.

**The push.** Codex, native timestamps, 59 completed pairs: slow drift -11 % median (worse in 21), quick motion +23 %, request jitter
+34 %. Both models now agree on the direction and on the cost; the gain is 11 % there and 10-31 % here. That does not support
installing it. It stays research.

## 4. After Codex's second review (#193)

Two more gaps, both confirmed and closed. An infinite speed in the path became a finite curvature and passed the check; and the
stream health checks alone let a path up to 0.5 s old through. Now every rate and speed used is checked before the division
(finite, speed forward), and the rule is off when the last modelV2 is older than 0.15 s or the last carOutput older than 0.05 s.
In 593,125 logged gaps between model paths the median is 50 ms, 99.99 % are under 63 ms, the longest is 135 ms.

| Branch | Commit | What | Tests |
|---|---|---|---|
| `research/claude-ramprule-65` | d6f23c11e | the rule alone | 882 passed |
| `research/claude-rampfix-65` | e5018f371 | rule + push (research only) | 884 passed |

The Dec 26 result and the twelve whole-drive replays are identical to 9ccb4f1d5's. Codex also held the simulated path for five
control ticks (20 Hz, as on the truck): same picture, first run 54-55 against 43-44 cm, then 42-43 against 108-115.

## 5. After Codex's third review (#195): real moments instead of one fitted event

**Age by the clock.** The age of the path and of the sent torque was counted in control cycles, so slow cycles and late messages looked
fresh. It is now the time since the message was sent (logMonoTime against the same clock); missing or future times are bad.

**Every real moment the rule would act** (`exits.py`, twelve drives, 259 min above 40 mph; `results/real_moments.txt`). The recorded
final request is replayed with and without the rule through the real step limit, and the difference goes through the fitted truck
for 2 s, without any correction by the controller or the camera.

- First version: one bad case. 12/16 17:52:27, 81 mph, the driver lets go in a bend: the rule held back torque the truck still needed
  (133 cm in this replay, over the line). The earlier 0.6 s condition did not cover it.
- Fix: the rule is off until the truck has steered on its own for 2 s (hand on the wheel, hand-off holding back, just switched
  on, lane change).
- Final rule: 76 moments, 4 of them in the Dec 26 swing. The other 72: 0.2 cm farther out at the median, 90 % under 6.8, most 12.7 cm;
  with a truck 20 % stronger 0.2 / 8.1 / 15.3. None goes over a lane line because of the rule.
- Inside the recorded Dec 26 swing one moment (18:26:38) comes out 106 cm farther left, 28 cm inside to 28 cm outside the line. The
  recorded request belongs to the swing the rule is there to prevent, so this replay cannot say what would have happened, but it
  does show that acting in the middle of a large swing is not harmless in itself.

| Branch | Commit | What | Tests |
|---|---|---|---|
| `research/claude-ramprule-65` | f5c006e2d | the rule alone | 896 passed |
| `research/claude-rampfix-65` | 9d4ba5d44 | rule + push (research only) | 898 passed |

Still open from Codex's list: held-out exits as a closed loop, independent lane-edge checks, and the ~10 cm error of the simulated
first run.

## 6. After Codex's fourth review (#197): numbers of section 5 corrected, and shelved

- **Replay corrected.** Section 5 stepped only through rows with steering on and knew the driver's hand only from `steeringPressed`.
  Now it runs every control cycle, resets when steering is off, treats a push on the wheel (the hand-off's 100 units) and the 1.5 s after it as the
  hand-off holding back, and uses the 0.15 s path limit. 55 moments instead of 76, 3 of them in the Dec 26 swing. The other 52: 0.2 cm farther out
  at the median, 90 % under 5.5, most 11.9 cm (14.3 with a 20 % stronger truck), none over a lane line because of the rule. Not covered:
  the age of the torque sent and the raw speeds of the path, which the extracts do not hold.
- **Switching on in the middle of the swing** (`reentry480.py`, whole event as a closed loop, six fits, six versions, switch-on every 0.5 s from
  -1.5 to 7 s). Switched on after the exit has begun, the rule no longer makes the swing smaller, but it does not make it larger either: median within 5 cm
  of the run without it, and the swing dies out sooner. Exception: the truck that would not have swung (20 % stronger), 17 -> 29 cm.
  Codex's paired replay of 18:26:38 with the recorded requests gives 51-79 cm farther left for the same kind of re-entry. The two
  methods answer different questions and that is not settled.
- **Known and left:** the 2 s are counted in control cycles (200 at 9 ms are 1.8 s).

**Status: shelved, not for the truck.** The benefit rests on one event; three review rounds and one own check each found something; and the driver steers
ramps by hand for now, which leaves little for it to do. It gets another look when there are more ramp exits at the limit to test on.
