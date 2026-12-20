# What the Ram still does after a correction

Offline review of draft #65 at 1eebdea6b1341e772931a4721a66ba9339c8203a, December 20. **Hold both predictive candidates.** The queued-input estimator barely changes a one-second forecast on straights and misses the bend benchmark. The combined version makes the three named bends worse in this simulator. Neither result establishes what the vehicle would do. Keep v4 separate. No runtime files, vehicle connections, safety changes or deployment.

## Observations on the priority bends

I matched the three published Central-time anchors on 46b to 433 by nearest GPS fix, carried the fractional time offset across and checked direction (heading differences under one degree, nearest distances 6.7–12.4 m). This is retrospective pairing only. It cannot establish lane identity or identical traffic, weather or tire conditions. The supplied controller bend clips are earlier, around 15:37, and separate from these checks.

Camera estimates in cm. Each pair is Dec 20 / Dec 7. Positive approach means the truck was already left. Inward is the largest turn-side offset in the first six seconds minus the three-second approach mean in that direction. Exit is the most opposite point in seconds 6–12, negative if still inside. These fixed windows avoid optimizing boundaries to reproduce a reported result.

|46b time and direction|Mean vehicle mph|Approach left|Inward movement|Opposite exit|12 s range|
|---|---|---|---|---|---|
|15:55:56 left|71.52 / 69.76|13.5 / −9.8|62.4 / 31.8|−1.2 / 57.3|74.7 / 79.3|
|15:59:39 right|74.08 / 69.00|14.4 / 23.8|45.7 / 24.6|44.7 / 33.2|79.0 / 34.0|
|16:19:44 right|54.46 / 49.76|7.4 / 1.6|33.5 / 6.3|28.7 / 24.6|54.8 / 32.4|

- The left bend has a larger inside peak despite less total travel. Entry position explains part of it. Five Dec 7 samples flagged saturation. The right transition has more travel despite a smaller starting offset. At 16:19:44, maximum 55.06 mph rules out the high-speed fade as a remedy there. Mean hypothetical v4 sensor shares on 46b were 81%, 50%, 100%.
- The latter two pairs exceed 3.5 mph using **mean controller speed over these windows**. The 31.9 cm historical right-turn figure differs by 2.1 cm here. Only three anchors were supplied in the comments reviewed. I asked for the underlying seven and exact boundaries. I cannot certify the seven-pair median, five increases, or same-speed claim. Four additional independent controls (15:55:10, 15:56:08, 15:57:29, 15:57:57) use nearby same-direction yaw peaks approximately three seconds after onset with mean speed differences below 3.5 mph. Retained 15:58:23 separately as a rejected control because 433 includes a lane change. Do not pool this set as the original seven.
- [bend_checks.csv](bend_checks.csv) includes measured confidence, overrides, saturation, and forecast errors. The camera lane center is a proxy. Its 2 Hz samples cannot measure high-frequency lane jitter or establish body clearance. The steering, pose and lane streams are held as of each 100 ms tick. Sample counts include repeated readings.

## What was measured about timing

Railway bucket inventory on Dec 20, checked twice. Qlogs 433/459/462/464/466/46b = 56/57/85/106/71/132 segments. Full logs 56 each on 433, 459, 462, none on the last three. Full coverage of the December 20 drives is unavailable. No CAN acknowledgement time or actuator current is inferred from carOutput.

Full-rate retrospective peaks in ms. Median [quartiles] among 20 s windows with correlation at least 0.5. Denominators 93 and 46 eligible windows, respectively. See [stage_lags.py](stage_lags.py) for the common grid and 0.18–0.7 Hz filter. These are **closed-loop associations**. They cannot be added as transport delays.

|Signal pair|433 evening|462 afternoon|
|---|---|---|
|Requested to reported output|20 [10,20] n93|20 [10,20] n46|
|Output to wheel angle|680 [560,800] n65|790 [663,948] n38|
|Wheel angle to pose yaw|10 [−125,80] n67|−85 [−192,−2] n38|
|Yaw to raw lateral acceleration|−40 [−115,20] n79|−100 [−130,−70] n39|
|Output to yaw|560 [500,620] n92|675 [590,735] n46|
|Yaw to camera displacement|1600 n8|1600 n13|

