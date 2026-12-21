# Why does the Ram move inside before bend assist starts?

Offline development evidence for PR #65. No runtime changes. Route 46b (4fd26a0d) and December 7 route 433 (8c0f838f) both reported local edits.

**The early movement precedes supplemental torque. The model already plans some movement inward, but that only explains part of the camera observation.** Starting position matters. All three complaints start outside the center, while six of eight December 7 controls start inside. Some of the initial motion is recovery toward center.

## Common 1.2 seconds after sustained model demand

The controller followed the raw model action very closely. Mean absolute differences were below 0.001 m/s² in each pre-boost interval. The model calls for turning before the gyro reaches the same threshold. The mean measured turn during entry is below demand on all three. Comparing simultaneous means during a ramp cannot identify gain or delay.

| Central anchor | GPS mph¹ | Model / yaw × speed (m/s²) | Gyro threshold lag | Inward movement | Offset at boost onset |
|---|---:|---:|---:|---:|---:|
| 15:37:06 R | 82.6 | .458 / .441 | .35 s | 13.6 cm | 10.9 cm inside |
| 15:37:35 R | 83.2 | .552 / .354 | .51 s | 17.9 cm | 7.9 cm inside |
| 15:38:28 L | 85.0 | .389 / .289 | .26 s | 19.1 cm | 25.8 cm inside |
| Dec 7, eight entries, medians | ~80 | .510 / .389 | see CSV | 1.0 cm | no boost |

¹ GPS mean over each pre-boost interval (1.23–1.71 s), 1.4 s on Dec 7. Other movement and acceleration comparisons use the common 1.2 s. Before boost, lane position went from 10.8 cm outside to 10.9 inside, 10.0 outside to 7.9 inside, and 3.2 outside to 25.8 inside. The December 7 sample covers 78.8–82.1 mph and different roads. The two December 7 right entries starting outside moved outward 7.4 and 7.6 cm. No equivalent outside-start left entry. These are descriptive controls, not matched causal estimates.

## Where the model planned to go

Average of the first 0.2 s of plans, evaluated 37 m down the road (roughly one second). All evaluation points precede boost. Positive means inward. The first two columns are changes relative to the estimated lane center. The last two are displacement relative to the truck's initial tangent, in the same units.

| Entry | Planned lane shift cm | Later camera shift cm | Plan from tangent cm | Yaw integration cm |
|---|---:|---:|---:|---:|
| First right | 1.6 | 12.2 | 18.6 | 16.4 |
| Second right | 5.6 | 14.8 | 17.3 | 13.2 |
| Left | 7.3 | 16.0 | 6.3 | 17.4 |

Median camera shift minus planned shift was +9.2 cm versus −3.8 cm on December 7. On the rights, measured yaw alone does not explain the apparent excess. Check changing estimates of lane geometry, initial velocity direction, road bank and sideslip before blaming torque. On the left, the yaw reconstruction also goes farther inward than the initial path. Later model updates can change that path. This is consistent with a real trajectory discrepancy, not sufficient to attribute it to a controller term. A 0.15° heading discrepancy alone corresponds to about 10 cm over 37 m. Camera lines are estimates, not surveyed ground truth.

## Reproduction and limitations

Use an empty scratch directory. Put the matching cereal reader on PYTHONPATH, set RAM_LOG_READER to its module name (default read, function read(filename)), and RAM_LOG_DIR to the raw data directory. Use filenames r46b_84 through r46b_88 and r433_192–194, r433_199–206. Run extract.py then score.py with Python and NumPy. Raw device data stays out of Git.

- Join controlsState at 100 Hz to modelV2 by lateralPlanMonoTime exactly. Use latest available livePose and carState. Check valid assistance, override, turn signals, saturation, lane-change state and lane confidence. Reconstruct BendStrength from the pinned source with prior history. No boost on December 7.
- Anchor is Central seconds after midnight, sign +1 left or −1 right. Trigger is the first 20 consecutive cycles at or above 0.30 m/s² inward model curvature × vehicle speed squared within the search window. Gyro lag is the difference of analogous crossings, not actuator delay. Negative lags indicate motion already present. Exposure timing uses timestampEof. The 20 Hz signals remain 20 Hz even when reused by controls.
- Compare modelV2.position and the midpoint of the two inner lane lines at equal forward distance. Match subsequent camera frames via integrated GPS speed. For gyro37 integrate livePose heading along that distance assuming zero sideslip and aligned axes. The model path and action are separate signals. No future data enters the model request. Later samples only score the forecast.
- summary.csv includes fixed-window fields ending in 12, starting-frame forecasts, and variable-window means through boost onset or 1.4 s. lastHalf fields cover the last 0.5 s of that variable window. trace.csv gives 200 ms means from 2 s before each trigger. Command and boost are equivalent units on a 350 scale, can is reported downstream output. Offsets are centimeters and yaw rate is degrees/s.
- Claude: verify projected lane geometry against later camera frames and independent road references. Codex: reconstruct initial heading and velocity direction, then separate queued commands from revised model requests. Match speed, direction, approach offset and curvature on held-out drives. Keep the tire change labeled OEM-size 20-inch, model unconfirmed. Do not infer a tire cause or tune from these three cases.
