# Dec 22 morning (472, 59f3892) and the stiffness reset: offline check

Read-only analysis of qlogs 456, 45d, 458, 45f, 462, 46d, 46e, 46f, 470, 471, 472 (and the Dec 7 rlog-derived set 433).
No runtime change, nothing installed. Scripts in this folder; outputs in the `.txt` files next to them.

## 1. The reset is stock, on every build, including Dec 7

`selfdrive/locationd/paramsd.py` `retrieve_initial_vehicle_params` sets `stiffness_factor = 1.0` on every non-replay start.
The line is present in 1f7233c (stock baseline), 8c0f838 (Dec 7) and 59f3892 (now). Every route since 12/11 starts at
1.000 (`learned_start_end.txt`). The Dec 7 data set starts mid-route (segment 191), so its first sample (1.016) is not a boot value.

## 2. Carrying the last value over would not have changed this morning

471 (the drive right before 472) ended at 0.997. 472 started at 1.000. A plain carry-over changes this morning by 0.003.
Only a scheme that reaches back past 470 and 471 to 46f (1.148) would differ.

## 3. Where the learned stiffness moves

5-minute samples (`learned_start_end.txt`):

| Drive | Low speed / town | Highway (72–80 mph) | End |
|---|---|---|---|
| 46f | 1.017 → 1.122 between 17:04 and 17:09 at ~30–39 mph | 1.143–1.145 | 1.148 |
| 472 | 1.001 → 1.012 at 27–53 mph | 1.032–1.033 | 1.156 (rises 1.040 → 1.156 at the end, near 0 mph, assist off) |

On the highway, where stiffness is most observable (slip term ≈ 50 % at 78 mph, ≈ 8 % at 30 mph), the learner barely moves
stiffness and fits the truck by moving the steer ratio instead (472: 14.95 → 14.65; 46f: 14.35 → 14.20). The large stiffness
steps come from low-speed and parking-lot driving. The value saved at the end of 472 (1.156) is a parking-lot value, not a
highway one.

Combined highway turn per wheel angle at 78 mph (vehicle model, Ram 1500 parameters):
- 472 settled (1.033, 14.65) vs 46f settled (1.144, 14.26): −5.8 %.
- 472 start (1.000, 15.05) vs 472 settled: −3.7 %.

## 4. Simulation: how much a turn-estimate error matters (`sim_model_error.txt`, `nextgen12.py`)

59f3892 controller, the wheel-angle turn estimate scaled by model/true; the motion-sensor part stays true.

| model/true | Straight 62–86 slow | Straight 45–62 slow | Bends: entry / exit / exit peak |
|---|---|---|---|
| 1.00 | 4.09 | 5.12 | +20.5 / +13.6 / 8.8 |
| 0.95 | 4.14 (+1 %) | 5.13 | +21.9 / +18.5 / 6.5 |
| 0.90 | 4.19 (+2 %) | 5.15 | +23.2 / +23.5 / 5.9 |
| 1.05 | 4.05 | 5.17 | +19.2 / +8.7 / 11.1 |

A 5–10 % error moves straight-road drift 1–2 %. It moves bends more (inside dip and exit drift a few cm, in opposite
directions for under- and over-estimate). Quick motion and jitter do not change.

## 5. This morning against earlier mornings, same road, same direction (`sameroad_472.txt`)

Reference 472 (13 scored 1 km straights, median 78.5 mph). Medians on shared stretches:

| Drive | Build | n | mph | Slow lane weave cm | 472 larger on | Gyro-only weave | Mean offset cm |
|---|---|---|---|---|---|---|---|
| 472 | 59f3892 | 13 | 78.5 | 4.41 | — | 10.40 | −10.3 |
| 46d | 4fd26a0 | 12 | 74.9 | 6.47 | 1/12 | 14.40 | −8.2 |
| 45f | 99fe323 | 12 | 74.9 | 4.79 | 5/12 | 11.57 | −12.1 |
| 456 | ca30163 | 8 | 80.0 | 3.56 | 6/8 | 14.18 | −2.4 |
| 459 manual | — | 3 | 78.5 | 7.78 | 0/3 | 11.64 | +10.5 |

Truck motion from the gyro, assisted highway 30 s pieces (`motion_bands.txt`, yaw × speed ×100):

| Drive | mph | slow | quick 0.25–0.7 Hz | fast 0.7–1.5 Hz | request jitter |
|---|---|---|---|---|---|
| 433 Dec 7 | 79.2 | 6.74 | 4.10 | 5.04 | 2.20 |
| 45f | 75.0 | 4.71 | 4.96 | 3.76 | 2.01 |
| 46d | 74.9 | 4.56 | 2.69 | 2.86 | 1.64 |
| 472 | 77.9 | 4.10 | 3.30 | 4.17 | 2.41 |
| 46f | 79.0 | 3.61 | 2.49 | 4.69 | 2.69 |

Lane-line confidence below 0.7 on assisted highway: 472 6.4 % of the time; other mornings 2.2–2.7 %; 458 5.4 %
(`lane_confidence.txt`). 11 of 32 straight stretches on 472 were rejected for low confidence (46d 3, 45f 7).

Wheel pushes at 55 mph+ while assisted (`wheel_pushes.txt`): 472 6 (4.1 per 10 min), 46d 17, 45f 2, 46f 3.

## Conclusions

- The stiffness reset does not explain this morning: it is stock, it ran on Dec 7, and carry-over would have restored 0.997.
- The saved end-of-drive value is dominated by low-speed driving; carrying it over would import parking-lot estimates.
- On the same straights this morning drifted less than yesterday morning and about as much as Dec 18. Quick motion,
  fast motion and request jitter were higher than yesterday morning (jitter is the expected K0 0.7 cost). Lane-line
  confidence was low 2–3× more often than on other mornings.
- No persistence candidate built: the evidence does not support a different startup initialization. A shadow log of
  "what a carried-over value would have been" adds nothing the existing liveParameters log does not already show.
- What the driver felt is the open question; none of these measures has yet matched it.
