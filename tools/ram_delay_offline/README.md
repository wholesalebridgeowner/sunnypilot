# RamPilot steering delay | December 7 and 17, 2026

Mark described Dec 7 evening as unusually comfortable. Dec 17 still meandered, especially at moderate speeds. The offline replay identifies sensitivity to the learned delay. It cannot establish that 273 ms is correct or safe for deployment.

## The startup history changes the question

The Dec 7 trip already had a high saved estimate. These are samples from private logs. Times are in milliseconds. Startup values read from initData are snapshots, not proof the running learner accepted them.

| Drive | Segment | LagdValueCache | Saved LiveDelay estimate | Published lateralDelay | Final estimate SD | Valid blocks |
|---|---:|---:|---:|---:|---:|---:|
| Dec 7 evening | 191 | 376.19 | 377.97 | 270.47–270.54 | 35.72 | 50 |
| Dec 7 evening | 195 | 376.19 | 377.97 | 273.40 | 36.82 | 50 |
| Dec 7 evening | 244 | 376.19 | 377.97 | 288.17–290.29 | 45.18 | 50 |
| Dec 17 morning | 40 | 353.59 | 354.21 | 356.51 | 24.24 | 50 |
| Dec 17 evening | 16 | 366.12 | 366.12 | 366.12 | 0.00 | 50 |
| Dec 17 evening | 31 | 366.12 | 366.12 | 362.67 | 15.04 | 50 |

In [Dec 7 lagd.py](https://github.com/wholesalebridgeowner/sunnypilot/blob/8c0f838f3724bed2a161d0a9585658afe2837b63/selfdrive/locationd/lagd.py), retrieve_initial_lag can restore the saved estimate and valid-block count. BlockAverage tiles a single starting value across all slots. With 50 retained blocks this can yield 50 valid blocks and zero spread without 50 fresh independent measurements. The active block is excluded from the published mean. Each block takes 100 accepted updates. Verify this on the installed build and distinguish accepted updates from elapsed time. Zero spread alone does not establish a defect.

## Replay

Reconstructed the earlier vehicle model, torque conversion, proportional and integral terms, friction and CGWM generation 12 plan interpolation. Both installed trees reported local modifications. Dec 7 base 8c0f838f, Dec 17 base 99fe323466b0. The latter was unavailable in the two project repos when checked. Both used the same active model bundle and effective torque factor 2.0 in the sampled sections. This is a calibration swap on recorded inputs, not a comparison of two fully recovered source trees.

49 non-overlapping 15 s sections. Median within-section percentage change in standard deviation of normalized steering request relative to baseline replay. Negative means less command variation. Columns are independent and not additive.

| Recorded input | Windows | Alternate delay alone | All three alternate values | Less variable with delay alone |
|---|---:|---:|---:|---:|
| Dec 7 evening near 80 mph, apply Dec 17 values | 21 | +9.38% | +10.47% | 0/21 |
| Dec 17 morning near 55 mph, apply Dec 7 values | 6 | −7.72% | −9.56% | 6/6 |
| Dec 17 evening 49–61 mph band, apply Dec 7 values | 9 | −9.28% | −10.02% | 9/9 |
| Dec 17 evening near 80 mph, apply Dec 7 values | 13 | −9.48% | −11.86% | 13/13 |

The representative tuples (delay seconds, steering ratio, stiffness) were (0.273, 15.77, 1.017) and (0.363, 14.66, 1.478). Delay enters the plan horizon with 100 ms smoothing and a 50 ms timestep. For Dec 17, restoring ratio and stiffness alone changed variability by −2.26%, −1.25% and −2.73% respectively. Shorter delay increased peak absolute request in two of thirteen evening highway windows. Do not equate less variation with better tracking.

At 18:30:47 Central on Dec 17, the 50 mph segment showed a dominant 6 s cycle in requested curvature, yaw and camera lane offset. Shorter delay left the 6 s request cycle intact. Detrended Hann-windowed requested lateral acceleration amplitude at that frequency changed from 0.1311 to 0.1197 m/s². This suggests amplification is worth testing. It does not identify the origin of the cycle. A previous 13-window-per-drive 80 mph comparison found median yaw rate SD of 0.060°/s manual, 0.074 Dec 7 and 0.081 Dec 17 evening despite tighter lane positioning on Dec 17. Speed matching does not remove road, lane width, wind or tire differences.

## What to investigate next

1. Recover both installed diffs. Trace saved estimate, validation, resets, actual value consumed by modeld, fresh accepted samples, overwritten blocks, rejected windows and correlation quality across the missing segments and intervening drives. Determine whether 273 ms was a transient long-trip result. Compare equivalent trip durations and road types.
2. Check if desired lateral acceleration versus yaw-derived acceleration measures controller and model behavior as well as physical response. Independently align applied torque, steering angle, calibrated yaw, gravity-corrected accelerometer, lateral jerk, lane offset and predicted path. Investigate cross-correlation ambiguity, changing speed, bumps, curves and driver intervention.
3. Compare existing behavior against a diagnostic that logs fresh block counts separately from restored counts. Test cold start, warm start, identical saved means with different variance, reset, repeated short trips and long steady drives. Keep this observational until independently validated.
4. Verify against held-out drives in closed loop including lane clearance, curve entry, braking and lane changes. Preserve driver override and safety protections. No deployment or fixed delay recommendation.

## Reproduce privately

Use [ram_delay.py](ram_delay.py) on trusted local full logs only. Requirements are Python 3, pycapnp, numpy, scipy and zstandard. Put log.capnp, legacy.capnp, custom.capnp, car.capnp and include/c++.capnp together as expected by the schema. Use a clean private scratch directory. Replay writes derived .npy arrays there and overwrites matching cache names. Keep logs and arrays outside Git. Use d0_195.zst style names with these route suffixes and segment sets.

- d0, 0433 — 191, 192, 194–199, 201–208, 235, 237, 239, 241, 243, 244
- d1, 0459 — 25, 28, 29, 30, 37, 40
- d2, 045d — 16, 17, 21, 22, 27, 28, 31, 34

Run `python /path/to/ram_delay.py trace --schema /path/to/log.capnp` and `python /path/to/ram_delay.py replay --schema /path/to/log.capnp`. Trace accepts individual file paths after the mode and before --schema. It flags single-step changes of at least 5 ms. Examine gradual changes too. Replay labels old/new refer to Dec 7/Dec 17 values. slow_offset is a separate diagnostic sensitivity check.

Replay uses the recorded plan, vehicle motion, controller initial integral and inferred integrator update mask. It selects the closest recorded request among adjacent plan samples for synchronization. Baseline agreement is conditional on those recorded signals. It does not rerun perception, reproduce every limiter, predict physical lane travel or prove a causal effect. The sample is selected and windows from one route are correlated. No raw route data or credentials are included.
