# Road check, 12/21 morning full-detail logs (4fd26a0)

Offline only. Two drives on 4fd26a0 uploaded in full detail on 12/21 (46c 8:49 AM, 15 min; 46d 9:09 AM, 48 min).
This folder holds the measurements made from them; positions stay private, files hold metres, cm and counts only.

## 1. Same road, straight 1 km stretches (`sameroad.txt`)

GPS-matched to a reference drive, same direction, both drives assisted throughout (manual drives: not assisted),
no blinker, lane change or (assisted) press, line confidence ≥ 0.7. `lane` = lane offset 0.06–0.24 Hz (slow weave, cm),
`inert` = gyro-only path weave (camera-free, cm), `std` = lane offset SD (cm), `mean` = signed offset (cm, + = left of centre).

Commute, reference 46d (4fd26a0, 75 mph):

| Drive | Build | Windows | Slow weave | 46d larger | Gyro-only weave | 46d larger | Mean offset |
|---|---|---|---|---|---|---|---|
| 46d 12/21 AM | 4fd26a0 | 25 | 7.03 | — | 9.80 | — | −9.6 |
| 45f 12/18 AM | 99fe323 | 22 | 4.45 | 22/22 | 7.63 | 13/22 | −11.2 |
| 456 12/16 AM | ca30163 (winter tires) | 20 | 2.99 | 20/20 | 5.93 | 19/20 | −3.4 |
| 459 12/17 AM | owner driving, not assisted | 18 | 5.13 | 12/18 | 9.10 | 10/18 | +6.0 |

Drive home, reference 462 (48cb508, 77 mph):

| Drive | Build | Windows | Slow weave | 462 larger | Gyro-only weave | 462 larger |
|---|---|---|---|---|---|---|
| 462 12/18 PM | 48cb508 | 31 | 4.16 | — | 6.38 | — |
| 45d 12/17 PM | 99fe323 | 27 | 2.80 | 20/27 | 4.74 | 18/27 |
| 458 12/16 PM | 99fe323 | 15 | 2.94 | 8/15 | 3.80 | 10/15 |
| 454 12/15 PM | cce066c (first winter-tire drive) | 20 | 3.02 | 17/20 | 6.75 | 11/20 |
| 444 12/11 | 6e514bb (summer tires) | 18 | 2.02 | 15/18 | 5.91 | 11/18 |

462's lane-width SD is 8.1 cm against ≈ 3.5 on the others (noisier lane estimate), so its gyro-only column is the safer one.

Reading: slow weave is about 1.5× the 99fe323 level once the soft push-back is present (48cb508 on the drive home,
4fd26a0 on the commute). The 12/16 AM drive on the new tires with ca30163 had the least slow weave on the commute, so the
tire change alone did not produce it. One drive per build and road; wind, traffic and lane choice are not controlled.

Correction to `REPORT.md` §13: "no manual-mode windows matched" came from a script bug. Manual windows were rejected
because the driver's hands register as a steering press. Fixed in `logs/qx_sameroad.py` (the press screen applies to
assisted windows only; blinker and lane-change screens stay).

## 2. Truck motion by swing time (`bands.txt`, `sim/bands2.py`)

Gyro side acceleration, 16 s windows, 62–86 mph. 46d: quick (1.4–4 s) 1.96, fast (< 1.4 s) 2.26, the lowest of all
recorded drives including the owner's manual drive (2.87 / 2.35) and Dec 7 (3.01 / 3.44). Different roads per drive.
The first winter-tire drive (cce066c, 12/15 PM) had quick 6.86 / fast 4.78.

## 3. Reaction time (`reaction_time.txt`, `sim/lagdist.py`)

Model-free: lag of peak cross-correlation from sent torque to yaw × speed, 0.15–1.2 Hz, 15 s windows (includes the
truck's own response, not pure transport delay). 62–86 mph medians: Dec 7 0.38 s; cce066c 12/15 PM 0.39; 99fe323
0.36–0.44; 48cb508 0.41; 4fd26a0 0.40 (12/20) and 0.45 (12/21, lower correlation .66 because the motion is small).
45–62 mph: Dec 7 0.55 (7 windows), later drives 0.50–0.72. No evidence of a highway lag change near +230 ms.
Wheel angle against the gyro shows ≈ 0 lag on Dec 7 and on 12/20, so the "more wheel play" in the fitted model is
not confirmed by this direct check.

## 4. Candidate B, soft push on the quicker part of the error only (`candidateB_*.txt`, `sim/nextgen9.py`)

Linear split at fc 0.08 / 0.12 Hz: full strength below fc, today's soft push above. Simulation recovers 18–38 % of
the slow-weave loss (fc 0.12) and raises quick swings 6–20 %. Not proposed. Also printed: request jitter 0.75–1.5 Hz.

## 5. Candidate A status

Codex's checks (#120–#123 on the review channel) show the closing gate raises 0.75–1.5 Hz request jitter in 23/23
windows (+27 %), and its slow-weave gain holds in only 2 of 5 straights once wheel play and warm start are modelled.
Candidate A is withdrawn from install consideration. The road data in §1 does support its premise: the soft push-back
is where the extra slow weave arrived.
