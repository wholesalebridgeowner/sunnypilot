# Ram 1500 following gaps, CAN 0x332 and steering observations

December 17, 2026 • Offline follow-up to [the initial CAN review](RAM_CAN_RADAR_ACC_2026-12-16.md)

## December 16 evening drive

Decoded 45 consecutive full logs (segments 0–44, last segment partial), 2,642 seconds and 6,538,577 bus-0 CAN frames. All segments reported build `99fe323466b0`. The decoder used the available `rampilot-learned-factor` cereal schema and Ram DT signal definitions. Exact schema equivalence to the recorded build was not verified. Of 45 segments, 44 included car parameters, all reporting radar unavailable to Comma and openpilot longitudinal control disabled. No sampled carControl message indicated active longitudinal control. All 30,299 valid leadOne observations were marked vision-only.

### Did the truck follow more closely at highway speed?

The observed **time gap** fell about 25% between the 40–49 and 70–79 mph bands. Physical separation increased by about 20 feet. The camera estimates do not reveal the factory ACC target gap or which object the factory radar selected.

| Speed band (mph) | Median mph | Median gap (ft) | Median time gap (s) | Middle 50% (s) | Approx. qualifying seconds |
|---|---:|---:|---:|---:|---:|
| 30–39 | 35.2 | 60.4 | 1.22 | 1.08–1.46 | 15.2 |
| 40–49 | 43.8 | 76.7 | 1.21 | 1.11–1.32 | 116.0 |
| 50–59 | 51.9 | 80.3 | 1.02 | 0.92–1.31 | 18.6 |
| 60–69 | 64.3 | 135.1 | 1.43 | 0.98–1.53 | 4.4 |
| 70–79 | 72.3 | 96.9 | 0.91 | 0.88–0.98 | 30.1 |

Each column is a separate sample median or percentile. Time gap was computed per sample as leadOne.dRel / vEgo. Samples from the same encounter are correlated. The sparse 60–69 mph band and non-monotonic pattern limit generalization.

**Selection.** Joined leadOne to the preceding carState and bus-2 DAS_4 sample. Required both raw ACC_DISTANCE_CONFIG fields equal to zero, without assuming which dashboard bar setting that denotes. Required cruise enabled, set speed more than 1.5 m/s above ego speed, ego speed above 8 m/s, pedals and blinkers inactive, absolute steering angle below 6 degrees, absolute relative speed below 1 m/s, absolute ego acceleration below 0.45 m/s², model probability above 0.8, absolute lateral offset below 1.5 m and time gap between 0.4 and 3 s. Durations use nominal 20 Hz. No explicit maximum join age was enforced.

**Sensitivity.** For a separate sustained-following check, retained the other criteria, removed the time-gap cutoff and grouped samples within each speed band with gaps no larger than 0.35 s. Required at least 5 s from first to last sample. The 40–49 mph band had 11 stretches with pooled median 1.192 s. The 70–79 mph band had only two stretches, with medians 0.897 and 0.892 s. Tightening relative speed and acceleration limits to 0.5 m/s and 0.3 m/s² left no sustained highway stretches. Loosening to 1.5 m/s and 0.6 m/s² yielded two highway stretches with pooled median 0.944 s. This is an observation from one drive, not proof of a speed-dependent ACC policy.

**Follow-up.** Repeat across drives with synchronized, fresh signals and verified gap settings. Compare independent encounters at matched closing rates. Separate stable leads from cut-ins, passes, lane changes, curves and lead swaps. Check camera range bias and look for an independent distance reference. Report episode counts and uncertainty before attributing the effect to factory ACC.

### CAN 0x332

Across 9,998 bus-0 frames, interpreting the eight bytes provisionally as four big-endian unsigned words gave ranges 534–918, 1023–1023, 18–168 and 121–547. The first word and zero-based byte 2 of 0x2B1 correlated at r ≈ 0.9994 across 5,068 sampled observations excluding startup and the final seconds. Shared trends can produce high correlation. Several fields varied while stationary.

At 79 of 101 changes in the two BSM_1 occupancy bits, the most recent 0x332 payload was identical to the one sampled at the preceding BSM_1 frame. This weakens the earlier rear-tracking hypothesis. It does not identify the message or exclude multiplexing. No validated rear range or closing-speed signal was found in 0x332.

## December 17 morning — separate live advisor observation

Around 8:28 AM Central, Mark reported continued meandering on the same build. Windows 12 and 13 each counted zero swings. They contained only 24.8 and 25.7 seconds of qualifying straight driving, respectively, with 31.3 and 52.0 seconds of lateral assistance. The latter window included 0.7 seconds of recorded driver input. Receipt time is approximate. The exact overlap with reported weaving has not been established.

**Follow-up.** Align the report with private full logs and audit which samples the detector excluded and why. Compare qualifying time, signed lane-center offset, heading, yaw, steering reversals and commanded versus measured response. Check whether slow drift, low amplitude, thresholding, window boundaries or missing lane estimates explain the zero counts. Contrast with quiet straight-road windows and known oscillations. Document coverage separately from detected events. No tuning or vehicle changes requested.