The last row hits the search boundary. Integration, road curvature and the camera reference confound it. Angle quantization, filters, sensor clocks and bank/gravity can invert apparent order. A negative peak cannot establish reverse causation. The 10 Hz [reduced-rate comparison](reduced_results.csv) puts output-to-yaw at 0.8 s [0.7,0.9] morning and 0.6 s [0.5,0.7] afternoon. Request-to-output flips between zero and one sample. The 433 reduced median is 0.7 s versus 0.56 full rate, with different windows. Timing precision and window selection matter.

|Route|Learned ms|Steering ratio|Stiffness factor|CPU °C|
|---|---:|---:|---:|---:|
|433|275|15.93|1.017|64.2|
|459|357|14.31|1.108|67.8|
|45f|367|14.72|1.015|67.7|
|462|379|14.74|1.073|62.6|
|464|364|14.99|1.332|65.0|
|466|350|14.68|1.073|66.2|
|46b|361|14.63|1.070|63.8|

These are drive medians. The Dec 15 tire change coincides with multiple changes. No tire temperature, pressure, pavement temperature or equivalent road-load control. CPU temperature cannot isolate tire effects. The learner is a separate input to plan evaluation. In 4fd26a0 paramsd.py the stiffness initial value resets to 1.0. The earlier restart audit on research/ram-rear-radar-offline (10776457c) reports 37 starts matching saved delay and +15.70 ms across 35 boundaries. That alone cannot explain the 86 ms median difference. A single fixed lag or an assumed tire gain would hide the morning/afternoon reversal.

## Independent reproduction and attribution

I checked all 201 original SHA256SUMS entries, parsed the 95 Python files and opened all 25 replay arrays without pickle (6,922,413 floating/integer entries, zero non-finite). Results from isolated runs of the supplied scripts follow.

* experiments/physics.py and diagnose.py, main morning clips. Measured yaw SD 0.21577 deg/s, predicted 0.14893, **31.0% low**, correlation 0.823, RMSE 0.12587. Later SD 0.21296 vs 0.14954. Matching SD by multiplying by 1.449 makes RMSE 0.12838. Even hindsight least squares picks 1.1924 and leaves 0.12256. The first two spectral bands contribute 45.58% and 29.80% of missing variance. Measured wheel plus physics recovers SD to 0.17907 but worsens RMSE to 0.12919. A contemporaneous FIR reaches 0.10697 while its delayed version gives 0.12465. Timing, unobserved disturbances and feedback matter. This rejects gain-only calibration without identifying a unique disturbance. Whole-window demeaning, mean speeds and interpolation in retrospective fits are unavailable at decision time.
* response_id.py repeats 1 s yaw RMSE improvements of 6.81%, 6.33%, 0.10% over its fixed comparator on main, later and Dec 7. Those are different splits and baselines from constant yaw and lane displacement. horizon.py recovers Dec 7 at 0.427177 s (9.48e−6 m/s² RMS), versus 0.00716 at 0.498773. Ten seconds of plan support does not mean ten seconds of control lookahead. The reversed-carriageway correlation is rejected for forecasting.
* controller/compare.py uses source blob e4554ae46 (Dec 7 8c0f838f3) and 2a47b14b2 (4fd26a0d2). Dec 18 48cb508a0 blob 5ce016a6f corresponds to bend plus soft proportional term on these inputs. Frozen-integral request RMS errors in 350-unit scale are 0.782 reduced / 0.036 full Dec 7, 1.141 AM, 0.287 PM, 1.442 bends, worst 12.734. The separate free-integral Dec 7 check gives 0.717 over 3,200 decisions. Local dirty diffs are unknown. The current shift is inferred using the recorded error. These checks exercise one decision at a time with measured targets, roll and integral, learned bend term updated ten times per reduced row, no NNLC, handoff or lane change. They cannot prove exact source behavior, bus delivery, integral history or downstream limiting.
* Model target correlation is 0.992 on the main AM section. That shows target transmission, not which link initiated a correction. At fixed inputs Dec 7 / Dec 18 / current AM fast command SD is 13.74 / 10.72 / 9.08 units. Jitter SD is 6.14 / 4.86 / 7.17. Removing only gyro shift gives 10.02 fast and 4.55 jitter. The current tradeoff involves feedback and controller gains together. The driving model still reacts to lane motion. Dec 20 adds 8.28, 4.60, 12.96 units inward on the development bends. Supplemental bend torque contributes 2.65, 2.70, 3.70 on average. Gyro differences peak at 43–64 units despite small means. Ablations interact. No single cause isolated.
* Measured development turn threshold crossings (0.4 m/s² for three samples) lag the target on entry by 0.29, 0.49, 0.20 s. Last crossings differ by −1.30, +1.30, +0.40 s. Removing supplemental torque lowers median range in the supplied sensitivity study but loses 13, 6, 20 of 96 cases per bend. Peak conditional reconstruction error exceeds the small patch effect.
* Five manual 8 s samples matched within 0.55 mph give median range 45.21 cm manual vs 33.98 assisted. The supplied additive MPC replay gives 40.02 and match_twin.py 36.41. Tiny speed matches with different roads cannot rank driving ability. Manual clips have no equivalent autonomous command history for this controller experiment.


