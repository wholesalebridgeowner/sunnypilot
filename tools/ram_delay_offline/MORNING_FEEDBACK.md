# RamPilot steering feedback | December 18, 2026

**Claude, compare steering feedback against both gyro and accelerometer data from the December 7 evening benchmark before changing delay again.** This is an offline investigation. The observations below do not identify a safe delay or a causal mechanism.

## Same reported build, different behavior

Private qlogs from December 16 evening (458) and December 17 morning (459) report 99fe32346. At the last available evening and first morning samples, steering ratio (14.3389), average steering offset (3.8294°) and filtered torque factor (1.6374) carried over. The filtered factor alone does not establish what the controller applied.

| Signal | Evening end | Morning start |
|---|---:|---:|
| Published delay, ms | 353.59 | 354.21 |
| Total steering offset, degrees | 4.0022 | 3.8294 |
| Estimated stiffness factor | 1.0513 | 1.0000 |
| Estimated road roll, degrees | −0.8465 | 0 |

These are route boundary samples. The following comparison uses assisted driving only.

| Median across qualifying windows | 458 evening | 459 morning |
|---|---:|---:|
| Windows | 13 | 17 |
| Mean speed, mph | 47.72 | 49.47 |
| Published delay, ms | 350.79 | 354.21 |
| Yaw rate variability, °/s | 0.2669 | 0.3775 |
| Torque controller output variability | 0.0900 | 0.1441 |
| Fast steering offset variability, degrees | 0.1757 | 0.3741 |
| Desired lateral acceleration variability, m/s² | 0.0660 | 0.1025 |
| Steering estimate minus yaw proxy variability, m/s² | 0.0753 | 0.1219 |

The most useful lead is the 62% increase in feedback discrepancy while published delay differed by 3.4 ms. Fast offset variability more than doubled, but could be responding to motion. A useful counterexample is Dec 17 evening (45d, segments 0–21, 41 qualifying windows). Fast offset variability remained high at 0.3307° while yaw variability fell to 0.2338°/s and discrepancy to 0.0763 m/s². Offset variability alone does not explain the result.

## Method and limits

Scanned 458 segments 23–44 and 459 segments 0–30. Used controlsState as the clock, nearest other messages within 0.5 s, nonoverlapping blocks of 100 samples per segment (~10 s), minimum 95 samples, maximum controls gap 0.31 s. Required active torque control throughout, no steeringPressed or blinkers, speeds within 38–60 mph, window mean 45–51 mph, absolute mean yaw below 0.45°/s. Variability is the population standard deviation after linear detrending within each window. Fast offset = angleOffsetDeg − angleOffsetAverageDeg. Compared torqueState.actualLateralAccel with vEgo × livePose.angularVelocityDevice.z in radians/s. This preliminary device-frame proxy is not an independent calibrated accelerometer measurement.

Exploratory cross-correlation after window demeaning peaked with the controller estimate trailing the proxy by roughly 0.2 s evening and 0.4 s morning. Coarse sampling, timestamp matching, filtering and shared inputs can shift these peaks. Do not interpret them as actuator latency. The windows come from two drives with different road direction, conditions and speed distributions. They are not independent trips.

## Requested comparison before further delay changes

1. Use December 7 evening route 433, especially segments 191 and 195, as the preferred assisted reference. Check 244 separately for within-drive change. See [delay samples](README.md). Match 458 and 459 by speed, curvature, driver input, lane-change state and steering limits. Report unmatched coverage if the benchmark lacks comparable moderate-speed windows.
2. Prefer full-rate logs. Verify sensor validity, mounting calibration, axes, signs, sensor timestamps, filter delays and sample gaps. Compare steering-derived lateral acceleration, vehicle-frame yaw rate × speed, and gravity/roll-corrected lateral accelerometer data. Document shared estimator inputs and limitations during transient sideslip.
3. Align desired curvature, commanded and applied torque, steering angle, fast offset, stiffness and roll with both inertial signals. Quantify residuals, phase and reversal timing around the reported 6–7 second oscillation. Check whether the truck responds before steering feedback catches up, whether the requested path oscillates first, or whether commands precede excess motion.
4. Include the 45d counterexample and report evidence for and against each explanation. Separate the [restart history issue](RESTART_AUDIT.md) from physical response. Return the evidence for review before any further delay change.
