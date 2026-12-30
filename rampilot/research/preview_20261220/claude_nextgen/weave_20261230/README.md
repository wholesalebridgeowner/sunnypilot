# Weave at 40-62 mph: look further ahead, push softer (12/30/2026, offline)

Code: branch `research/claude-lookahead-65` (`rampilot_look_ahead.py`, on top of the truck build 2346cfd). Not installed.

> **Read section 7 first.** The -33 % in section 4 holds only for clean, straight pieces. On every eligible stretch it is
> -19 %. Section 1's delay figure is withdrawn (section 9).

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

Correction to section 4: "largest swing -2 %" on faint lines is a typical value. On single 25 s pieces the largest swing
grew by up to 15 cm there (worse on 24 of 44), and up to 9 cm on the 8 held-back drives (worse on 6 of 22).
