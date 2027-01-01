# Weave at 40-62 mph: look further ahead, push softer (12/30/2026, offline)

Code: branch `research/claude-lookahead-65` (`rampilot_look_ahead.py`, on top of the truck build 2346cfd). Not installed.

> **Read section 7 first.** The -33 % in section 4 holds only for clean, straight pieces. On every eligible stretch it is
> -19 %. Section 10 is the most useful finding. Section 1's delay figure is withdrawn (section 9).

## 1. Where the weave comes from
Recorded drives, 40-62 mph. Almost all of the slow weave is the steering, not the camera's request (59f3892, all pieces:
12.2 cm, steering part 10.2). The truck delivers 67-78 % of the slow request, 1.0-1.2 s late (12/7 at 62+ mph: 88 %,
0.18 s). The lag includes some closed-loop bias. The steering sticks: with stick the truck model was closer than a linear
one on 112 of 121 unseen pieces (slow band explained 87 against 73 %).

## 2. What failed first
A push against the stick, driven by the request: weave -33 to -45 %, but quick motion +15 to +34 % and jitter +18 to
+58 %. Look-ahead alone: weave -39 %, jitter +14 %. Softer push alone: jitter -15 %, weave +15 %. Only the pair helps both.

## 3. The candidate
Add clip(request 0.9 s ahead - request 0.45 s ahead, +-0.05 m/s^2) to the request; while it is on, small errors get 50 %
of the stock push instead of 80 %. Straight road only (fades out from 0.15 to 0.35 m/s^2 of request), full from about 45
to 62 mph, nothing from 65, in lane changes, with hands on, or with a stale path.

## 4. Closed loop with the branch's own code, against 2346cfd
| set | slow weave | quick .25-.7 Hz | jitter .75-1.5 Hz | largest swing |
|---|---|---|---|---|
| 8 drives not used for tuning, 22 pieces | -33 % (20/22) | -9 % | -1 % | -14 % |
| their bends, 10 | -10 % (8/10) | -2 % | 0 % | -3 % |
| 4 tuning drives, 12 | -31 % (12/12) | -13 % | -5 % | -15 % |
| 57-70 mph, 16 | -21 % (none worse) | -11 % | +4 % | -8 % |
| faint lane lines, 44 | -9 % by the lane reading (37/44), -25 % by the truck's own turning (44/44) | -9 % | -6 % | -2 % |

Nine changed models on the 8 drives (100 and 150 ms slower, 20 % stronger and weaker, stick x1.5 and x0.5, play x2, camera
25 % keener or duller): slow -25 to -34 %, jitter -2 to +3 %.

## 5. What can make it wrong
- **It rests on the camera reacting further ahead as measured.** The fit is a correlation on recorded drives. With none of
  the extra reaction the weave gets worse (+21 %); it breaks even at about a quarter of it. On clear lines every one of 12
  drives had at least 0.7 of it. On faint lines the same fit finds only about 0.3; noise in the lane reading pulls that
  number down, and I cannot separate the two. There the gain is between -7 and -25 %.
- **The bends were scored twice.** The first version had no bend fade; on the held-back bends it cut up to 19 cm further
  inside. The fade was then chosen on the tuning drives' bends. The bend row is therefore not a blind result. Remaining: up
  to 7 cm further inside and 5 cm outside; with a 20 % stronger truck up to 18 cm inside on one bend.
- The camera's reaction used for scoring the 8 drives was fitted on those 8 drives, the tuning one on all 12.
- One truck model family. A model without stick will score this differently.
- The learned steering delay reads the shifted request (at most 0.05 m/s^2).

## 6. Faults found and fixed (016011135, 3430be24c)
- Own tests: the lane-change step starts from the last request. With the shift in it, the shift added up cycle by cycle
  after a lane change, to 0.27 m/s^2.
- Codex review of 7460aaf1b: a path with an infinite, zero or negative speed gave a finite shift (now unusable), and at
  the start of a lane change the shift could move at 5 m/s^3 against that step's limit of 0.75.
- Codex review of 016011135: on the last limited cycle after a lane change the request could move at 2.60 against 2.50 m/s^3.
Now nothing is added from the first cycle of a lane change until the lane-change step is done. 916 tests pass on
3430be24c. The straight-road scores are unchanged.

