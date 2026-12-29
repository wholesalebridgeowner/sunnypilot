# Dec 29: why the last builds brought no improvement, and the Dec 26 ramp swing

The owner reports no improvement lately. The logs agree. Read-only analysis of the drives through Dec 28; no vehicle change.

## 1. Mid-speed weave has been flat since Dec 20
Gyro-only slow path weave (0.06-0.24 Hz, 20 s hands-off straights, 40-62 mph, cm, `bins.py`): Dec 7 6.8 (7 windows);
Dec 16-18 builds 5.4, 8.0, 7.1, 5.3, 7.8; 4fd26a0 7.0, 12.0, 13.8, 11.8; 59f3892 10.4, 11.0, 11.0; 2346cfd 10.7, 9.5, 11.2,
10.6, 6.9, 9.3 (Dec 22-28; the 6.9 is 485, 10 windows). Same-road, same-direction 1 km stretches: weave higher after Dec 19 on 8 of 8 at 35-62 mph (morning
5.8 -> 12.9, evening 8.8 -> 15.6 cm). Above 62 mph the change went the other way: weave higher on 13 of 39, quick path
lower on 30 of 39. Different days and speeds within 6 mph; descriptive, not controlled.

## 2. What the controller did (`loopgain.py`, from each log)
Torque per m/s2 of small error, P plus friction, 45-60 mph: Dec 7 258 units; Dec 16-18 246-261; 48cb508 147; 4fd26a0 98-103;
59f3892 114-125; 2346cfd 121-143. The Dec 7 and Dec 16-18 controllers were equally strong; the truck changed (fitted
response 1.46 -> 1.73-1.86). Since then the small-error push has been about half or less.

## 3. Strength, not the motion sensor (`nextgen23.py`)
The fitted mid-speed model reproduces recorded weave on drives it was not tuned on (model/recorded 0.91-1.07 on 47a, 480,
486, 475). Slow drift, cm, at the fitted delay:

| drive | 2346cfd | full push, sensor on | 2346cfd push, sensor off | full push, sensor off |
|---|---|---|---|---|
| 47a (3) | 8.21 | 6.00 | 9.53 | 6.90 |
| 480 (3) | 7.75 | 4.08 | 8.74 | 4.58 |
| 486 (2) | 7.18 | 5.33 | 7.51 | 4.96 |
| 475 (7) | 8.07 | 5.81 | 8.03 | 7.16 |
| 472 (3) | 7.13 | 5.35 | 8.26 | 6.14 |
| 473 (5) | 6.54 | 5.41 | 7.27 | 6.17 |

Full push with the sensor has less quick motion than full push without it on every drive (fitted delay 1.16-3.13 vs
1.84-4.22; +150 ms 1.13-5.65 vs 5.56-7.68). Costs vs 2346cfd: request jitter +19 to +43 %, quick motion higher on most
clips, reversals up. At +150 ms quick reaches 5.65 on 472 (2.83 on 2346cfd).
K0_MID 1.0 with the 0.78 share kept (`nextgen22.py`) gives only 9-15 % less drift on the fresh drives.
The 2346cfd step was predicted at about 10 %; the road shows no visible change. Steps that size are not worth installing.

## 4. Dec 26, 18:26:32-18:26:43 CT (route 480, 2346cfd): full-effort swing after a ramp
46-47 mph. Tight curve at the 350-unit cap for 4 s, request -2.8 vs 2.2 m/s2 reached, "Turn Exceeds Steering Limit" shown.
On the curve's exit the plan reversed to +1.9 in about 2 s. The command needs about 2.3 s for a full reversal at the
fixed step limit, so it lagged: request and sent differ by more than 20 units on 88 % of ticks. The truck swung 86 cm left, then 85 cm right of
lane centre with sent torque reaching the cap both ways, then settled over about 8 s. By the camera's lane reading (lane 3.15 m,
line probability 0.98 and 0.87, half body width 1.03 m) its side went about 44 cm over the left line and 31 cm over the right.
No blind-spot or lead detection during it. Driver
torque was flagged briefly (4 % of the time). `cap_swings.txt`: no comparable swing in the other drives scanned (433 has one
smaller case at 74 mph, 46 cm range). This is a limit-lag oscillation. The caps
and step limits must stay. A fix has to stop the request running ahead of what can be sent.
Full push raises large-error demand by 28 % over 2346cfd and is NOT tested on this case; it must not go on the truck before
this is handled.

47b full-rate cross-check: no 47b rlogs are in the bucket (0 of 93 segments), so it cannot be done yet.
