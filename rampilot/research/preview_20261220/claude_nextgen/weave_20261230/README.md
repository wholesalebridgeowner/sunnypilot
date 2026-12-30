# Weave at 40-62 mph: look further ahead, push softer (12/30/2026, offline)

Code: branch `research/claude-lookahead-65` (`rampilot_look_ahead.py`, on top of the truck build 2346cfd). Not installed.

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

## 6. Faults found and fixed (016011135)
- Own tests: the lane-change step starts from the last request. With the shift in it, the shift added up cycle by cycle
  after a lane change, to 0.27 m/s^2.
- Codex review of 7460aaf1b: a path with an infinite, zero or negative speed gave a finite shift (now unusable), and at
  the start of a lane change the shift could move at 5 m/s^3 against that step's limit of 0.75.
Now nothing is added from the first cycle of a lane change until the lane-change step is done, so its rate limit covers
the whole request, and that step again starts from the last request as in the truck build. 910 tests pass; 38 of the 48
new or changed cases fail on the first version. The straight-road scores above are unchanged.

## 7. Codex's independent score, and why it is smaller
Codex (#227, first version of the code, its own fit and its own replay, 220 and 450 ms): slow weave -13.8 % with its
clear-line reaction, -8.4 % with its faint-line reaction, +22.5 % with none; one peak on a faint stretch 20 cm larger. Its fit of
the reaction agrees with mine: sideways speed 0.40 on clear lines (mine 0.41-0.45), 0.11 on faint ones, a ratio of 0.27.

The difference is the stick, not the camera. With Codex's clear reaction my model still gives -35 %. With the stick
nearly removed (x0.05) it gives -8 % with my reaction, -3 % with Codex's clear one and +29 % with its faint one, and jitter
rises 17-26 %. So the size of the gain rests on the stick being real (closer on 112 of 121 unseen pieces) as well as on
the camera reacting. Best reading: -14 to -33 % on clear lines. On faint lines anything from no gain to -25 %.

Correction to section 4: "largest swing -2 %" on faint lines is a typical value. On single 25 s pieces the largest swing
grew by up to 15 cm there (worse on 24 of 44), and up to 9 cm on the 8 held-back drives (worse on 6 of 22).
