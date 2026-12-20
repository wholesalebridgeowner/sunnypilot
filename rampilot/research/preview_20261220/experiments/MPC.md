# RamPilot | December 20 | Offline MPC and In-Flight Comp 2.0

Neither controller improved lane holding during the 9:16–9:19 AM Central weave. Keep both offline. The replay uses existing derived data, without live access to the truck. See Twin.md for the underlying physics, sampling rates, eligibility rules, speed matching and scenario design.

## Rotation audit

The 31% is a deficit in within-window yaw-rate standard deviation. Mean yaw is removed separately in each 16-second window. The metric does not measure total angle turned or the response to an isolated steering step.

| Method on ten weave windows | Yaw SD in degrees/s | RMSE in degrees/s | Correlation |
|---|---:|---:|---:|
| Recorded | .21577 | — | — |
| Original physics | .14893 | .12587 | .823 |
| Physics plus measured wheel angle | .17907 | .12919 | .801 |
| Command history including simultaneous output | .16769 | .10697 | .874 |
| Command history delayed at least 700 ms | .15070 | .12465 | .826 |

Seventeen other morning windows supplied the fits. Squared-error fitting shrinks amplitude when some motion is unpredictable. Even choosing the best scalar using the weave itself gives 1.1924 times the original prediction and leaves .12256 degrees/s RMS residual. Matching measured amplitude exactly requires 1.449 times and increases RMSE to .12838. A single gain correction therefore fails. The original model already undershot training amplitude by 18%. The extra shortfall on the weave reflects a change in the fitted relationship as well as unexplained variation.

Rectangular-window Fourier variance accounting places 45.58% of missing variance at .0625–.1875 Hz, 29.80% at .25–.6875 Hz, 19.39% at .75–1.5 Hz and 5.23% above. This decomposition differs from the tapered scoring bands. The measured steering wheel helped on later windows but worsened weave RMSE. Contemporaneous command history can encode feedback from motion already detected. Its apparent advantage almost disappeared with a delay, so it was excluded from the simulated plant. The data do not isolate tire, actuator, wind, sensor or road contributions. Angle arrays are route-relative timestamps and measured wheel degrees from carState aligned by the latest available observation.

## Experiment

A linear quadratic MPC estimates lane offset, lateral speed from successive camera samples and bias-filtered yaw times speed. It projects 2.5 seconds ahead, optimizing five half-second blocks at 10 Hz. The state includes a seven-sample queue of relative commands already sent. The first action is computed from the pre-solved unconstrained least-squares problem. Activity weighting, clipping and slew shaping are external to the optimizer. In mode 2 the queue input is zeroed while the future delay remains. Mode 0 preserves the recording. Mode 1 includes pending steering.

The additive version can ask for extra steering. After observing that failure, I restricted the second version to opposing at most 40% of the latest sent transient relative to its moving average. That final projection can release the trim immediately. It does not constrain total torque from the underlying controller. This is an exploratory second test on the same data. The design choices are experimental. The controller augments the existing loop and does not replace the planner. The fitted policy reacts to simulated motion, with fixed road and integral residuals. There is no camera network rerun, independent lane truth or production safety validation.

| 700 ms effective response | Slow motion | Jitter | Lane range | Continuous lane range |
|---|---:|---:|---:|---:|
| Dec 7 evening at 63.25 mph | 3.64 | 2.29 | 30.71 cm | — |
| Dec 20 at 62.19 mph | 8.67 | 3.22 | 39.61 cm | 63.20 cm |
| MPC with added steering | 10.18 | 3.22 | 47.55 cm | 73.27 cm |
| MPC with ease-off only | 8.52 | 3.21 | 40.38 cm | 63.34 cm |

Motion columns use speed times yaw rate in cm/s². Medians of levels differ from median paired changes. The ease-off version changed paired slow motion by −0.25%, jitter by +0.05% and lane range by +1.44%. Without the queue, lane range rose 0.94%. Across 300, 500, 700 and 800 ms the paired median lane change was unfavorable at every delay. An alternative ridge regression using sent commands 0.7–3 seconds earlier, integrated without sideslip and run with two friction responses, gave +1.27% lane range. Neither method establishes causal vehicle dynamics.

The five 8-second assist-off clips cover Dec 11, 17, 19 and two this morning. Median ranges were 45.21 cm manual, 33.98 cm matched assist, 35.03 cm simulated ease-off and 40.02 cm additive. Speed gaps were at most 0.545 mph. Drivers cannot be identified from telemetry. Different roads and speed variability prevent ranking drivers. December 7 has only two qualifying 16-second windows. Manual and December 7 are recorded benchmarks. The simulations use this morning's assisted data.

## Reproduce

Use Python 3 with NumPy, SciPy and Matplotlib from this folder. The original scripts and outputs are retained for comparison.

```sh
export OPENBLAS_NUM_THREADS=1
python diagnose.py
python score_mpc.py
python match_mpc.py
python score_mpc.py --add
python match_mpc.py --add
python score_mpc.py --empirical
python match_mpc.py --empirical
python plot_mpc.py
python -m unittest -v test_mpc validate_twin test_replay verify_closed
```

See diagnosis.txt, mpc_scores.txt, mpc_compare.txt, additive_scores.txt, additive_compare.txt, alternative.txt and mpc_tests.txt. Score columns follow Twin.md with modes as defined above. Software tests check arithmetic and replay behavior. The next discriminating measurement is synchronized full-rate applied steering, steering angle, independent yaw and lane observations on comparable roads.