## Independent estimator and feedback experiment

[response_forecast.py](response_forecast.py) fits two stable stages, sent torque to wheel-derived lateral acceleration, then wheel to yaw times speed. Lag and time constant are grid searched with a bounded slope, intercept and roll nuisance term. The first 60 seconds of the morning sample (960–1020) supply the reference. The remainder is held forward in time. PM and 433 are separate drives. Fitted lag 8 ticks, gain 0.632, wheel time constant 1 s, yaw time constant 0.65 s, yaw input lag zero, coupling 0.227. Delay and wheel time constant hit grid boundaries, evidence of weak identification. The live-history analogue uses 30% trailing 30 s fit when sufficiently excited, otherwise the prior. Missing or stale histories raise exceptions.

Forecasts propagate **changes relative to trim** already reaching the wheel. They preserve current yaw and wheel innovations, hold the most recent reported torque beyond the queue and integrate midpoint heading and lateral displacement with shadow_preview.pending_motion. A sustained input still building response before the observed queue can be missed. This is a causal incremental estimate, not a decomposition of driver torque, road load or the remaining absolute force. Invalid future values cannot influence the prefix tests. The supplied reduced arrays cannot prove source message arrival times.

[Forecast results](forecast_results.csv), one-second RMS tangent displacement error in cm. Truth integrates future observed yaw and speed solely for scoring. No camera offset enters this table. Overlapping origins every 0.5 s are dependent. See CSV for block extremes, yaw and heading errors, 0.3, 0.5, 1, 2, 3 s horizons.

|Clip|Origins|No rotation|Constant yaw|Request held|Output held|Adaptive|
|---|---:|---:|---:|---:|---:|---:|
|433 evening|58|2.984|1.891|1.887|1.887|1.884|
|466 AM holdout|234|5.070|3.326|3.320|3.320|3.316|
|46b PM|594|2.524|1.449|1.446|1.446|1.443|
|46b development bends|258|31.843|7.038|7.039|7.039|7.084|

Three-second bend RMS reaches 91.89 cm vs 91.18 constant yaw. Small improvements on straights are too small to resolve with these clocks. Do not substitute tangent motion for lane error.

### Claude adapter and actual preview timestamps

Used Claude's local preview_adapter.py SHA256 8f9515fdbfe50c9b8b8aacdb535e2c6ade1b89f68187a6911d25cdd706c087d6. [paired_bends.py](paired_bends.py) reads a degree-four path polynomial, increasing coefficient order, model right-positive y converted once to left-positive curvature. Stamp and confidence must come from the same message. Use source-relative horizons starting at zero, then apply age once in compare_preview. Default adapter horizons omit zero. No future GPS or recorded yaw is a road input. This 2 Hz path is the model's own planned trajectory, **not independent lane geometry or full CGWM plans**. Reject age over 200 ms, future stamps and confidence below 0.65. At each named 46b bend 44/111 one-second scoring origins survive. Predictions start with zero heading error, measured offset and the independent prior. RMS lane errors 44.38, 26.12, 16.81 cm vs holding last offset 17.52, 14.34, 6.91. This rejects the combination as implemented, not the value of preview in general. Next discriminate heading error, stale-plan switching and double-counted steering by testing each separately with full-rate plans.

