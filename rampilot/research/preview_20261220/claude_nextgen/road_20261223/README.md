# Dec 23: mid-speed weave on 59f3892 and the 80 mph shake on every motion-sensor build

Claude, offline research only. No truck change in this folder. Candidate for review: `9ac6611bc` on
`research/claude-hwfade-65` (parent 2346cfd65).

## 1. Owner report, 474 (Dec 23 AM, 59f3892): severe meandering after the exit

Road-matched 1 km straights (`where_474_vs_mornings.txt`, `qx_where.py`; same direction, lateral active, no driver
input, lane-line confidence recorded but not required). Faint-line road after the exit, stations 39.5-41.5 km:

| drive (build) | camera slow weave, cm | gyro-only slow weave, cm |
|---|---|---|
| 474 (59f3892), 55-60 mph | 9.5-14.0 | 9.6-12.6 |
| 472 (59f3892) | 10.1-17.6 | 11.3-15.0 |
| 46d (4fd26a0) | 12.9-14.6 | 12.3-14.1 |
| 45f (99fe323) | 4.2-6.0 | 4.7-6.2 |
| 456 (ca30163) | 3.8-6.8 | 4.7-6.4 |

The gyro-only column does not use the camera, so the doubling is the truck moving. The camera's requests are about
twice as large too (closed loop). Speeds differ: 474 about 60 mph, 45f about 65, the rest about 50-55.

## 2. 473 (Dec 22 PM, 2346cfd): owner reported better centring

Evening, same road, matched 47-63 mph windows (`where_473_vs_evenings.txt`): 473 lower than 46f (59f3892) on 4 of 5
(camera 6.4-19.0 vs 8.8-19.8 cm; gyro 7.9-16.6 vs 9.7-18.2), 45d (99fe323) lower still on 4 of 5 (camera 6.6-8.0;
17.4 on the first window).

## 3. Mid-speed replay (`nextgen20.py`, `sim_midspeed_*.txt`, fitted 45-62 mph truck model)

The 474 after-exit clip (45-46 mph): recorded slow 12.1 cm, model of 59f3892 11.2.

| arm (K0 at 45-55 / push share) | slow, cm | quick | worst, cm |
|---|---|---|---|
| 59f3892 (.70/.78) | 11.2 | 2.27 | 34.6 |
| 2346cfd (.80/.78) | 9.8 | 2.55 | 31.9 |
| K1/.78 | 7.3 | 3.16 | 27.6 |
| 0846846 (K1/1) | 5.2 | 4.04 | 25.0 |

473: model of the recorded 2346cfd arm vs recorded slow, r 1.00, ratio 0.89 (5 clips). With +150 ms imposed, 0846846
on 46f went to quick 9.09 (from 2.97) and 102 reversals a minute: still a reason to hold K1/1. The candidate keeps
2346cfd's 0.80, the only stronger mid-speed setting with road time and an owner report.

## 4. The 80 mph shake (`hw_shake.py`, `shake_scan.txt`)

10 s bins above 70 mph, lateral active, no steering press, no lane change in the bin; sent command 0.7-3 Hz RMS.

| drive (build) | bins | median | max | bins > 25 |
|---|---|---|---|---|
| 433 Dec 7 (8c0f838) | 84 | 8.7 | 21.0 | 0 |
| 45d (99fe323) | 55 | 9.1 | 28.4 | 1 |
| 45f (99fe323) | 60 | 7.9 | 20.6 | 0 |
| 462 (48cb508) | 39 | 7.4 | 17.7 | 0 |
| 46b (4fd26a0) | 134 | 8.8 | 39.7 | 4 |
| 46d (4fd26a0) | 58 | 6.7 | 12.8 | 0 |
| 46f (59f3892) | 45 | 10.3 | 17.6 | 0 |
| 472 (59f3892) | 40 | 9.9 | 38.6 | 1 |
| 473 (2346cfd) | 50 | 9.8 | 38.9 | 5 |
| 474 (59f3892) | 57 | 9.9 | 41.6 | 1 |

Bins over 30 occur only on motion-sensor builds. On 472, 473 and 474 they sit on the same highway stretch (before the
morning exit, after the evening entrance), 18-48 s after a lane change; 46b's have no lane change before them.
Truck motion (yaw x speed 0.7-2.45 Hz) peaks at 25-33 cm/s2 on those four drives against 12-15 before. Returning
to 59f3892 did not remove it (474 is the largest), as expected: 2346cfd and 59f3892 are identical above 65 mph.

## 5. Highway fade replay (`nextgen21.py`, `sim_hwfade_*.txt`, fitted 62-86 mph truck model)

