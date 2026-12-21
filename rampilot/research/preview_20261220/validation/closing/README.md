# Closing gate review | offline only

Independent follow-up to PR 65 comment 7917452875. Candidate adc37f0f32c54e0c68b0892c0772425af1edd385, v4 7aefb8a22, current comparator 4fd26a0. No release recommendation. The candidate merits more study. The claim of uniform improvement across bends and delay assumptions is unsupported.

## Reproduction

The unmodified nextgen8.py now and s46b output lines matched Claude's published results. The headline 4.46 → 3.09 cm slow weave is on 33 winter windows from 45d/45f/462. The Dec 7 value 3.12 uses that older controller on the simulated winter truck. It is not the measured Dec 7 drive. On 28 windows of 46b, the simulator gives 5.23 → 3.91 cm. The 24/24 stress claim is a comparison of aggregate scores across eight variants × three datasets. It does not count individually improved stretches.

The gate measures whether estimated lateral acceleration is approaching requested acceleration. It has no direct lane-center input. It can give a different answer from asking whether the truck is moving toward lane center. Current share versus stock also depends on v4's speed fade. The 27% fitted response difference does not prove a tire-only cause or establish the correct control gain. Multiplying an aggregate torque ratio by an estimated response gain is not a measurement of torque or a phase-aware displacement calculation.

The supplied nextgen8.py vector expression lacks the implementation's reset above 20 m/s³. crosscheck.py substitutes the pinned ClosingGate.update and p_share functions into that expression, retaining the simulator's other controller approximations. The 46b median slow result still rounds to 3.91. Of 28 windows, 25 improve on this metric versus current. Against v4, requested-command RMS at 0.75–1.5 Hz increases on all 28 and simulated yaw × speed in this band increases on 26. Against current, those counts are 10 and 12. These are different comparisons. Neither is an occupant vibration measurement.

On 11 bend windows, median peak outward exit offset changes from 14.14 to 13.30 cm versus v4, using the pinned gate. Three individual exit scores increase, including clip 4 (zero-based), 10.37 → 16.61 cm. The simulator defines exit by declining filtered demand. This score is not measured clearance. The earlier summary about one centimetre describes selected aggregate statistics only.

## Matching both harnesses

We tested the same preselected 46b windows, with 2 s controller lead and 30 s score intervals. Four complete windows are primary. Numbers below are slow-band offset RMS in cm at 220 ms nominal simulated command delay.

| Monotonic start | Claude model current → candidate | Independent model current → candidate |
|---|---:|---:|
| 89734 | 5.30 → 4.01 | 5.10 → 7.05 |
| 91114 | 8.92 → 5.30 | 9.65 → 6.12 |
| 91300 | 6.65 → 4.28 | 7.60 → 5.66 |
| 91360 | 5.95 → 5.13 | 6.10 → 8.62 |

Claude's model improves 4/4, the independent model 2/4. At a hypothetical 450 ms, the two counts are 4/4 and 0/4. Neither delay is a measured pure transport delay. Six missing samples in the private prepared inc timeline at 89780.721–89780.772 invalidate 89764 for this direct comparison. The matched arm includes it as a sensitivity case only, filling those samples from preceding values in memory. Its results are 7.27 → 5.78 vs 8.11 → 9.44. The underlying full records remain separate. No owner files were repaired or overwritten.

The two simulators use Dahl friction and wheel play. The key differences still outstanding are how they anchor the predicted path, model the planner, initialize controller state, process feedback and account for the unmodeled part of recorded motion.

* Claude's harness fits a trim and adds the recorded residual back at each step. It smooths recorded yaw with a centered window. It recomputes the residual for a different plant unless explicitly frozen. Its current trajectory can depart from the recording. These are retrospective scenarios, not causal predictions of unseen disturbances.
* On the 28-window set at 450 ms, recomputing residuals gives 5.58 → 4.05 cm. Keeping the 220 ms residual calibration fixed gives 6.57 → 4.57. A separate planner slope sensitivity at 450 ms gives 5.95 → 3.90. Neither isolated change reverses the advantage in that harness.
* The independent harness computes the difference between two simulated responses and adds that difference to the recorded path. Current is exactly reproduced by construction. Its initial state uses 20 seconds of preceding recorded commands and bank for the warm cases. It uses native control timestamps, three integration substeps, two independently rate-limited command histories, the actual gate and candidate torque class in the research adapter, and a highway proxy for the v4 blend. It does not emulate the complete fault and re-entry state machine. The same test repeated after packaging matched all 112 original rows byte-for-byte.
* Both use recorded road context. Neither recreates the full camera model in the altered trajectory. The independent slow score uses the control grid while Claude's uses a smoothed 2 Hz sample. Rescoring both at 100 Hz and re-anchoring the Claude model to its recorded path (delta100) still gives 4/4 vs 2/4 at 220 ms and 3/4 vs 0/4 at 450 ms. The 100 Hz matched reference slow scores agree within 0.03 cm. The discrepancy survives this control. Next isolate planner timing and validate actuator response on a separate drive. No individual clearance guarantee follows.

The missing gain in star_review/metrics.py is real. Its shift loop iterates gain without multiplying the input by it. That affects the short impulse estimates. Do not transfer that error to loop/closed.py, which multiplies by gain. The fixed ratio there is also not route-specific, and the delay index includes a control tick. Neither flaw proves which controller wins.

## Reproduce

Use separate private scratch directories. No Git checkout for a device is required. Python 3.12, NumPy and SciPy. The CSVs and test_closing.py are public. Run python test_closing.py here to check the reported medians, tail and matched split. Full reruns require private owner recordings.

1. Use the pinned adc37f0f3 research package in a separate scratch tree and follow its REPORT.md section 15. Set RAMPILOT_REPO to the extracted source tree and include its selfdrive/controls/lib in PYTHONPATH. Place both pinned pose modules in the simulator directory and the supplied private inc files under its sibling q directory. Run crosscheck.py by absolute path with the simulator directory as current working directory. Use only the reviewed source revision. This adapter executes its local Python functions in memory.
2. For paired.py use the parent validation instructions to create local caches. Include the parent validation directory, loop directory, preview root, owner reader and pinned candidate lib directory in PYTHONPATH. Run paired.py from that private cache directory. Use only locally generated pickles.
3. crosscheck.csv arm 1 = current, 2 = v4, 4 = combined. lag in nominal 10 ms ticks. exact = pinned gate within the supplied simulator, fixed = frozen trim and residual, planner = alternate planner slopes. obs and paired are recorded and re-anchored slow RMS. slow100 and delta100 use the 100 Hz grid without and with subtracting the reference deviation, respectively. baseline_err is RMS of simulated current deviation. disp is maximum absolute simulated path deviation in metres. cmd is request jitter in 350-scale units and yaw is jitter in m/s². NaN exit or entry means no qualifying phase. paired.csv uses the parent stress definitions. startF is the starting modeled friction state. plus and minus initialize at opposite slip bounds before warm-up. No simulated envelope stops occurred in this 112-row subset.

See [planner swaps and road validation](PLANNER.md) for the follow-up on 89734 and 91360.
