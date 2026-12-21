# Ram closed-loop sensitivity and straight-road weave | Dec 21

**Hold the hybrid.** The 0.5 hybrid without supplemental torque improved the three development bends in the middle simulation, but worsened two of three December 7 bend controls and increased slow lane motion on three of five December 20 straights. Full strength left the model envelope on every bend at the longest tested lag.

## Straight-road evidence from recorded drives

The 30-second non-overlapping scan found 79 candidates on 46b, 23 on 433 and 20 on 466. Excluded 46b monotonic 89824 after a full-rate steeringPressed sample at 89825.027 missed by the reduced logs. Other reduced windows can still contain missed events. Maximum-cardinality speed pairing without reuse within 2 mph produced 22 afternoon vs December 7 pairs. Median speeds 77.24 vs 77.25 mph. Different roads, camera estimates and correlated windows within each drive prevent a causal interpretation.

| 22 pairs, separate medians | Dec 20 home | Dec 7 | Home larger |
|---|---:|---:|---:|
| Lane range cm | 32.33 | 21.68 | 17 |
| Slow lane motion RMS cm | 5.67 | 3.70 | 19 |
| Slow commanded output RMS, reported CAN units | 16.68 | 19.12 | 5 |
| Fast yaw × speed RMS m/s² | .0287 | .0344 | 10 |

Independently pairing within speed bins gives 7.30 vs 4.06 cm slow lane motion near 70 mph (9 pairs), 5.40 vs 3.36 near 80 mph (13). The morning 466 has only one match and is excluded from the headline. More lane motion coexists with less slow steering command in most pairs. Neither increased steering effort nor vibration alone explains these observations. Investigate heading error, corrections arriving late, steering response and lane-estimation drift.

Reduced logs use native nominal rates of 2 Hz lane, 5 Hz yaw and 10 Hz reported output. Linear resampling on monotonic time, linear detrend, rectangular FFT RMS over [0.06,0.24) and [0.75,1.5) Hz. Only the first band is used for lane. GPS speeds 57–88 mph with range ≤6 mph. Heading range ≤2°, low mean yaw acceleration proxy and ≤0.35 m/s² absolute two-second average yaw × speed with a 4 s lead and 3 s tail. Exclude press, blinker, inactive assist, saturation, lane change, low confidence and gaps. Exact thresholds in scan.py. 30 s gives limited frequency resolution.

## Why torque increased on the two rights

See attribution.csv for the original fixed-observation question. Compare StarPilot strength 1.5 vs no centering with supplemental torque off on both sides. Units positive into turn. Entry is the first 1.2 seconds after sustained demand. The two-line path comparison is at 35 m and has a nominal 8 cm deadband.

- First right. In the first 200 ms the projected path averaged 12.25 cm outside the camera center. The controller asks for more right steering. The path then crosses inside and the addition fades. Mean increase 2.00 units. Starting the centering and integral comparison fresh at entry leaves +1.24.
- Second right. During the preceding second the truck averaged 14.26 cm outside and the projected path 15.39 cm outside. This started a strong right correction before the turn. The path moved inside during entry, while the correction persisted. Of +22.43 average units, +11.26 came from the integral, +8.58 feedforward including friction, +2.59 proportional. Copy the uncentered controller's history at entry and reset the lane correction, and the difference becomes −0.39. This is a diagnostic ablation only. Do not reset a vehicle integrator.
- Left. The planned path was inside by 19.55 cm on average during entry. The correction subtracts 22.16 units, or 21.43 with shared initial state.

With simulated lane and heading feedback the earlier correction changes the approach itself. At 450 ms, strength 1.5, entry command deltas become −0.79, −40.48, −33.79. Those magnitudes are sensitive to the surrogate and lead-in. The fixed-log +22 is not evidence of a general right-turn gain error.

## Full-rate simulation

