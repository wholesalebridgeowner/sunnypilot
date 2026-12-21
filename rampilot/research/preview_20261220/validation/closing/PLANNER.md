# Why 89734 and 91360 disagree

Offline research for PR #65. Tested the gate from adc37f0f3 over v4 against 4fd26a0. Road cross-check from 4c70ea145. The gate and the alternatives below fail the combined comfort checks. No change to driver handoff, runtime or vehicle.

## Holding the simulated truck fixed

The planner here estimates how requested acceleration changes if the simulated truck deviates from the recorded path. Neither approximation reruns the driving neural network. Swapping just this feedback reverses both conclusions. It does not establish which prediction the real planner would produce.

Slow lateral RMS in cm, 0.06–0.24 Hz, paired perturbation replay at nominal 220 ms command delay

| 46b window | Recorded reference | Gate | Change planner only | Change play only | Delay gyro change 5 ticks only | Recompute integral freeze only |
|---|---:|---:|---:|---:|---:|---:|
| 89734 | 5.10 | 7.05 | 3.81 | 5.29 | 7.05 | 7.05 |
| 91360 | 6.10 | 8.62 | 5.62 | 6.46 | 8.28 | 8.62 |

The second planner substitutes instantaneous heading error × speed at a six-tick lag for the trailing half-second difference of offset. The latter represents movement about a quarter second older during a changing turn rate. Position gain, rate gain, yaw dependence and cadence also differ. The two traces first diverge during warm-up in planner demand, then in limited output 30–41 ms later and yaw another ~221 ms later. Only the change in command is fed into the two parallel plant tracks. There is no access to future position when calculating an intervention.

Across all 32 planner combinations, mean changes to slow RMS for 89734 / 91360 in cm

- Higher position gain alone averaged across other switches +0.73 / +0.94.
- Use instantaneous rate −0.95 / −1.68.
- Drop contemporaneous yaw term −0.92 / −1.56.
- Update every tick on a six-tick lag −0.15 / −0.43.
- Higher rate coefficient −0.94 / −0.98.

These effects interact. Do not sum them. Planner swap alone gives a different magnitude than the other simulator, which also fits the residual over the entire clip and uses different sensor and plant initialization. Neither the yaw input nor the simulated play width constitutes a direct measurement of mechanical play.

## Joint checks

At 220 ms the gate reduced slow motion on 2/4 straight stretches under the original planner and 4/4 with the swapped planner. It increased 0.75–1.5 Hz **requested torque** RMS on 4/4 and 3/4 respectively. Command jitter is a proxy. It does not measure felt vibration. On bend 56256 the peak outward exit offset changed by +3.32 cm versus −3.72 cm. At 450 ms, a sensitivity case, the gate exceeded the yaw-response envelope on 56308 at 27.34 s. We retained the failed row. Pure command delay differs from total measured torque-to-turn lag.

Eight bounded, tapered diagnostic variations on the current controller included slow error filters, partial corrections, lane offset and lane movement. None improved slow RMS without increasing peak displacement or jitter across both targets and planners. The rate variation uses the difference between current lane offset and its causal filtered value. It won 2 of the 4 target comparisons, both on 91360. On 89734 it moved peak offset from 32.91 to 39.93 cm with the original planner. Across four exits in order 56226, 56256, 56308 and 56905, outward changes were +2.97, −0.60, +9.43, +1.23 cm. With the other planner they were −0.75, −0.47, +2.44, +0.37 cm. The turn taper did not undo steering history. This is a development screen on reused stretches. Exit scores are peak signed outside offsets for ten seconds after the labeled end, not obstacle clearance.

## Road check

Claude's 4c70ea145 matched station list supplied 22 overlapping 1 km sections driven under automation on both 46d (4fd26a0) and 45f (99fe323). The reported 7.03 cm covers 25 sections on 46d. Restricting both drives to the same 22 gives 6.895 and 4.448 cm. All 22 increased. These are observations across days. Neither matched location nor similar speed controls wind, lane selection, loading or driver context.

