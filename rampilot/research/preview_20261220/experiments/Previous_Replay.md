# RamPilot • December 20 model timing and In-Flight Comp

The recorded model was usually countering motion already underway. The following swing was real. Closed-loop observations do not establish what started it or how much the model contributed. Keep this implementation offline. The extended delay tests show substantial amplification in some cases.

## Evidence at about 62 mph GPS

| Slow component | Dec 7 evening | Dec 20, 9:16–9:19 AM |
|---|---:|---:|
| Time used after exclusions | 34 s | 179.6 s |
| Mean GPS mph | 62.43 | 62.27 |
| Peak lane drift speed to opposing model request | 0.5 s | 0.6 s |
| Model request to same-direction yaw | 0.9 s | 0.9 s |
| Model request to furthest opposing lane position | 1.2 s | 1.1 s |
| Camera lane offset standard deviation | 4.49 cm | 9.21 cm |
| Model request standard deviation | 0.0595 m/s² | 0.1248 m/s² |
| Normalized sent torque standard deviation | 0.081 | 0.100 |
| Yaw rate standard deviation | 0.094 °/s | 0.167 °/s |
| Learned steering delay | 277 ms | 349 ms |

The first timing comparison uses the same reduced sampling on both dates. Slow metrics use 0.06–0.23 Hz. The 0.9 s correlation lag includes the dynamics of the oscillation. It cannot be compared directly to the learned delay. The 0.1 s difference between lane drift lags is below the raw model sampling interval. Repeating December 7 with the full log gave 0.5 s and 0.9 s respectively. Interpolation cannot recover lost detail. The December 7 reference is short and differs in roads, tires and conditions.

At individual raw model samples, a reversal is a switch between requests exceeding ±0.05 m/s². On December 20 the truck still turned opposite the new request in 45 of 47 cases. The inferred lane center had moved against it during the previous half second in 43. Both line estimates agreed in 29. One second later yaw was aligned with the new request in 38. On December 7 the equivalent counts were 6, 6, 4 and 6 of 7 reduced-log reversals. The full log captures 10 reversals with 9 still turning the old way, 5 showing prior opposing lane drift and 9 aligned one second later. Counts depend on sampling and threshold. Camera estimates share inputs with the model. Lane paint geometry and detection error can affect them. GPS heading and camera rotation corroborate actual turning.

The model request and the control target had raw correlations of 0.992 today and 0.988 on December 7. Their slow waves peaked together at available resolution. The request swing roughly doubled with the lane swing. This is compatible with the model repeatedly correcting a larger oscillation. A similar amplitude ratio cannot establish identical internal controller gain. The post-controller torque swing rose only about 24%. There is no clear evidence that the torque controller generated a separate alternating request. The repeated corrections may still sustain the swing.

Both log headers identified CGWM and local edits. Source revisions were 8c0f838f3724bed2a161d0a9585658afe2837b63 and 4fd26a0d210e934acc6f29d5cec4543aa30a8b2c in wholesalebridgeowner/sunnypilot. See selfdrive/modeld/modeld.py, sunnypilot/modeld/modeld.py, selfdrive/controls/controlsd.py and selfdrive/controls/lib/latcontrol_torque.py at each revision. The planning code uses a time horizon, the controls code takes model action curvature through limits, and the torque controller combines tracking error and feedforward. The lane midpoint is an analysis signal. These logs do not expose the network's internal causal reasoning.

## Offline implementation

The local standalone branch offline/in-flight-comp-model-timing includes a detector, replay, tests, and derived data without images or GPS coordinates. No vehicle software, deployment hooks or network calls are included. Run Python 3 with NumPy, SciPy and Matplotlib in the extracted folder.

- python timing20.py reproduces timing20.txt. Output uses seconds after 9 AM Central, and lags are seconds and peak correlation. A positive lag means the second signal follows the first. Zero-phase filtering is for analysis only.
- python boundaries.py reproduces boundaries.txt at native model sample times. It checks lane midpoint, both lines, yaw and torque. Median signed columns follow the array order in the script. python onset.py uses a separate persistence definition on the controller target.
- python evaluate.py compares recorded motion, gated and ungated adaptive compensation. python -m unittest -v checks detection, resets, prefix invariance, a zero-change replay and reference weights. python plot.py renders Steering_Timing.png.
- Initial detector files document a rejected attempt. The revised detector requires alternating persistent requests with recent opposing drift and yaw. It weights compensation using the last 11 seconds of lane excursion. The weight ramps between 21 and 33 cm. These exploratory values were chosen after looking at both days. Mean detector weights were 0.14 in the reference and 0.69 during the uncomfortable stretch. They are not confidence probabilities. The detector uses the last published lane and pose, and resets for gaps, invalid state, low confidence or large turns. GPS and validity screening were prepared offline.

## Replay limitations and results

Replay uses the previous adaptive predictor trained on December 19 with a short response forecast from December 16 and 18. It scores 32 nonoverlapping 16-second windows at 60–64 mph, with high lane confidence, no driver override or blinkers, lateral assist active and low yaw. Nine are from the newly included later stretch. This is exploratory, not a blinded validation. The 36 main model settings vary gain, response delay (0.2–0.4 s), smoothing and friction. The 48 stress cases extend delay to 0.8 seconds. These are assumptions, not independent drives.

The first three numbers are median paired percent changes in speed times yaw rate for slow weave, faster movement and jitter. The last three are for commands. Frequency bands are 0.0625–0.1875, 0.25–0.6875 and 0.75–1.5 Hz. Under the main assumptions, gated motion changes were −11.46%, −5.89%, −1.02%. Ungated changes were −14.22%, −7.39%, −1.83%. All six medians decreased in 36/36 settings with either approach. This does not hold in every individual window. Only 23/48 extended cases improved all six on the later sample with the detector. The worst modeled faster movement rose 135% there. Large changes exceed the local approximation's useful range and are a failure signal.

The simulator perturbs motion around the recording while keeping the actual model requests, lane observations, integral history and external disturbances fixed. It cannot show how a changed trajectory would alter the next model request or prove the weave will stop. A full closed-loop simulation that updates the perceived scene and planner, plus full-rate target logs, is still needed to resolve that question. No candidate is cleared for road use.

## Data dictionary

today.npz, ref.npz and full.npz store time in the first column of each array. Positive motion means left. lane contains center offset cm, minimum line confidence, sign-adjusted model curvature, width m and lane-change-off indicator. pid holds requested acceleration, command, P, I, feedforward, active and signed target curvature. cs holds speed m/s and no-driver-input flag. sent is normalized steering. pose and cam are yaw rates in degrees/s. gps has speed mph, speed uncertainty and relative bearing. delay is in seconds.

morning.npz contains derived rows for replay and short-response weights. Rows contain time, speed, sent output, desired acceleration, reconstructed feedback, P, command, interpolated yaw for scoring, eligibility, lane offset, confidence, GPS mph and most recent pose yaw. training.npz holds 4,966 prior-day examples with four seconds of torque and yaw history and filtered slow steering labels at zero, 200 and 400 ms. The historical training labels use future samples. Replay inference uses past and present records only.
