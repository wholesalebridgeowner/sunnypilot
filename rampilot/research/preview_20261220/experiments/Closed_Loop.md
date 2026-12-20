# Closed-loop In-Flight Comp replay | December 20, 2026

**Result: the simulated truck kept oscillating.** The tested version often softened fast commands but allowed more travel across the lane. At 600 ms the first sample showed 60.1 cm off and 64.9 cm on. The later sample showed 53.7 cm off and 66.7 cm on. Motion jitter was essentially unchanged. The 800 ms results are especially uncertain because many trajectories exceeded the approximation's bounds. This is offline research and does not support installation.

## Reproduce
Extract into a single folder. Use Python 3 with NumPy, SciPy and Matplotlib. For speed use OPENBLAS_NUM_THREADS=1. Run these commands in that folder.

- python policy.py fits the steering-request approximation and prints diagnostics.
- python closed.py runs the two groups of 16-second tests.
- python stress.py runs the three-minute simulation and the sensitivity checks.
- python comparison.py calculates the December 7 benchmark and produces Closed_Loop.png.
- python -m unittest -v test_replay verify_closed runs eight tests, including nominal identity, response to separate lane and yaw perturbations, the delay change and the prefix check.

The corresponding saved outputs are policy.txt, closed.txt, stress.txt, comparison.txt and validations.txt. Previous_Replay.md describes the earlier fixed-request method and the derived data. Use closed.py for this comparison. No device interfaces, live code changes or uploads are involved.

## What is closed
The data are December 20 route 466 and December 7 route 433. The December 20 source available for this experiment consisted of reduced logs. We cannot produce new camera frames or execute CGWM on a changed scene. Instead the replay keeps the observed request as a reference and adds the predicted response to the change in lane position, lane velocity and yaw rate times speed. It preserves the recorded road, speed, disturbances, integral history and perception residuals. The response is a local statistical approximation. The fit describes correlations in closed-loop logs and cannot identify CGWM's causal sensitivity to a new trajectory.

The ridge fit used 814 centered observations from separate 9:13–9:15:58, 9:20–9:21:50, 9:22:32–9:23:46 and 9:24:42–9:26:14 segments. The 9:16–9:19 evaluation correlation was 0.82 with 0.081 m/s² residual standard deviation. The two later checks gave 0.88 and 0.86. December 7 gave 0.69. These are associations with single recorded requests, not independent validation of simulated trajectories. Earlier development of the compensator included today's logs.

Each step applies a fractionally delayed sent signal, a first-order response, then integrates the yaw difference into a heading difference and lateral displacement. It updates the lane estimate at the last camera sample, recalculates the next steering request from the changed state, updates the detector and adaptive forecast, and recomputes torque changes with approximate proportional, friction and feedforward response. The same imposed delay applies to the off and on tests. The 350 ms reference approximates the logged 349 ms learned value and reproduces the recording with compensation off by construction. The other delays are hypothetical, not measurements. Numerical steps are 100 ms. Fractional delays use interpolation. Lane observations were reduced to about 2 Hz and pose to 5 Hz. The simulated changes cannot recover missing bandwidth.

## Reading the output
The primary evaluation uses ten nonoverlapping eligible 16-second windows from 9:16–9:19 with 9.5 seconds of preceding history. Nine additional windows come from later stretches between 9:31 and 9:35. Matched GPS speeds are 60–64 mph. There are two available 16-second windows on December 7, with different road conditions and tires. That reference is recorded only. Lane range is peak to peak, not distance from a lane boundary. Gyro motion is yaw rate times GPS speed. The frequency bins are 0.0625–0.1875 Hz, 0.25–0.6875 Hz and 0.75–1.5 Hz.

Each delay uses 12 combinations of gain, smoothing and friction. Lag is expressed in tenths of a second. Mode 0 is off, 1 is the detector version, and 2 applies compensation continuously. Each reported percentage vector gives paired median changes across valid window and parameter combinations, ordered slow motion, faster motion, jitter, the three corresponding command metrics, then lane range. Absolute comparisons use medians of paired levels. These may differ from ratios of medians. Repeated simulations of a window are not independent observations.

Runs leaving a 0.75 m displacement difference or 0.75 m/s² acceleration difference from the recorded trajectory are flagged as beyond the local approximation. These are analytical cutoffs, not safety limits. Pair summaries require both runs inside the limits. At 800 ms only 56 of 120 first-sample pairs remained. The continuous 180-second run does not reset at window boundaries. Its extrema counts use a 0.06–0.23 Hz band and 10 cm/s² prominence. At 350 ms both modes showed 41 extrema. At 600 ms only eight of twelve settings completed in each mode. At 800 ms just one completed in each. A filtered estimate cannot establish real lane departure or road safety.

Sensitivity runs vary the fitted response strength, omit the direct yaw term, shift the nominal delay and freeze the request. Results depend strongly on these assumptions. No supported conclusion that the oscillation stops or jitter stays lower emerged.