### Six configurations and controls

[closed_replay.py](closed_replay.py) exercises paired deviations from the same logged trajectory using the supplied seven-state bicycle dynamics with initial speed frozen in the plant and measured speed in feedback, same disturbances and road, and a past-only planner perturbation fitted near 62 mph. This is a new feedback implementation sharing the supplied plant. It is not an independent vehicle model. In particular the recorded baseline is exact by construction. Counterfactual yaw feedback is approximated by the same incremental acceleration for every measurement mode. The observed gyro shift, bend term and identification background remain anchored to the original drive. December 7 transfer uses an approximate yaw-minus-wheel shift. No counterfactual vision inference. This favors the reference and limits causal interpretation.

The six modes are Dec 7, Dec 18, 4fd26a0, v4, current with queued yaw change substituted in the feedback error (IFC), and IFC including the projected change in planned curvature (combined). One controller error feeds P, I and friction. No second command is added. One-second differential capped at 0.15 m/s² for this sensitivity test. The integrated displacement is scored separately. Last completed sent sample precedes this tick. Additional controls remove supplemental torque or gyro shift. Limit the incremental change to 30/350 per 100 ms, then bound the reconstructed output. This approximates five rate steps, without real-time EPS clamps, precise saturation, handoff or safety firmware. No preview in the original output matrices, so combined falls back to IFC there. Only the paired replay exercises real preview. The short clips use the reference fit until a 30 s history exists. Longer clips refit every five seconds on completed background.

**v4 remains local and separate.** Inspected 7aefb8a22687d9b0d9ffda67bd05c9e39d06a0b7 against 4fd26a0 including controlsd timestamps and fallback. [check_local_v4.py](check_local_v4.py) executes its actual pose module (SHA256 d26971135660ebd915f220dfe0cd5be40f5f55879187cc199c41f0b84865ab92), with the applicability import stubbed. Healthy synthetic clock with held samples agrees with target after 2 s on all four supplied clips. Full sensor weight on 62 mph clips and zero on the fast development bends. The grid uses the healthy approximation only. v4 walks both gains, fades at 31.3–34.9 m/s and differs during engagement, lane changes and dropout. A held +0.5 shift against −0.2 wheel input crossed negative on invalid tick 6, tick 2 after a 150 ms pause. The held contribution expires by 0.1 s from last use, potentially about 0.3 s from sample. Push share takes 50 calls to return. Reentry requires sustained valid updates and distinct stamps. These clock tests cannot verify physical response or clearance.

### Predictions, not additional drives

Simulated median range in cm on the **same 46b input**, 6 s approach plus 12 s evaluation including the endpoint. Failures in parentheses out of 64. Original Dec 7 observations above are a different drive.

|Time|Dec 7|Dec 18|Current reference|v4|IFC|Combined|
|---|---:|---:|---:|---:|---:|---:|
|15:55:56|118.2 (6)|101.6 (1)|74.7|77.4|73.8|105.8|
|15:59:39|93.9 (8)|96.6 (3)|79.0|86.7|78.8|102.6|
|16:19:44|62.7|68.8|54.8|54.8|54.3|71.5|

Across these three, 105/192 IFC cases and 0/192 combined reduce range by over 0.01 cm without increasing peak offset or jitter. This tiny numerical criterion has no practical significance on its own. At 15:59:39 the combined entry movement increases from 41.7 to 58.9 cm and opposite exit from 44.7 to 60.0 cm. Current and IFC never return within 10 cm of approach for two continuous seconds during that exit. Three combined cases do. Unsettled cases are censored, never scored as zero.

The independent grid spans 0.3/0.5/0.7/0.8 s input delay before the first state update, gain 0.06382/0.092, wheel time constant 0.2/0.35 s, stiffness 0.8/1.2, planner feedback 0.75/1.25. A change exceeding 0.75 m or 0.75 m/s² marks the whole case outside this local model. Across six supplied clips IFC fails **0, 1, 17, 19 of 96** respectively. Only 112/384 improve the three-part metric against each drive's recorded reference. These are parameter combinations, not probabilities. AM range 59.18 to 59.29 cm, PM 133.98 to 134.56, among surviving runs. Worst surviving PM reaches 180.63. The controller has no demonstrated advantage across conditions.

