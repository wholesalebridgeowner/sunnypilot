# Independent Ram response review | PR 65 | December 21

**Hold all candidates.** The newer drive has more slow movement relative to the lane lines. Some of that motion is physical. The data do not establish a 53% increase in actual sideways travel or a single root cause. A controller that makes the middle of a turn look better can cut in earlier, overshoot on exit or increase straight-road weave.

Reviewed c994941fc, 5d1deea20, 1b28fbca7, fa0ad556c and the logging handoff ecbc65503. Offline research only. No vehicle changes. Separate from Claude's development and from PR 66.

## What reproduced

* Re-ran the entry, pinned StarPilot, hybrid, loop and scan packages. All 11 entry scores, 451 entry trace rows, 33 generic policy rows, 159 hybrid rows, 21 attribution rows, 179 main loop rows, 16 extra cases and 23 pairs agree numerically. Across 23/20/79 scanned straights the largest roundoff was below 3e-14. The earlier exploratory initial.csv is superseded and excluded.
* Original 22 speed pairs, December 20 afternoon (46b) versus December 7 evening (433). Slow camera offset RMS 5.669 vs 3.703 cm, +53.1% ratio of medians, 19/22 higher. Slow output 16.68 vs 19.12 CAN units, 5/22 higher. These are 30 s windows at 57–88 mph, matched within 2 mph, not 22 independent roads. Only one other pair is from the morning drive 466 in the original pooled file.
* Native press check on the 14 pairs with full logs on both sides removes 46b/89764 ↔ 433/581301 because of a brief press on 433 at 581313. The separate 46b/89824 exclusion stands (press at 89825.027). At 20 Hz with modelV2 and returned torque, the other 13 pairs have 6.10 vs 3.89 cm slow RMS, 12/13 higher, and 16.51 vs 19.56 units slow torque, 3/13 higher. Median command jitter 6.95 vs 5.76. **Absolute** lane RMS 12.92 vs 16.73 cm, peak 27.25 vs 27.69. Distance from center includes sustained bias. Slow oscillation measures a different symptom. The similar peaks do not certify clearance.
* Five manual 8 s clips matched for speed in match_mpc.py --add reproduce 45.21 vs 33.98 cm lane range, with different roads and no comparable autonomous command history. No driver ranking.
* Original nominal half hybrid inward peaks on three development bends fell 48.88→46.24, 43.51→27.55, 49.76→34.47 cm. Three of five 46b straights worsened. At 650 ms full strength failed all six bends (four offset and two yaw envelope exits). Those stops are simulation failures, not measured departures.

## Camera, physical motion and startup

sway.csv keeps the published pairs (original), a fresh assignment using car speed (speed), and a location screen (road) separate. The latter two use Hungarian matching per drive. The GPS check requires three ordered locations at seconds 2/15/28 each within 200 m and speed within 2 mph. Locations stay private. These checks are retrospective. The only qualifying road pair in these pools is 46b/91084 vs 433/582390, approximately 68 vs 66 mph. Camera 8.99 vs 6.20 cm, yaw equivalent 12.50 vs 6.17 cm, alignment cosine 0.86 vs 0.91. One pair cannot disambiguate tires, lane choice, wind or traffic.

For **the same original 22 pairs**, linear detrend, Hann weighting and 0.067–0.233 Hz bins give 6.15 vs 3.23 cm camera RMS (19 higher), 7.54 vs 6.27 cm yaw equivalent (15 higher). Dropping the lowest bin gives 5.31 vs 2.84 and 5.67 vs 4.23 (18 and 17 higher). Same-band camera/yaw alignment cosine 0.765 vs 0.483. Width motion also rose 2.27 vs 1.71 cm. These tapered estimates differ from scan.py's rectangular spectrum. Dominant frequency in both clean full-rate sets is typically 0.10 Hz, a 10 s cycle. matched.csv gives individual signed phases relative to camera offset, not a common dead time.

The physical proxy divides detrended speed × yaw by negative angular frequency squared. Straight screening and detrending suppress broad road curvature and constant bias. Residual road curvature, sideslip, gravity, timing, line estimation, leakage from adjacent frequencies and the very short windows remain. Direct device lateral acceleration aligns poorly (median cosine 0.17 on 46b, native correlation with yaw × speed 0.06). No independent accelerometer delay or ground-truth position is established. Do not integrate that channel as if it were calibrated world acceleration.

Native 462/84 last valid → 463/0 first valid confirms stiffness 1.3714066 → 1.0000000 while ratio stays 15.2425604. First valid arrives 0.822 s after the first parameter sample. Reduced 464/105 → 465/0 gives 1.3872391 → 1.0000, ratio unchanged 15.0830784. 467 has no valid estimate. 466 and 46b are separated by several very short starts. 433 begins here at segment 191, so its startup is unknown. See boundary.csv (full) and warm.csv (reduced). Ends are last available publications, not persisted bytes.

At ecbc65503, selfdrive/locationd/paramsd.py lines 252–255 explicitly force 1.0 outside replay even after successful retrieval, accounting for changing road conditions. selfdrive/controls/controlsd.py lines 103–105 use stiffness and ratio. Do not treat a replay that restores saved stiffness as a fresh live start. No evidence here justifies overriding that reset.

First sampled speed over 25 m/s and stiffness then / ten minutes later / last valid:
* 462 at 21.85 min, 1.055 / 1.069 / 1.371
* 466 at 10.05 min, 1.008 / 1.012 / 1.076
* 46b at 4.74 min, 1.016 / 1.023 / 1.222

