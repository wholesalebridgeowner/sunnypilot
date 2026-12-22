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

## 6. Where the weaving was (driver: "weaving in the lane")

The scored straights above excluded low lane-line confidence. `qx_where.py` keeps those stretches (confidence recorded,
not required) and adds a camera-independent measure, the gyro-only lateral path (`inert`).

Morning, same road and direction (`where_morning_472.txt`), 1 km straights at 48–55 mph with lane-line confidence
0.19–0.31 near the end of the drive (km 39.5–48):

| | 472 (59f3892) | 456 (ca30163, 55 mph) | 45f (99fe323, 64–65 mph) | 46d (4fd26a0) |
|---|---|---|---|---|
| Lane weave cm | 9.9–17.6 | 4.4–7.1 | 4.1–5.8 | 14.1–16.4 |
| Gyro-only path weave cm | 8.5–17.5 | 4.9–7.7 | 4.0–11.7 | 13.9–16.6 |
| Camera's request, slow ×100 | 8.6–14.0 | 5.4–8.2 | 3.5–6.4 | 15.8–17.7 |

Evening (`where_evening_46f.txt`), km 2–8 at 41–60 mph, confidence 0.07–0.77: 46f lane 9.4–20.2 cm, gyro path
8.2–20.1 vs 45d (99fe323) 6.5–17.4 and 7.2–10.9.

By speed, commute drives only (`speed_bins_by_build.txt`, 30 s hands-off pieces, all confidence, median lane weave cm):

| mph | 99fe323/ca30163 | 48cb508 | 4fd26a0 | 59f3892 |
|---|---|---|---|---|
| 45–50 | 6.85 (32) | 13.62 (4) | 18.22 (13) | 16.86 (33) |
| 50–55 | 7.40 (23) | 13.46 (9) | 13.10 (15) | 14.40 (6) |
| 55–60 | 7.26 (17) | 6.87 (9) | 12.07 (25) | 10.62 (5) |
| 70–75 | 4.56 (16) | 5.43 (7) | 7.74 (63) | 5.61 (7) |
| 75–81 | 3.48 (110) | 3.59 (17) | 5.69 (244) | 4.02 (35) |

Quick motion (gyro 0.25–0.7 Hz ×100) at 45–50 mph: 5.94 vs 2.83 (59f3892): the softer push back halved the ping-pong
there and doubled the slow weave. (4fd26a0 rows include two long trips on other roads.)

## 7. Candidate 0846846 (`research/claude-midspeed-65`), offline, not road-tested

The soft push-back (K0 0.7) and the 0.78 push-back share fade in from about 55 to 65 mph instead of 40 to 45 mph
(`BLEND_V` in `rampilot_soft_pushback.py`, new `PUSH_BLEND_V` in `rampilot_pose_feedback.py`). The motion-sensor reading
stays on from about 45 mph. From 65 mph the steering is 59f3892.

Closed-loop replay of the actual code (`sim_candidate_code_0846846.txt`), slow drift / quick / request jitter:

| Set | 59f3892 | 0846846 |
|---|---|---|
| 45–62 mph tuning (8 windows) | 5.12 / 3.20 / 7.14 | 3.77 (better 7/8) / 4.52 / 10.17 |
| 45–62 mph reserved 462 (3) | 4.04 / 3.92 / 7.20 | 3.78 (better 3/3) / 4.60 / 9.87 |
| 62–86 mph (51 + 9) | 4.09, 5.35 | identical |
| Bends 40–62 (3) | exit peak −12.5 | −9.3 |
| Bends 55–86 (16 + 5) | exit peak 8.8, 30.9 | 8.8, 30.6 |

Alternatives scored (`sim_speed_range_arms.txt`): 99fe323-like below 55 mph (no motion-sensor reading either): slow 3.76
tuning but 5.62 on the reserved set (worse 0/3), quick 5.83–6.44. The replay understates the road's 45–55 mph slow-drift
difference (+45 % vs +100–150 %); its quick-motion ratio matches the road (about half).

Tests: the steering, lane-change, hand-off, bend, Chrysler and alert test files all pass on the PC; the two failures are
the same PC-only ones as 59f3892 (a missing compiled vision library, and the known carState schema check).

## 8. Corrections and ablations after ChatGPT's review (PR #65 7959650746)