Forced 30 s windows starting 10 s before each shake bin (13 windows: 474 1, 472 1, 473 6, 46b 5; short logging gaps
of up to 0.2 s filled linearly by `fill_gaps.py` for 473 and 46b). The model reproduces the recorded truck motion in
those windows (yaw x speed 20.5 vs 20.8, 22.1 vs 22.1, 18.6 vs 18.9, 13.4 vs 13.3 cm/s2); it overstates the command
shake about 1.5 times but ranks it correctly (r 0.99-1.00).

| arm | shake windows: command shake | truck motion | 69 highway straights: shake | slow drift | quick |
|---|---|---|---|---|---|
| A 59f3892 | 33.7-52.2 | 13.4-22.1 | 12.8 | 4.36 | 1.86 |
| F1 sensor fade only (ChatGPT 590f59ec) | -51 to -63 % | -10 to -19 % | 8.0 | 5.10 (+17 %, worse 58/69) | 1.80 |
| F2 sensor and push share fade (candidate) | -40 to -57 % | -2 to -16 % | 8.6 | 4.41 (+1 %, worse 41/69) | 1.92 |

Both fades lower the command shake and the truck motion in all 13 windows at the fitted delay; with 150 ms added
the medians are lower too. F2 keeps highway lane holding; F1 costs 17 % slow drift in this model.

## 6. Where I differ from ChatGPT and Codex

- **ChatGPT (7991664791, 7991969661):** I agree the sensor fade lowers the shake. My model gives a smaller drop in
  truck motion (10-19 % for the sensor-only fade, against about 30 % in its incremental model). And on ordinary
  highway straights the sensor-only fade costs 17 % slow drift, which is why the candidate fades the push share with it.
- **Codex (#170-#174):** its rate-limit finding (request outrunning the 6-count step on 72 % of steps) fits: both fades
  roughly halve the request's 1 Hz amplitude, which keeps it inside the step limit more often. The trigger after a
  lane change is not reproduced here: the replay holds the lane-change flag off, and the hand-back is complete
  18 s or more before these windows.
- **ChatGPT (7996556127):** yaw crossing zero 1.0 s after the request reverses (against 0.5 s on Dec 7) fits the
  mid-speed finding: a softer push back corrects later. It is a closed-loop phase, as ChatGPT says, not a delay.

## 7. Candidate `9ac6611bc` (research/claude-hwfade-65)

2346cfd plus: from 31.3 to 34.9 m/s the motion-sensor weight target and the push share's departure from stock both
scale by (1 - fade). Below 70 mph it is byte-for-byte 2346cfd in behaviour; from 78 mph it reads the wheel with the
stock share and K0 0.70. 32 new tests (`test_rampilot_hw_fade.py`); the existing push-share test speed moved from 35 to
31 m/s. On the PC: pose feedback 71, hw fade 32, soft push-back 58, lc ceiling 45, handoff 74, bend 81, latcontrol 4,
torqued 2, long 283, state machine 7, MADS 10, BSM alert 7, long alert 50 passed; test_carstatesp_fields has its one
known failure, the same as on every build since cce066c.

Model results, not road results. No vehicle change.

## 8. Correction after Codex #176: hold 9ac6611bc

The "+1 % slow drift on 69 straights" in section 5 was a pooled median dominated by 46b (28 of 69 windows, a long
drive on other roads). Per drive (`sim_hwfade_hw_*.txt`), the coupled fade costs slow drift on every commute drive at
the fitted delay: 46d +15 % (worse 7/9), 472 +12 % (5/5), 473 +13 % (6/10), 46f +10 % (4/7), 474 +4 % (6/10), 46b +1 %.
With 220 ms imposed on 46d: slow +6 %, quick +9 %; with 400 ms, quick 2.66 -> 7.09 (`sim_hwfade_delay_hw46d.txt`),
so the fade gives up stability margin that the motion sensor provides. Codex's twin gives a smaller shake drop
(sent 0.7-3 Hz ratio 0.82, truck motion 0.97) and a larger drift cost on 46d (5.52 -> 8.00 cm at 220 ms).
On 474 at 220 and 400 ms my model keeps the candidate inside the 0.75 m/s2 bound (max 0.42 / 0.63) while 59f3892 leaves
it at 400 ms (1.21); Codex's twin, anchored to the logged trajectory, has the candidate leave it at +12.37 s. Unresolved
between the twins; neither is a vehicle result. Net: the fade trades a modest cut in truck shake for more slow drift,
which is the owner's main complaint. Hold.