For the same slow-band metric at 2 Hz we replayed the old steering on 46d. We used the same bend feedforward, disabled the soft proportional term and motion shift and restored the unit share. This approximates the 99fe323 straight-road configuration. The baseline's trajectory is fixed to recorded motion by construction. Close agreement on that arm checks timing and scoring only. The opposite arm is the prediction. The comparison uses the ratio of two medians.

| Comparison | Recorded newer / older | Independent planner on 46d | Planner swap on 46d |
|---|---:|---:|---:|
| All 22 | 1.550 | 0.929 | 1.309 |
| Within 2 mph, 17 | 1.691 | 1.036 | 1.419 |
| Greedy nonoverlapping 13 | 1.489 | 0.908 | 1.302 |

The original planner gets the direction on 10/22, the replacement on 20/22. Neither recovers the magnitude. Disjoint sections remove duplicated road distance, though still from the same trip pair. This comparison cannot isolate which controller change caused a difference.

### Reverse check

With 45f held fixed, the same 22 sections yielded newer / older ratios of **1.866** with the original planner and **1.289** after the planner swap. Both get the direction on 22/22. The disjoint ratios were 1.575 and 1.245. Within 2 mph they were 1.810 and 1.160. Both directions completed 110 runs each with zero envelope stops. The motion term on the older drive is an approximation from timestamped device yaw with a causal 3 s bias filter, without the complete calibrated orientation or the live controller's full history. Median absolute differences between recorded-anchor scores and supplied measurements were 0.0002 cm on 46d and 0.0901 cm on 45f.

The 0.929 to 1.866 change exposes substantial dependence on which path is fixed. The substituted planner is more consistent at 1.309 and 1.289 but still underestimates the measured ratio. Reversing the anchor changes the road disturbances, initial conditions, and available motion signals together. The yaw proxy, sensor play, local controller reconstruction, short integral history and anchoring deserve separate tests on drives excluded from tuning. Do not rank candidates for release from this replay.

## Reproduce

Run score_swaps.py and score_both.py here with NumPy for public summaries. For full replay follow README.md for the pinned local source, private rlog reader and Python path. Run scripts by absolute path with the working directory set to private scratch. Use only trusted local caches. No video, raw GPS, private paths or raw messages are included here.

1. Prepare 46b as in the parent validation folder including the extra 56905.63 bend in cases.py. Run swaps.py. The file swaps.csv covers 16 instrument switches and 32 planner combinations per target. The low mask bits 1, 2, 4, 8 replace the planner, apply play to background plus perturbation, lag the gyro perturbation, and recalculate freeze on rejoin. Masks 32 through 63 select planner-only tests. Subtract 32, then read bits 1, 2, 4, 8, 16 as position gain, rate estimator, yaw removal, update cadence with delay, and rate gain. The two endpoints must reproduce masks 0 and 1. screen.csv includes the discovery trials. exits.csv keeps the two delay assumptions separate.
2. For road replay use private matched section times. road118.txt is whitespace-delimited with newer monotonic start and end in seconds, measured newer and older slow RMS in cm, station in metres, newer and older mph. reverse118.txt is the integer newer start followed by exact older start and end. The private inputs are required to recover exact timestamps. Only relative station, speed difference and integer clip identifiers accompany the public scores.
3. Run extract_full.py 46d:0:47 from the parent, then prepare_newer.py, prepare_older.py, road_swap.py, opposite.py, score_road.py, score_both.py and recheck.py. The preparation scripts adapt the local closed.prep function to variable durations. Check that both anchors have all 22 clips. For each window use the preceding 20 seconds for plant warm-up, up to 2 seconds for controller history, and all valid control samples for integration. Current, prior and dec18 mean motion plus soft, earlier wheel without soft and wheel plus soft. The latter is a diagnostic intermediate. Treat all counterfactual trajectories as model outputs.