| Lane range, cm | Recorded | No boost | 0.5 no boost | 1.5 no boost |
|---|---:|---:|---:|---:|
| 15:37 first R | 95.4 | 93.8 | 81.7 | 73.3 |
| 15:37 second R | 70.8 | 64.9 | 57.0 | 68.6 |
| 15:38 L | 79.0 | 71.6 | 61.7 | 67.9 |
| Dec 7 21:35 R | 76.6 | 76.6 | 74.6 | 74.7 |
| Dec 7 21:36 L | 57.8 | 57.8 | 60.8 | 74.3 |
| Dec 7 21:45 L | 26.3 | 26.3 | 33.5 | 40.7 |

450 ms scenario. Full range from trigger through 10 seconds after exit. On the second right, 0.5 reduces inside peak from 43.5 to 27.5 cm but exit overshoot grows from 27.3 to 29.5 cm. Controls are different bends, not exact road matches. 433 has no supplemental term.

Five 46b straight windows at 450 ms give median slow lane motion 7.60 recorded, 7.78 at 0.5 and 10.20 at 1.5 cm. Six 433 controls give 4.46, 4.46, 4.91. At 0.5 on 46b the median is 7.46 / 7.78 / 8.47 cm at 300 / 450 / 650 ms. Command jitter median stays near 7.64 units at 0.5. Disabling boost alone gives no straight benefit. Restoring boost at 0.5 gives the same straight outcomes. The exploratory trim variant also fails to solve weave.

## Assumptions and replication

These are simulations around the recorded trajectory, not a rerun of CGWM or new camera images. At 100 Hz the seven-state bicycle model propagates deviations in commanded torque after an imposed transport delay. Updated wheel angle, gyro, heading and position enter the next decisions. The 20 Hz planner response is a linear approximation from the previous 62 mph research (controller/sensitivity.py), extrapolated at higher speeds. Lane geometry moves with lateral and heading deviations. The model path receives a quadratic change from the revised curvature. Wheel-derived and gyro changes enter the feedback measurement with an approximate 3 s bias filter. The baseline reproduces the path by construction. Reconstructed command RMS error is below 0.89/350 on all reference windows. This checks command reconstruction only. Recorded limiting timing, lane probabilities and disturbances are fixed. EPS nonlinearities, camera reacquisition, sideslip and planner feedback remain uncertain.

Use the prior hybrid reader setup with SciPy and Python 3.12 from an empty scratch directory. Set RAM_LOG_DIR to the full rlog directory. Run closed.py prep, closed.py sim, closed.py extra, then attribution.py. Only load locally generated pickle caches. Full segment lists are in closed.py. Copy the CSV outputs here for testing. Run scan.py from a directory with reduced logs named ROUTE_SEGMENT, then place straight*.csv here and run match.py. Use python -m unittest test_loop. The 5 loop tests cover control identity, pairing, failed cases, timing and component sums. The hybrid and preview suites add 12 checks.

loops.csv contains 179 cases, including fixed geometry checks (gain 0). Sign 0 means straight and case is monotonic seconds. Bend case IDs are truncated Central trigger seconds. Modes −1 reference, 0 boost removed, 0.5 and 1.5 centering without boost. Lag units are 10 ms ticks. The 300, 450 and 650 ms values are hypotheses, not measured actuator delays. Stop deviations beyond 0.75 m or 0.75 m/s². Eight cases exceed these bounds, all 1.5 at 650 ms. Do not score them as improvements. A momentary unqualified geometry on 91114 uses the upstream release path (fade column counts ticks). extra.csv adds 16 cases, mode 2.5 restores boost and 3.5 applies a trim-only same-integral delta to the unboosted replay. initial.csv preserves the exploratory 2 s lead, 5 s exit run with coupled delay, gain and planner feedback changes and strict qualification, superseded by the controlled sweep with 4 s bend lead, 2 s straight lead and 10 s exit. Avoid comparing different exit windows as the same metric.

Claude should independently check plan-to-lane error and heading at each straight reversal, including the two seconds before the second right. Codex should fit and validate a steering response and planner surrogate on separate routes and compare the changes in heading before attributing the gap to steering gain. Keep all results offline.
