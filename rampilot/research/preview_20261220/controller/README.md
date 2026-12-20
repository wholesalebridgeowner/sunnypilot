# RamPilot | December 7 controller replay and road preview

**Decision for December 20: hold the vehicle update.** The review diff changes one constant. It removes supplemental bend torque while preserving the bend tracking state used for driver handoff. No steering limits, driver monitoring, lane change behavior, device files or branches were changed. The diff was exercised only in a temporary directory. It is not an installation bundle.

## What the code actually does

The log headers identify the [December 7 commit](https://github.com/wholesalebridgeowner/sunnypilot/commit/8c0f838f3724bed2a161d0a9585658afe2837b63) and [December 20 commit](https://github.com/wholesalebridgeowner/sunnypilot/commit/4fd26a0d210e934acc6f29d5cec4543aa30a8b2c). Both report local modifications. The exact local diffs are unknown. The torque controller files are verified by Git blob hash in compare.py. The harness executes their original class bodies including LatControlTorque.update, replacing the imports and vehicle interfaces. The same PID, friction and linear conversion apply. Logged actualLateralAccel supplies the vehicle model's wheel measurement. The neural extension is treated as inactive, consistent with logged P + I + F and output. The 100 Hz December 7 test in validate.py initializes the integral once and then allows it to evolve. Over 3,200 samples its RMS error was 0.72 of 350 full-scale equivalent units.

December 20 had qlogs only when checked. The controlled comparison uses measured target, wheel measurement, roll and the recorded integral at each sample. The integral is held for that decision so each alternative starts from the same history. The current gyro contribution is inferred from the logged controller error and low-speed scaling, so the current reconstruction is a consistency check, not independent validation of the pose estimator. The extra bend filter is reconstructed at 100 Hz with repeated samples. The 10 Hz reconstruction errors in equivalent command units were 1.14 RMS morning, 0.29 afternoon and 1.44 through the bends. The maximum bend discrepancy was 12.73 units, larger than the small extra torque change. Commands are compared before downstream limiting. Actual CAN output is recorded separately. No recorded lane change, driver press or disengagement occurred in the evaluated intervals.

The strict comparisons cover 9:16–9:19 AM, approximately 2:45–2:50 PM and 3:37–3:39:12 PM Central, plus December 7 10:19:45–10:20:17 PM. They do not simulate the entire trip. All 16 combinations use flags 1 for additional bend torque, 2 for reduced proportional gain on small errors, 4 for gyro feedback and 8 for the 78% pushback share. Mode 15 is the current controller. Mode 0 equals the December 7 class output on every sampled decision. The changed lane-change code, longitudinal logic and driver handoff were not exercised by this comparison. The comparison does not recover unlogged local edits.

## Isolating command differences

From the morning interval, in equivalent command units, with the other changes held in place:

| Configuration | Slow torque SD | Faster torque SD | Jitter torque SD |
|---|---:|---:|---:|
| Current | 34.77 | 9.08 | 7.17 |
| Remove extra bend torque | 34.77 | 9.08 | 7.17 |
| Remove small-error softening | 40.87 | 11.14 | 9.76 |
| Remove gyro adjustment | 41.10 | 10.02 | 4.55 |
| Remove 78% scaling | 36.47 | 9.66 | 7.91 |
| December 7 on today's inputs | 56.15 | 13.74 | 6.14 |

The gyro term contributed to faster command jitter while reducing slow command variation in this conditional comparison. That does not identify the originating disturbance or prove the gyro caused truck vibration. The bend term was inactive on both straight samples. It added an average 2.65, 2.70 and 3.70 units into the respective turns. Mean total inward command increases versus December 7 were 8.28, 4.60 and 12.96 units. The changes interact. Removing the boost only addresses part of the difference. On the first right and left the truck had already moved substantially inward before most extra torque appeared.

## Lane sensitivity and limits

| Turn | Camera range recorded | December 7 model | No extra torque model | No-extra cases outside envelope |
|---|---:|---:|---:|---:|
| 3:37 first right | 93.3 cm | 104.0 cm | 91.6 cm | 13/96 |
| 3:37 second right | 67.5 cm | 72.9 cm | 61.0 cm | 6/96 |
| 3:38 left | 77.0 cm | 65.7 cm | 71.8 cm | 20/96 |

These are simulated medians among retained cases. Different cases survived each test. The first right improved very little. The December 7 alternative exceeded the envelope in 31, 29 and 32 cases respectively. An invalid case means the approximate model diverged too far for interpretation. These counts are not real-world probabilities. No controller can be selected for road use from these numbers.

The sensitivity.py script uses a seven-state linear bicycle model for deviations around the recorded drive. It holds unmodeled disturbances fixed and uses a linear approximation of planner feedback fitted at about 62 mph. The bends at about 83 mph are extrapolations. It uses incremental PID equations and a recorded bend term rather than rerunning the camera model, estimator, vehicle firmware or exact source on counterfactual inputs. It tests four delays, two gains, two time constants, three tire multipliers and two feedback multipliers. Changes over 0.75 m in lane offset or 0.75 m/s² in motion are outside the model envelope. The earlier twin underestimated yaw variation. These simulations are intended to reject weak candidates. The 10 Hz logs cannot establish the effect of the missing control cycles or full driver interaction.

## Ten-second preview

The 33 plan time points extend to 10 seconds. In the CGWM plan extraction path, the near-term heading sample uses live delay plus 0.1 s smoothing and a 0.05 s model interval. That is about 0.427 s on December 7 and about 0.50 s in these bends. The heading sample is not the full visual horizon. The December 7 full-rate trace reproduces curvature extraction closely over 760 frames. Today's reduced logs lack that full plan. See [modeld_v2](https://github.com/wholesalebridgeowner/sunnypilot/blob/4fd26a0d210e934acc6f29d5cec4543aa30a8b2c/sunnypilot/modeld_v2/modeld.py), [output selection](https://github.com/wholesalebridgeowner/sunnypilot/blob/4fd26a0d210e934acc6f29d5cec4543aa30a8b2c/sunnypilot/modeld_v2/fill_model_msg.py) and [curvature calculation](https://github.com/wholesalebridgeowner/sunnypilot/blob/4fd26a0d210e934acc6f29d5cec4543aa30a8b2c/selfdrive/controls/lib/drive_helpers.py).

For the GPS test, a December 19 trace from the opposite carriageway was reversed, projected to meters, and indexed by cumulative distance. Each December 20 fix was projected onto a segment of that earlier trace. Median separation was about 19 m. No absolute coordinates are included. Velocity is from the current and previous fixes only. The preselected historical route provides an offline prior. Curvature is derived from its smoothed heading gradient. The prediction uses current speed held for the horizon and is scored against later measured yaw times vehicle speed. No December 20 future position or yaw was used to generate it. On this selected 130-second section the 10-second correlation was 0.938 and RMS discrepancy was 0.216 m/s². The first warnings preceded the three measured turns by roughly 9, 12 and 9 seconds using a 0.4 m/s² crossing. The second right had predicted peak 1.18 versus a sampled 2.17 m/s². A crossing is not the first moment that the model knew about a turn. The opposite carriageway cannot supply lane placement or exact steering commands. GPS preview is a separate offline study and is absent from the patch.

Next validation should use full-rate commands, the complete camera plan, and independently measured yaw and lane traces through comparable turns in both directions. Require a separate test of driver handoff, limits and failure behavior before considering a vehicle build. Additional preview should be evaluated against camera-only prediction on held-out same-direction roads, including exits and parallel lanes.

## Reproduce

Use Python 3 with NumPy, SciPy and Matplotlib. Run in the extracted directory. No vehicle, network or raw GPS files are required. The review check uses Git locally in a temporary folder.

```sh
export OPENBLAS_NUM_THREADS=1
python compare.py
python validate.py
python score.py
python sensitivity.py
python horizon.py
python preview.py
python plot.py
python candidate.py
```

traces.npz stores time, target, wheel acceleration, scaled error, P, I, F, output, active, saturated, speed, driver pressed, column torque, blinker, roll, learned factor, normalized sent torque, yaw, lane offset, confidence and lane-change state. Bend times are seconds relative to 3:37 PM. Other times are seconds after 9 AM. outputs.npz stores the conditional comparisons. The last 16 columns for today correspond to masks 0–15. prior.npz stores prior distance and relative heading plus time, projection, separation and speed. plan.npy stores the earlier 33-point plan test. The src directory contains selected project source files with dec and now prefixes. Scripts read derived arrays directly. No installer is provided.