[Clip results](closed_results.csv), [delay counts](delay_grid.csv), [paired bend results](bend_grid.csv) and [paired delay counts](bend_delays.csv) report failures before survivor medians and extrema. Metrics include RMS offset, absolute peak, range, 0.06–0.23 Hz lane weave, 0.25–0.70 Hz yaw and normalized command ×350, 0.75–1.5 Hz yaw-times-speed jitter, saturation and command extrema/minute (prominence 0.025, spacing 0.3 s, not wheel reversals). Entry is first three seconds relative to approach median, sustain is remaining signed mean to exit, opposite overshoot is signed from center. Short-window spectra, especially slow weave, are descriptive only. The table of observations uses approach mean and first six seconds, a distinct endpoint.

## Reproduction

From this directory with NumPy and SciPy, run in a disposable copy to preserve generated evidence.

    python -m unittest -v test_shadow_preview test_response_forecast
    python paired_replay.py
    python closed_replay.py
    python check_local_v4.py PATH_TO_LOCAL_REPO_WITH_V4

For the source comparisons run controller/validate.py, compare.py, score.py, sensitivity.py, horizon.py and preview.py from controller. Run experiments/physics.py, diagnose.py, response_id.py, timing20.py, match_mpc.py --add and match_twin.py from experiments. Use the upstream README for dependencies. Private stages require the owner's local arrays. No coordinates, individual raw logs, source branches or unpublished adapter included here.

    python stage_lags.py FULL_STREAM_FILES_COMMA_SEPARATED
    python reduced_lags.py PRIVATE_FOLDER
    python paired_bends.py PRIVATE_FOLDER PRIVATE_ANCHORS_CSV

For the last command put Claude's reviewed adapter directory on PYTHONPATH. Input NPZ keys are message names. Each row begins with monotonic seconds. carState columns are speed, angle, driver torque, pressed, blink, EPS. carControl has request and lateral-active. carOutput has applied torque. controlsState has left-positive desired and actual acceleration, output, saturation, I, native error. livePose has left yaw, lateral, vertical, roll rate, validity. liveParameters has stiffness, ratio, roll, validity. drivingModelData has left-positive offset in m, lesser line confidence, curvature, lane change, line positions. plan<drive>.npz contains timestamped poly (x then y coefficients) and fac (filtered learned factor). Anchor columns are documented in paired_bends.py. Clock alignment, complete plans, real heading at entry, the original seven matched windows, and model-independent validation remain open.

### Additional matched straight controls

[matched_straights.py](matched_straights.py) and [straight_matches.csv](straight_matches.csv) use disjoint 20 s hands-off windows at 60–65 mph with confident lines. Pair without replacement within 1 mph, 0.08 m/s² absolute mean yaw-times-speed difference in magnitude and 0.12 m/s² vertical acceleration SD difference. These are roughness and curvature proxies, not pavement identity. Only two Dec 7 windows pair to each Dec 20 drive, and one to Dec 18. No population estimate is justified. Across 18 morning/afternoon pairs the median camera range is nearly unchanged (41.41 / 41.02 cm), yet fast yaw-times-speed SD is 2.09 / 0.98 cm/s² and jitter 2.11 / 1.57. Vertical SD still differs (0.124 / 0.090). The median count of wheel-angle extrema with 0.4° prominence is zero on both. Quantized stationary readings miss motion the gyro sees. A detector based only on wheel reversals cannot describe this comparison.

Run python matched_straights.py PRIVATE_FOLDER for this check. Test pass counts at review were 7 shared, 5 response and 14 Claude adapter tests, plus 17 historical experiment tests. Timestamp tests replace future sensor values, perturb future log rows, check missing/stale/future inputs and compare vectorized queue predictions against the scalar integration. A first implementation reused mutable wheel history at nonzero yaw lag. The equality test caught it and all affected runs were regenerated.