## 7. Codex's score, and why mine was higher
Codex (#227): -13.8 % with its clear-line reaction, -8.4 % with its faint-line one. I first blamed the stick in my truck
model. **That was wrong.** Codex's model has stick as well, and my "no stick" case was a truck that no longer replayed the
recordings. Four trucks set up again so that each does replay them (one with stick, a slow one without, two quick ones with
0.22 and 0.45 s delay) give -24 to -33 % on my clean pieces. The stretches make the difference:
- On six of Codex's own stretches (462, 46f) my loop gives a median of -9 %.
- **Every** 25 s stretch at 45-62 mph of the 8 held-back drives with steering on, hands off and no lane change, not picked
  by lane lines, straightness or bends:

| stretches | n | slow weave by the lane reading | by the truck's own turning |
|---|---|---|---|
| all | 52 | -19 % (90 % range -24 to -13), median stretch -8 % | -23 % |
| clear lines, straight | 19 | -35 % | -36 % |
| clear lines, some bend | 7 | -13 % | -4 % |
| faint lines | 26 | -6 % (90 % range -11 to +1) | -17 % |

The slow and the 0.45 s truck give -20 and -17 % on all 52. Quick motion -8 %, jitter -3 %. The largest swing grew by more
than 5 cm on 6 of 52, at most 11.7 cm. These drives had been scored before, but no setting was changed after that.
**Use -19 % overall and -6 % on faint lines, not -33 %.**

## 8. Second tuning round: looking further ahead, rejected
Tuning drives only, every eligible stretch (41). 1.25 s ahead, cap 0.10, push 40 % gives -36 % against -26 % for the branch
setting, with no added jitter. It does not hold up: with 27 % of the fitted camera reaction it is -3 % (branch -14 %), with
none +24 % and quick motion +48 % (branch 0 and +2 %). Its largest swing grew by up to 32 cm (branch 18), and it cuts bends
up to 19 cm further inside (branch 13). The branch setting stays. The held-back drives were not used for this.

## 9. Does the steering stick? Two independent tests, no firm answer
- **Mine** (run before reading Codex's; `rev.py`, `lagstat.py`): a torque-reversal test, 34 pieces, 281 reversals. After slow
  reversals the truck answers 0.66 s later than after quick ones (90 % range 0.56 to 0.83). Simulated trucks through the same
  test give +0.28 and +0.37 s without stick, +0.33 and +0.44 s with it. The recording lies outside both, on the side of stick,
  but the test cannot tell my two simulated trucks apart, so it proves nothing about the size.
- **"1.0-1.2 s late" in section 1 is withdrawn as a property of the truck.** The same statistic gives 0.97 to 1.08 s on
  simulated trucks whose own delay is 0.22 s, 0.45 s, slow or sticky (recorded 1.06 s): the closed loop makes it.
- **Codex** (#231; 45-55 mph, four drives, each scored on a fit of the other three): adding play lowers the error of the
  predicted yaw change over 1 s by 3.5 % (2.7, 1.5, 3.3, 6.7 % by drive). Modest evidence, no unique width.
Together: some dependence on history, too little to size it. The score in section 7 hardly depends on it.

## 10. On the road: more weave at 44-56 mph since Dec 19 (corrected after Codex #237)
> **Three corrections to the table and text below.** Checked again with `match4.py`: four reference drives, 500 and 650 m, closest speed
> within 2 mph, whole drives resampled (`match4_sum.txt`).
> 1. **The speed range is 44-56 mph, not 42-62.** Stretches under 20 s are dropped, which caps 500 m at 56 mph. There is no matched pair at 56-62.
> 2. **The order by push strength does not hold.** At matched speed 2346cfd against 59f3892 is x0.86 to x0.94 by lane reading and x0.94 to x1.07
>    by gyro, on 3 to 7 stretches. 2346cfd against the Dec 16-18 builds is x1.08 to x1.66 by lane, x0.93 to x1.39 by gyro, on 4 to 8.
> 3. **Quick motion is not unchanged.** The builds since Dec 19 have less of it: x0.58 to x0.97.
>
> What holds in all four versions: the builds since Dec 19 weave more than the Dec 16-18 ones, x1.56 to x1.86 by lane, x1.40 to x1.94 by
> gyro, worse on 11 of 14 to 23 of 23. Which change did it stays open.

Same 500 m of the same road, same direction, hands off, straight; each build against the Dec 16-18 builds (ca30163, 99fe323).
Small-error push = small-error share x general share, 1.0 on the Dec 16-18 builds.

| build | small-error push | stretches | weave, lane reading | weave, gyro only | quick, gyro |
|---|---|---|---|---|---|
| 4fd26a0 | 0.39 | 7 | x2.55 (2.13 to 3.27) | x2.36 | x0.99 |
| 59f3892 | 0.55 | 26 | x1.76 (1.58 to 1.96) | x1.77 | x0.97 |
| 2346cfd | 0.62 | 12 | x1.46 (1.23 to 1.70) | x1.40 (1.29 to 1.53) | x0.97 (0.65 to 1.41) |
| all three | | 29 | x1.74 (1.54 to 1.94) | x1.76, worse on 28 | x0.88 (0.69 to 1.10) |

Every later drive is worse than the earlier ones. (An argument from the order of the push stood here; withdrawn, see above.)
**Limits.** Few drives (5 before, 7 after), 90 % ranges are over stretches, not drives. The motion sensor came in with 4fd26a0 as
well, so push and sensor are not separated. 48cb508 (0.5, wheel reading) does not fit neatly: x0.95 by lane, x1.31 by gyro, only 4
stretches. A control below 40 mph, where all builds steer the same, failed for lack of data. 4fd26a0 was 4 mph slower.

## 11. The simulator does not reproduce that
- My main simulated truck (stick plus 0.10 of play in the wheel reading) gives 2.5 times the recorded quick motion (15.5 against 6.2) with
  the Dec 16-18 steering on a Dec 16-18 drive (458), and 14.9 against 6.0 on 462. **It is not the play alone:** a truck without stick and with
  the same play gives 6.8 and 6.1. Codex's open-loop replay (#239) finds no single play that fits both drives: at 0.10 the simulated wheel motion
  is 1.35 times the recorded one on 458 and 0.70 on 462. The play is therefore unknown, and no simulator here can clear steering by the
  wheel reading alone. Earlier statements that the motion sensor is needed at 45-62 mph rest on it.
- On four trucks that do replay the drives, the Dec 16-18 steering against 2346cfd: weave -11 to -25 % on the tuning drives but +6,
  -1 and -18 % on the held-back ones; jitter -16 to -26 %; quick +28 to +59 %. The road shows a larger weave gap; its quick motion agrees in direction.
- Look-ahead with the wheel reading on straight road looked good on the tuning drives (weave -29 to -33 %, jitter -16 to -29 %).
  On the held-back ones the weave gain is -7, -17 and -20 %, on faint lines -3 to -10 %. **Rejected.**
Three tuning rounds now looked better on the tuning drives than elsewhere. The road comparison is the stronger evidence.

Correction to section 4: "largest swing -2 %" on faint lines is a typical value. On single 25 s pieces the largest swing
grew by up to 15 cm there (worse on 24 of 44), and up to 9 cm on the 8 held-back drives (worse on 6 of 22).

## 12. The Dec 16-18 steering back on straight road at 45-55 mph (branch research/claude-dec16mid-65, 575bca154; offline, not road-tested)
**What it is.** One share scales 2346cfd's three changes (softer push on small errors, 0.78 push share, motion-sensor reading). 0 = none of them,
the Dec 16-18 steering; 1 = 2346cfd to the last bit. The share is 0 on straight road up to about 55 mph and 1 from about 65 mph and in bends
(request or turn over 0.7 m/s^2, 0 under 0.35, held 1 s). No limit, monitoring or override change. 835 steering tests pass, 50 of them new.

**Why the bend part.** A first version went by speed alone. On the 12/26 ramp (47 mph) it took the simulated truck 14-24 cm farther out than
2346cfd. With the bend part the ramp result is the same as 2346cfd's. The bend limits were chosen with that one ramp in view.

**Push and sensor separately** (dec16_push_and_sensor_separately.txt): the full push lowers the weave and raises jitter; the wheel reading lowers
jitter and raises quick motion. Together, held-back drives, 45-55 mph, 42 stretches, against 2346cfd:

| simulated truck | weave | quick back-and-forth | jitter | worst extra swing |
|---|---|---|---|---|
| quick22 | -17 % | +45 % | -22 % | +15 cm |
| quick45-w03 | -11 % | +20 % | -17 % | +11 cm |
| lin-w03 | -1 % | +35 % | -22 % | +14 cm |
| now-w03 | +7 % | +25 % | -18 % | +15 cm |

200 ms slower steering: weave -10, +7, -8 % and quick +34, +40, +64 % (no quick22 run).
**Against it.** Stretches where the 0.25-0.9 Hz motion is over 2.5 times stronger at the end than at the start, 105 stretches, today's build against
this one: 5/5, 7/5, 7/6, 8/10 as fitted; 7/5, 8/12, 9/14 at +200 ms. As fitted, 3, 1, 1 and 2 stretches are
new; the others also grow today. By the rule "reject any growing oscillation" it does not pass, clearest on the two slow trucks at
+200 ms. Largest torque on the added ones 0.74 of the limit.
**Crossings, lane change, release.** Speed swept through the blend at 1 and 2.5 m/s^2 over and over: average quick motion,
swing and jitter never exceed the worse of steady 55 and steady 65 mph, at 0, 200 and 300 ms more delay (quick45-w03 and now-w03).
A made-up 6 s lane change (quick45-w03 only): same jerk and torque, off plan by 1-10 cm less on average; the single worst stretch after a change is worse at +200 ms in one direction (627 against 535 cm,
where both are unusable). Release 0.5 m off centre: no overshoot, 0.3-0.8 cm more left after 8-12 s.
**Not covered.** 62-65 mph (no held-back stretches), and the play in the wheel reading (section 11), so none of this clears it. The simulators see a small
weave gain at best; the road comparison in section 10 is the reason to consider it, and it cannot say which of the three changes did it.

**450 and 650 ms total delay with play .03, .06 and .10** (after Codex #242; dec16_build_450_650ms_and_play.txt; 75 stretches at 45-55.5 mph, tuning and held-back together).
The side acceleration never leaves the recorded drive by 0.75 m/s^2: largest 0.34 at 450 ms and 0.59 at 650 ms, today's build 0.26 and 0.46. Weave -13 to -18 %.
Quick motion goes up by 22 % (play .03) to 125 % (play .10) at 450 ms. But with play .10 and 450 ms the Dec 16-18 steering gives 10.2 on 458 where the
drive recorded 6.2. (Corrected: the 11.3 against 7.6 on 462 stood here as well, but 462 was driven by 48cb508, a softer push. Like for like, 48cb508's
steering gives 7.7, 8.4 and 9.8 at play .03, .06 and .10 with 450 ms, and 7.6 at .10 with 220 ms.) So .10 with 450 ms is too lively on both, more so on 458.

## 13. Codex's hold on 575bca154 (#243), the recorded drives, and the recommendation: not on the truck
**The four failing moments** (codex_243_four_moments.txt). In Codex's model at 450 ms and play .10 the build leaves the allowed range in 4 of 15 cases, all on
462; today's build in none; at play .05 and 0 neither does. In mine, on the same four moments, three trucks, play .03 to .10, the side acceleration
changes by at most 0.49 m/s^2 (today's build 0.34), and 15626 and 15758 stay bounded for 40 s. On 15626 the recorded drive itself grew threefold (3.5 to
10.8 cm/s^2). Both models agree on the direction: with slow steering and a loose wheel reading the build is livelier than 2346cfd.
**Recorded drives, 45-55.5 mph, hands off, mostly straight, 25 s pieces** (recorded_growing_pieces.txt; gyro, 0.25-0.9 Hz; different roads):

| build | pieces | median quick motion | lane position spread | motion growing over the piece |
|---|---|---|---|---|
| Dec 16-18 (5 drives) | 33 | 6.6 | 11 cm | 5 of 33 |
| 48cb508 (1 drive) | 4 | 3.1 | 12 cm | 0 of 4 |
| 59f3892 (3 drives) | 21 | 3.1 | 19 cm | 2 of 21 |
| 2346cfd (8 drives with pieces) | 36 | 4.3 | 17 cm | 4 of 36 |

Growing motion is no more common with the Dec 16-18 steering. **But 9 of the 10 strongest quick shakes at these speeds are on it,** the largest twice as strong as anything on 2346cfd.
On the same road the quick motion of 2346cfd is 0.60 to 1.07 of the Dec 16-18 builds', so the difference there is smaller.
**48cb508's steering at 45-55 mph** (half push on small errors, wheel reading) looks good in its one drive, but in simulation it weaves -5 to +57 % against 2346cfd,
mostly more (dec18_steering_scores.txt). Not offered.
**Recommendation.** Do not put 575bca154 on the truck. It trades weave for the quick shaking the later builds removed, and it fails Codex's check. Every version tried so
far moves along that same trade.
