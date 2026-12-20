# RamPilot | December 20, 2026 | Physics-based replay

**Keep this version offline.** Adaptive In-Flight Comp softened slow rotation without reliably narrowing the path through the lane. No vehicle interface or deployment step is included.

## Highway results

Median levels in 16-second windows. Motion is yaw rate times GPS speed, a proxy for lateral acceleration in cm/s². The three frequency bands cover 0.0625–0.1875, 0.25–0.6875 and 0.75–1.5 Hz. Lane range is the maximum minus minimum camera-estimated offset from lane center, in cm.

| Run | Windows | Mean mph | Slow | Faster | Jitter | Lane range |
|---|---:|---:|---:|---:|---:|---:|
| Dec 7 evening | 2 | 63.25 | 3.64 | 2.26 | 2.29 | 30.7 |
| Dec 20, 9:16–9:19 AM Central | 10 | 62.19 | 8.67 | 3.41 | 3.22 | 39.6 |
| Same with adaptive compensation simulated | 10 × 24 variants | 62.19 | 7.71 | 3.40 | 3.22 | 39.2 |

At the best-fit effective delay, median paired changes in the morning weave were −7.99% slow, +0.54% faster, +0.04% jitter and 0% lane range. Ratios are computed within pairs before taking medians. Only 17.9% of the 240 pairs improved both lane range and jitter. Variants reuse the same drives. They are sensitivity tests, not independent trials. In 15 later windows near 62 mph, slow motion fell 15.42% and lane range fell 1.61%. Across nine slower windows near 59 mph the changes were −2.94% and 0%.

The continuous three-minute test retained 41 prominent peaks and troughs combined in the filtered motion signal (0.06–0.23 Hz, 3 seconds trimmed at both ends). Lane range went from 63.20 to 62.54 cm while its standard deviation rose from 12.03 to 12.31 cm. The plot band spans the 24 model variants at 700 ms. It is not a confidence interval.

## Manual comparison

Five 8-second windows with assist off, zero command, no detected lane change or blinker, confident lanes, GPS speeds 57–65 mph, speed range under 4 mph and absolute yaw below 1 degree/s. The first qualifying example per selected segment came from Dec 11, 17, 19 and twice on Dec 20 (9:51:59 and 9:52:54). The large Dec 19 curve was excluded. Telemetry cannot confirm driver identity.

One-to-one minimum total speed difference matching against halves of the 34 morning windows gave a maximum difference of 0.55 mph rounded. Median lane ranges were 45.21 cm manual, 33.98 cm assisted and 36.41 cm simulated. Manual speed varied more and roads were unmatched. These short samples cannot establish which driver performed better. Keep these separate from the longer highway windows.

## Model and limits

The linear single-track model uses the Ram configuration from both drives. Mass 2,629 kg, wheelbase 3.88 m, front axle to center of gravity 1.7072 m, nominal steering ratio 16.3. Yaw inertia 9,283.66 kg m² and front/rear cornering stiffness 322,493 and 400,554 N/rad are interpreted as absolute legacy values from their magnitudes despite newer per-mass field names. These are configuration estimates. Tire relaxation length is assumed to be 0.6 m. Load, actual tire characteristics, wind and road bank were not independently measured.

Steering angle, lateral velocity, yaw rate, two tire forces, heading error and lane offset evolve at a 0.1 s step using a matrix exponential at each interval's mean speed. A 9.5 s history initializes each replay. Seventeen separate training windows fit sent command to demeaned measured yaw. Effective lag 700 ms, steering time constant 200 ms and handwheel gain 0.06382 rad per normalized command. A 600 ms lag with 350 ms time constant fit almost as well. These closed-loop estimates absorb omitted effects and cannot establish physical actuator delay or replace the onboard delay estimate.

On the held-out weave, command-driven yaw correlation was 0.823 and RMSE 0.126 degrees/s. Predicted yaw standard deviation was 0.149 versus 0.216 degrees/s measured, 31% low. At lower speeds it was 48% low. Reduced logs supply roughly 10 Hz control, 5 Hz gyro and 2 Hz camera data. Interpolation cannot recover missing high-frequency motion. The lane estimate is camera-relative and is not independent ground truth.

The closed-loop replay anchors the baseline to the recording, then propagates changes through the physics and a fitted approximation of the driving model. It feeds changed lane position and yaw back into the requests. It does not rerun the camera network. The integral residual and recorded external disturbances remain fixed. The adaptive controller estimates pending response from command history and blends near and farther forecasts using slow motion and noise. A separate detector activates compensation during repeated swings.

Only incremental changes are delayed. The grid covers 300, 500, 700 and 800 ms, two gains (including 0.092 to stress stronger response), two time constants, two friction responses and three stiffness multipliers (0.8, 1, 1.2). Departures of 0.75 m or 0.75 m/s² from baseline are outside the analysis envelope. The next calibration priority is independent high-rate steering angle, applied torque and yaw data to separate actuator response from tire response before tuning for lane recovery.

## Reproduce from the included derived data

Use Python 3 with NumPy, SciPy and Matplotlib in the extracted directory.

```sh
export OPENBLAS_NUM_THREADS=1
python physics.py
python score_twin.py
python match_twin.py
python twin_plot.py
python -m unittest -v validate_twin test_replay verify_closed
```

See physics.txt, twin_results.txt, matched_twin.txt and twin_tests.txt for saved output. Lag is in tenths of a second. Mode 0 is recorded, 1 adaptive with detection, 2 always enabled. The seven change columns are three motion bands, three command bands and lane range. Manual rows show mph, lane range and the three motion bands. extended.npz extends the earlier morning data. twin_data.npz supplies lane observations and manual windows. Prior experiments and their assumptions are preserved in Attenuation.md, Closed_Loop.md and Previous_Replay.md. The scripts start from derived arrays, without raw route files.
