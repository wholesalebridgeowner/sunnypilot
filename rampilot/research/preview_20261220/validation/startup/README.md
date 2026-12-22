# December 22 startup and rapid-motion review

Offline only, revision 59f3892f8c. Keep the existing initialization. There is no validated persistence change here. Losing a learned value at startup is real. It does not explain the reported comfort difference by itself.

## Startup audit

Decoded the serialized LiveParametersV2 in initData and the first and last valid published messages in 119 Q segments. All four routes end with endOfRoute. Repeated initData inside a route contains a snapshot of startup and cannot establish the most recent disk write.

| Route | Cached | First | End | Assisted 62–81 mph median |
|---|---:|---:|---:|---:|
| 46f | 1.00000 | 1 | 1.14823 | 1.14398 |
| 470 | 1.14823 | 1 | 1.06103 | — |
| 471 | 1.06103 | 1 | 0.99719 | — |
| 472 | 0.99719 | 1 | 1.15642 | 1.03254 |

Three adjacent transitions matched the prior endpoint for stiffness, ratio and average offset within 0.00001. Ratio and average offset matched first publication. First stiffness standard deviation was 0.00050 throughout, including after cached standard deviation 0.00683 on 472. See paramsd.py lines 221–260 for the non-replay overwrite and debug-only handling of filter state. The startup wet-road rationale remains relevant.

472 last assisted highway stiffness was 1.03373. Segment 41 ended 1.03269. Segments 42–44 ended 1.12212, 1.16679 and 1.15642. Segment 43 had no lateral assistance, maximum sampled speed 41.4 mph. Segments 45–47 were stationary. The estimator's activation uses speed >1 m/s, absolute wheel angle below 45 degrees and gear other than reverse. It can learn while the driver steers. Q samples associate time intervals, without identifying the triggering sensor update. No following boot was available to establish the saved value.

## Sensitivity, separate from measurement

Using the actual Ram parameters and opendbc vehicle_model.py, the wheel-angle term at fixed speed is proportional to 1 / [steerRatio × (1 − slipFactor × speed²)]. At unit stiffness the slip factor is about −0.00043229. The immediate 472 change 0.997187 to 1 at 75 mph increases the angle term by 0.092% holding ratio fixed. This is a static sensitivity. It cannot predict controller output or cumulative learning. An illustrative +0.1115 stiffness perturbation at recorded angles, roll, speed and ratio changed the modeled wheel acceleration magnitude by an absolute difference of 0.0146 m/s² at the 95th percentile on 472 at 75–81 mph. No shifted state is fed into a vehicle.

Assisted, no-press, no-signal 75–81 mph Q samples with valid pose inputs

| Drive | Ratio | Stiffness | Filtered torque factor |
|---|---:|---:|---:|
| Dec 7 available subset 433 | 15.762 | 1.017 | 1.508 |
| 462 | 14.732 | 1.074 | 1.582 |
| 46f | 14.264 | 1.144 | 2.020 |
| 472 | 14.736 | 1.033 | 1.845 |

These are descriptive medians, different roads and builds. useParams was false in these samples. controlsd.py requires that flag for general live torque parameter updates. Bend feedforward consumes the factor separately subject to checks and a threshold. Neither sampled value alone establishes applied gain. Firmware, grip, load and temperature effects remain unresolved.

## Guarded diagnostic

shadow.py returns only stock or manual review. It never supplies a steering value. chain.py separates highway references from endpoint values and records no qualified highway reference on the two short intervening drives. All routes remain stock because independent evidence for grip and unchanged conditions is unavailable. Five unit tests cover missing evidence, bad values, adverse indications, configuration change, stale and low-information history. An annotation can only add uncertainty. No ntfy service or button is connected. No EKF counterfactual, closed-course validation or deployment. An eligibility test does not establish handling safety.

## Full-rate 46f

41 R segments were present (0–7 and 15–47), including the highway section. On the later drive 472 only 0–15 had R data at this snapshot. No full-rate morning comparison is claimed. A separate screen selected 22 non-overlapping 20 s periods of 46f, mean 77–81 mph, instantaneous 75–83, active, no steering press, signals or lane changes, inner line probability at least 0.5 and absolute two-second mean yaw × speed at most 0.3 m/s². This differs from the earlier Q-window definition.

Split by median raw vertical RMS at 0.35–0.8 Hz, 11 per group. Median 0.75–1.5 Hz bus echo RMS was 7.37 vs 11.77 command units. Pose yaw RMS was 0.0574 vs 0.0948 deg/s. Raw gyro RMS was 0.0854 vs 0.1306 deg/s. Sensor axes follow locationd.py. Device-axis pose is not a fully calibrated vehicle-frame reconstruction. Vertical motion is a proxy, not a road classification.

Using past values only for predictor inputs, a ridge regression predicts causal bandpass-filtered signals 100, 250 and 400 ms ahead. Four contiguous test blocks. At 250 ms adding raw gyro history to the remaining histories reduced prediction RMSE for bus echo 18.0% and 21.1% in the lower and higher vertical groups. Adding echo history for raw gyro changed error by +0.15% and −0.07% in improvement units. Training only on earlier blocks gave 17.4% and 22.9% vs −0.59% and +0.81%. Groups and window inclusion are retrospective. They do not enter the predictor. Conditioning on desired acceleration and other sensors can hide mediated effects. Filter lag, sensor latency, aliasing and the feedback loop prevent causal attribution. These observations support a reactive component. They do not identify individual unnecessary corrections or exclude command-induced motion.

## Reproduction in private scratch

Use Python with numpy, scipy, pycapnp and zstandard. Put this directory and its parent on PYTHONPATH and set SCHEMA to the matching cereal folder including imports. Set QB to the private comparison root with ql/00000433--N and ql/00000462--N. Use the same route subsets (433 Q segments 191–246 where available, 462 Q 0–84). Put original local logs in private65/ROUTE/N and set RAM_LOG_DIR to that absolute private65 folder, RAM_LOG_READER to reader. Create startup162 and recheckB under scratch.

From scratch run audit.py, summary.py, chain.py, shadow.py, extract.py and physics.py. From recheckB run full.py, rapid.py 46f, timing.py and timing.py --forward. Keep intermediate telemetry private. Timing columns identify target, added variable, horizon in 50 ms units and percent RMSE reductions in the two groups. Signal indices 0, 1 and 2 are bus echo, raw gyro and vertical acceleration.