Corrections to sections 6–7 and to PR comment 7959500496:
- The 456 ranges in section 6 (4.4–7.1 cm lane, 4.9–7.7 gyro path) left out the scored pair at km 47.5: 472 at 49 mph
  lane 17.46, gyro path 9.46 vs 456 at 55 mph lane 14.52, gyro path 12.36. There the gyro path is lower on 472.
- `inert` uses `PO` = livePose `angularVelocityDevice.z` (device frame, not projected on gravity) × speed, integrated
  twice with a quadratic trend removed. It is a path proxy, not ground truth.
- "62–86 mph identical" and "55–86 mph bends unchanged" were wrong as stated. Windows entirely above 65 mph are identical;
  windows that dip into 57–65 mph differ (`sim_ablation_windows.txt`): reserved bends hb windows 1–3 (min 57–61 mph)
  request jitter 10.5→15.6, 13.5→14.8, 9.2→12.6, slow 9.75→9.71, 8.68→9.10, 19.13→18.26; tuning bends tb windows 0, 1, 3
  (57–60 mph) jitter 5.3→7.4, 8.9→12.7, 7.4→9.3, slow 9.09→9.27, 6.34→6.07, 7.59→8.42; t62 window 22 (64–73 mph) 5.04→5.05.
- In `sim_speed_range_arms.txt`, "candidate (55-65 mph)" is the arm that also moves the sensor reading, not 0846846.
  0846846 is in `sim_candidate_code_0846846.txt` and `sim_middle_option.txt`.

Ablations on identical inputs (`sim_ablations.txt`, `nextgen16.py`), 45–62 mph straights, slow drift / quick / request jitter:

| Moved to 55–65 mph | Tuning (8) | Reserved 462 (3) |
|---|---|---|
| nothing (59f3892) | 5.12 / 3.20 / 7.14 | 4.04 / 3.92 / 7.20 |
| soft push-back K0 only | 4.35 (7/8) / 3.82 / 8.47 | 3.66 (3/3) / 4.25 / 8.58 |
| 0.78 share only | 4.71 (7/8) / 3.64 / 7.98 | 3.71 (3/3) / 4.31 / 8.10 |
| sensor reading only | 7.13 (worse 5/8) / 3.73 / 4.24 | 5.70 (worse 3/3) / 4.89 / 4.65 |
| K0 + share (0846846) | 3.77 (7/8) / 4.52 / 10.17 | 3.78 (3/3) / 4.60 / 9.87 |
| all three | 3.76 (7/8) / 5.83 / 6.05 | 5.62 (worse 3/3) / 6.44 / 5.94 |

The sensor reading lowers slow drift at 45–62 mph in this model; removing it is what makes "all three" worse on the
reserved set. Moving only K0 gives most of the reserved gain with about half the jitter increase of 0846846.

## 9. Delay envelope and intermediate settings (after both reviews held 0846846)

`sim_delay_envelope.txt` (`nextgen17.py`): extra pure command delay on top of the fitted truck model (404 ms fitted at
45–62 mph), up to 654 ms, on Codex's 462 case (30 s from monotonic 15626 s, 53.8 mph), the reserved 462 windows and the
45–62 tuning windows. Validity as in Codex's model (simulated yaw×speed more than 0.75 m/s² from recorded). In this model
no arm left validity on the 462 case at any delay; 0846846 left it on 1 of 8 tuning windows at 654 ms. Quick motion grows
fastest with delay for 0846846 (tuning 4.52 → 14.29 from 404 to 654 ms vs 3.20 → 4.98 for 59f3892). The two models
disagree on where validity is lost (Codex: 400 ms imposed on a 50 ms plant; here: beyond 654 ms on the fitted plant);
both show 0846846 with the least delay margin.

`sim_mid_k0.txt` (`nextgen18.py`), ChatGPT's list (7959835567): small-error P share at 45–55 mph .70 (59f3892) / .75 /
.80 / .85 at push share .78, .85/.89, 1/.78, 1/1 (0846846); every arm ramps to 59f3892 from 55 to 65 mph. 25 s clips:
45–55 mph tuning (458/45d/45f, 11), held out (462/46d/472/46f, 7), 52–68 mph across the ramp (13), bends 40–62 (4) and
55–86 (8). Fitted delay and +150 ms. Candidate 2346cfd65 (`research/claude-midk0-65`) uses .80/.78.
