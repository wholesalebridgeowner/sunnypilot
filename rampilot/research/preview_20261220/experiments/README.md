# RamPilot • Four steering experiments • December 20

No morning combination reproduced the smooth afternoon and December 7 lane range together. Keep this analysis offline. The response to a changed command is uncertain. These results cannot establish the percentage of real weaving caused by the stiffness reset.

## Startup and temperature

The 8:34 AM stationary route 465 had a saved LiveParametersV2 stiffness of 1.387239, ratio 15.083078 and a live starting stiffness of 1.0. All eight recorded segments showed zero wheel speed. The 9:02 AM route 466 saved snapshot was already 1.0 and started at 1.0. Skipping that second reset alone therefore has zero effect. The afternoon snapshot was 1.076262 and the estimator started at 1.0. The morning and afternoon comparison uses the same logged 4fd26a0 build.

A second experiment carries the pre-park difference through startup. It models convergence by adding the saved difference from 1.0 times exp(−elapsed/1200 s) to the recorded stiffness. This hypothetical decay is varied from 300 seconds to effectively permanent. It changes the steering model's interpretation of wheel angle and roll, with the slower bias component reaching feedback. It does not change physical tires or re-estimate the complete Kalman filter. With a 20-minute time constant, paired slow motion changed −0.09% and lane range +2.38%. The 48 individual scenario medians for slow motion ranged from −2.84% to +1.21%.

The Comma motion sensor started near 8.4 °C in the parked session, 27.3 °C at morning departure and 22.3 °C at afternoon route startup. Its median was 47.0 °C during the weave and 48.0 °C during the smooth stretch. This is electronics temperature. Truck, steering gear, tire and pavement temperatures were unavailable. At matched highway speeds on the morning route, the first 20 minutes had median jitter 2.57 versus 1.53 after 30 minutes. Vertical acceleration variability fell from 0.171 to 0.102 m/s². Slow motion increased from 5.58 to 8.23. Intervals differ in road and time. The broad windows in audit4.txt overlap the focused groups and are not additional independent evidence.

## Morning weave at 9:16–9:19 AM

Median levels across windows and models. Motion is speed times yaw rate in cm/s². Lane range is camera-estimated peak-to-peak travel in cm over 16 seconds. See Twin.md for the frequencies, matching limitations and vehicle assumptions.

| Alternative | Slow motion | Jitter | Lane range |
|---|---:|---:|---:|
| December 7 reference, 2 windows | 3.64 | 2.29 | 30.7 |
| Afternoon 2:45–2:50, 14 windows | 4.80 | 1.19 | 39.2 |
| Morning recorded, 9 windows | 8.23 | 3.11 | 39.7 |
| Carry pre-park stiffness | 8.25 | 3.11 | 41.5 |
| Learned torque factor and friction | 8.29 | 3.10 | 38.7 |
| Vibration-aware feedback | 8.39 | 3.12 | 39.1 |
| Adaptive response | 7.72 | 3.11 | 42.9 |
| All four with pre-park prior | 7.44 | 3.11 | 42.1 |
| All four with departure prior | 7.52 | 3.11 | 41.9 |

Medians of within-pair percentage changes differ from ratios of pooled levels. All four together on the smooth afternoon gave 4.05 slow motion, 1.19 jitter and 33.0 cm lane range. Fast command jitter rose 22.7% paired. Six of 48 afternoon scenarios met both numerical targets. Zero of 48 morning scenarios did under any combination. The model anchors external disturbances to the logs, so it is poorly suited to predicting removal of vibration by steering alone.

## Reproduction

From this directory with Python 3, NumPy and SciPy installed, run the following.

```sh
export OPENBLAS_NUM_THREADS=1
python four.py
python retained.py
python audit_four.py
```

The corresponding results are results4.txt, retained.txt and audit4.txt. The two full sweeps use the bit flags below. For subset checks four.py prints the index in the supplied modes list. The first six-mode subset and final sensitivity use [0,1,2,4,8,15]. Mode zero is always recorded.

- 1 applies the stiffness prior described above.
- 2 substitutes valid filtered acceleration factor and friction for the fixed 2.0 and 0.05. The torque offset and existing bend contribution are left alone.
- 4 attenuates fast changes in the reconstructed gyro contribution by up to 55% as the causal vertical disturbance estimate rises.
- 8 adapts transient command strength within ±18% using smoothed recent response per command. This closed-loop association is not a measured actuator gain.

The 48 scenarios combine delays of 300, 500, 700 and 800 ms, two command gains, two response constants and three physical tire multipliers. They reuse the same samples. The replay propagates changes through a linear single-track model and a fitted driving-policy approximation. It approximates incremental integral, friction and proportional responses. It holds unmodeled effects fixed and starts each 16-second evaluation at recorded conditions with 9.5 seconds of history. This is neither firmware execution nor a camera-network simulation. Tests include baseline reproduction, equal-prior identity and prefix consistency. Mode outputs list slow, fast and jitter for motion, lane range, then the same three bands for steering command. No on-road tuning or installation is included.

four.npz contains the first twelve columns of the derived rows documented in Previous_Replay.md, followed by stiffness, roll radians, filtered acceleration factor and friction, wheel-based lateral acceleration, vertical acceleration, torque validity, motion sensor temperature and delay. Time is seconds from 9 AM Central. The two reported bends are outside the straight-road experiment. MPC.md and Twin.md describe the prior work.

## Reported bends on the drive home

Run python bends.py with Matplotlib. The derived bends.npz samples use seconds from 3:37 PM Central. Lane is the average of left and right line positions times −1 in the truck-relative, positive-left frame, expressed as truck offset in cm. Raw leftY is negative and rightY positive, so equivalently lane = 50 × (leftY + rightY). GPS relative bearing increased through both rights and decreased through the left. Output is in CAN units and speed in mph. Samples are held to the control time grid. Source lane estimates update at about 2 Hz. Peaks should be treated as estimates.

| Turn | Approximate time | Mean mph | Inside peak | Opposite peak after exit | Peak absolute sent command |
|---|---|---:|---:|---:|---:|
| Right | 3:37:06–21 | 82.7 | 48.8 cm | 44.4 cm | 170 |
| Right | 3:37:35–45 | 83.1 | 41.7 cm | 25.8 cm | 278 |
| Left | 3:38:28–55 | 83.2 | 47.9 cm | 29.1 cm | 184 |

No sampled saturation, driver override or loss of lateral engagement. A brief limit between reduced-log samples cannot be ruled out. This pattern warrants checking path requests and how quickly torque unwinds relative to yaw and lane position. These are observations on a different road at a higher speed, outside the validation range of the straight replay.