Only one 46b speed rematch falls before minute 30. In the other 21, median stiffness 1.069, tapered camera 5.72 vs 3.18 cm and yaw equivalent 6.89 vs 6.37 cm. The road match is at minute 110.66. Warm-up alone fails to explain the late symptom. Timing of convergence and the effect of the reset remain unidentified. 462 has seven speed rematches (6.32 vs 5.34 cm camera), 466 three (10.43 vs 5.34), neither with road matches. The 462 pool uses separate segment screening without the original 37 s yaw shoulder. December 15 tire change is a time marker. Exact tire specification, pressures, road temperature and causal effects are unverified.

## Response and prediction

167 full segments, 433/191–246, 462/29–84, 46b/77–131. Builds 8c0f838f37, 48cb508a02, 4fd26a0d21. Separate boundary checks include 463/0 and short starts. Full-rate morning 466 unavailable. The analyzed periods do not cover every drive.

Times below are **different measurements**. Do not add the rows.

| Signal | 433 | 462 | 46b |
|---|---:|---:|---:|
| Changed, rounded carControl request matching sendcan, median ms | 5.75 | 5.76 | 5.58 |
| sendcan to matching 8-byte src 128 echo, median ms | 7.45 | 7.09 | 7.18 |
| Learned lateral delay median ms | 274 | 380 | 343 |
| Echo to yaw band peak ms | 550 | 750 | 600 |
| Estimated steering ratio median | 15.78 | 14.75 | 14.45 |
| Stiffness median | 1.017 | 1.074 | 1.074 |

native.csv uses changed matching requests, excluding many limited transitions. Echo matching uses the nearest unused identical payload up to 100 ms earlier. 163346/163362 sends matched on 46b. Unmatched samples are not proof of loss. Echo timestamps are host observations. They do not measure rack torque.

timing.csv uses 20 s blocks with bidirectional offline 0.18–0.70 Hz filtering, never prediction inputs. On 46b echo→wheel peaked at 950 ms with weak correlation 0.37, wheel→yaw at 100 ms (0.46), echo→yaw 600 ms (0.78). A different increment fit to 46b gives a 100 ms wheel input shift plus 400 ms relaxation, wheel→yaw 50 ms plus 100 ms relaxation, and direct echo→yaw 250 ms plus 100 ms relaxation (plant.csv). The fits disagree and several hit the search grid edges. The wheel proxy rescales steering angle by speed and learned ratio. Stage gains and delays are descriptive, not independently identified hardware constants. Heading integrates yaw, with about 700 ms band phase shift on 46b. Heading→lane peaks near the search edge at 1400 ms. Torque→lane even peaks at negative lag. A controller reacting to position makes raw cross-correlation unsuitable for estimating transport delay.

The supplied main twin's yaw SD is 0.14893 vs 0.21577 deg/s, −31.0%. In diagnose.py, 45.58% of the variance deficit is in the first three nonzero frequency bins. Rescaling to match SD worsens RMSE from 0.12587 to 0.12838 deg/s. A fitted finite impulse response with recent taps improves to 0.10697, but removing the seven newest taps gives 0.12465. Those recent commands encode feedback from motion already underway. A fixed gain and lag miss variation, and the recent-tap advantage cannot be interpreted as immediate actuator response.

New causal prediction layer in identify.py trains only on 433, using two seconds of history with backward joins, train-only normalization and ridge regression. Forecast error is scored only where complete labels survive. Eligibility includes future validity for scoring, not feature construction. Overlapping windows are not independent. Times are host publication, without a separate receive clock. Model camera EOF age at eligible 46b samples is 53/78/99 ms (5/50/95%). Score axes are integrated heading, small-angle yaw path relative to initial tangent, and camera lane-offset change. The path neglects lateral velocity. Lane labels are not surveyed coordinates.

| 46b forecast | Heading RMSE | Yaw path RMSE | Lane RMSE | Hold lane offset |
|---|---:|---:|---:|---:|
| 0.5 s | 0.054° | 0.90 cm | 3.00 cm | 4.12 cm |
| 1 s | 0.112° | 3.35 cm | 5.05 cm | 6.78 cm |
| 2 s | 0.272° | 13.72 cm | 9.90 cm | 11.04 cm |

At 1 s on 46b, state alone gives 0.148° heading RMSE, adding sent/requested torque and integral gives 0.119°. Adding lane geometry brings lane error from 6.39 to 5.02 cm. Adding plan and controller demand yields 5.05 cm, a small loss. Straight/bend subsets by current demand give 4.58/7.35 cm. On 462 the complete model gives 5.51 vs 7.52 cm persistence. The new 46b one-second yaw-acceleration SD ratio is 0.878. This is a different target and dataset from the earlier 31% deficit.

At 0.5 s on lower-demand 46b samples, adding wheel, yaw and lane history to plan history improves future plan RMSE by 6.6%. Adding plan to torque history worsens future torque prediction 27.2%. Plan improves yaw prediction 21%. These conditional fits transfer imperfectly. They support a feedback interaction without isolating the model, gyro, PID or tires as the initiator. See direction.csv.

At 288 eligible 46b zero crossings including returns to zero with aligned yaw, residual rotation before yaw changed sign or one second elapsed was median 0.024°, 90th percentile 0.390°. Yaw-path displacement 0.20/11.79 cm, signed camera change 0.05/4.59 cm. Duration 0.20/1.00 s, right-censored. After a half reduction, 766 events, 0.015/0.555°. Prior side must reach 0.06 normalized within 0.5 s and events of each type are spaced at least one second. This includes existing curvature and subsequent control. The part attributable solely to commands still in flight is not observable from the reversal alone.
