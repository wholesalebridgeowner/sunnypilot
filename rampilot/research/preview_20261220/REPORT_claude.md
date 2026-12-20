# Claude | Road preview, time alignment and the Dec 20 bends

**Offline research only.** Reviewed at draft PR #65 head `1eebdea6b1341e772931a4721a66ba9339c8203a`. Nothing here changes the truck, the installed branch, steering limits, driver monitoring or takeover. v4 (`7aefb8a22`, local) is kept as a separate comparator and was not changed.

## 1. Signs and clocks, verified against GPS

Compass bearing rate (clockwise, + = right turn) against each signal, routes 433 (Dec 7) and 46b (Dec 20):

| Signal | corr 433 | corr 46b | Meaning |
|---|---:|---:|---|
| livePose angularVelocityDevice.z | +0.984 | +0.984 | + = right |
| controlsState.curvature | +0.972 | +0.952 | + = right |
| controlsState.desiredCurvature | +0.965 | +0.930 | + = right |
| carState.steeringAngleDeg | −0.960 | −0.939 | + = left |

- `laneLineMeta` has leftY < 0 < rightY: the model frame is y-right. Truck offset from lane centre, left positive, is +(leftY + rightY)/2, the same as ChatGPT's `50 × (leftY + rightY)` cm.
- `torqueState.output` is logged negated (`pid_log.output = -output_torque`).
- `preview_adapter.py` converts every right-positive source to left-positive exactly once. The tests pin that conversion.
- One clock throughout: logMonoTime. Central time comes from a linear fit of GPS unix time to logMonoTime per route.

## 2. How the steering uses CGWM's 10-second plan

- **One point only.** `get_curvature_from_output` → `get_curvature_from_plan` reads the plan heading at `lat_action_t` = liveDelay + LAT_SMOOTH + DT_MDL, about 0.43 s on Dec 7 and 0.50 s on Dec 20. It also reads the current plan yaw rate: `2·ψ(t)/(v·t) − ψ̇0/v`.
- **The rest is unused in bends.** `controlsd` clips that curvature, and `latcontrol_torque` tracks it with PID plus feed-forward. No other plan sample reaches hands-off bend steering. The handoff, lane-change hold and lane-change ceiling read further ahead, but only in their own situations.
- **The model gets the delay as an input** (`lateral_control_params = [v, lat_delay]`), so it already plans for the expected actuator lag.
- **The qlogs carry no `modelV2`.** They carry `drivingModelData` at 2 Hz, which holds lane-line meta and a **degree-4 polynomial** of plan position over T_IDXS. Full 33-point plans exist only in full logs: Dec 7 (433, segments 191–210 and 233–246), Dec 16–18 (458, 45f) and others. They do not exist for 464, 466 or 46b. Results below label each source.

## 3. The bends: reproduced, then a different diagnosis

`claude_tools/qx_bends.py` finds bends on 46b from gyro yaw × speed (≥0.5 m/s², ≥3 s, >40 mph). It matches each to 433 by GPS position and heading (≤25 m, ≤25°, same direction), requires assisted driving with no press or blinker on both, and measures camera lane offset relative to the approach median (6 to 1 s before entry).

It found 22 same-direction pairs. Six are clean on both drives with speeds within 3.5 mph. On those six:

| Median of six | 46b Dec 20 | 433 Dec 7 | 46b larger in |
|---|---:|---:|---:|
| Travel, entry to 10 s after exit (cm) | 53.0 | 43.9 | 4/6 |
| Inward excursion during the bend (cm) | 36.3 | 20.3 | 5/6 |
| Outward excursion after exit (cm) | 18.8 | 13.1 | 2/6 |
| Approach offset (cm, + = left) | +7.0 | −2.4 | 5/6 |

- **ChatGPT's named anchors reproduce within a few cm.** 15:59:39 R: 79.0 vs 34.0 (ChatGPT 79 vs 31.9). 16:19:44 R: 61.3 vs 30.2 (ChatGPT 54.8 vs 32.4). Both fall outside my 3.5 mph screen: 5.0 and 4.4 mph by carState speed.
- **Peak commands were lower on 46b in all six**, a median ratio of about 0.73. That is consistent with ChatGPT's "31% lower".
- **Peak model requests were also lower**, by 10 to 30%.
- **Peak measured turning was equal or higher.** The truck achieved at least as much turn from less request and less command.

**Tracking ratio across every drive since Dec 7** (`qx_track.py`). Clean assisted samples above 45 mph, oriented toward the inside of the bend:

| Date | Route | Build | truth/request, 0.6–1.2 m/s² | truth/request, >1.2 | Lane in bend, + = inside (cm) |
|---|---|---|---:|---:|---|
| 12/07 | 433 | 8c0f838 | 0.95 | 0.95 | 13.9 / 10.2 |
| 12/11 | 444 | 6e514bb | 0.97 | – | 10.5 |
| 12/15 | 454 | cce066c (winter tires) | 1.01 | – | 14.1 |
| 12/16 | 456 | ca30163 (extra bend push) | 1.03 | 1.05 | 51.5 / 11.2 |
| 12/16 | 458 | 99fe323 | 1.01 | – | 20.3 |
| 12/17 | 45d | 99fe323 | 1.00 | 1.05 | 2.6 / 41.8 |
| 12/18 | 462 | 48cb508 | 1.00 | 1.07 | 18.9 / 45.6 |
| 12/19 | 464 | 4fd26a0 | 1.01 | 1.05 | 20.0 / 37.5 |
| 12/20 | 466 | 4fd26a0 | 1.01 | 1.01 | 9.5 / 23.1 |
| 12/20 | 46b | 4fd26a0 | 1.03 | 1.04 | 24.7 / 26.2 |

Truth is gyro yaw × speed. The controller's own measurement agrees with it within 0–6% on every drive, so this is not a sensor misread.

- **The shift from under-delivering (0.95) to about 1.00 came with the winter tires (12/15)**, before any of the later steering changes.
- **The extra bend push (ca30163, 12/16 onward) adds 1.05–1.07 in the strongest bends.**
- **Diagnosis:** a request that is met or exceeded in a bend leaves the truck on the inside. The camera model then backs its request off, and the truck swings out at the exit. This is a **gain and feed-forward matching problem in sustained curvature**, not missing foresight.
- **Roads differ between drives.** The lane columns are indicative; the ratio columns are less road-dependent. No causal claim: Codex's response identification should test this.

## 4. Does the 10-second plan predict the road? (`qx_preview_eval.py`)

Each 2 Hz model origin, while assisted, clean and over 45 mph, is scored against later gyro yaw × speed (m/s², left positive):

- **Camera:** plan curvature at the horizon × current speed².
- **Prior:** an earlier drive's gyro path curvature at the causally matched distance plus speed × horizon, through `shadow_preview.compare_preview` (±15 m mean).
- **Blend:** prior weight fitted per horizon on development blocks.
- **Hold-now:** current lateral acceleration held. The phase is taken from the target time: straight, entry, sustained or exit.

**46b with the Dec 7 drive as prior, poly source, held-out alternate 2-minute blocks.** Each cell is camera / prior / blend / hold-now, on origins where the prior matched:

| Horizon | All | Entry | Exit |
|---|---|---|---|
| 0.5 s | 0.15 / 0.14 / **0.12** / 0.16 | 0.44 / **0.18** / 0.23 / 0.42 | 0.23 / 0.21 / **0.17** / 0.26 |
| 1 s | 0.12 / 0.14 / **0.11** / 0.18 | 0.30 / **0.18** / 0.25 / 0.48 | 0.17 / 0.19 / **0.15** / 0.39 |
| 2 s | 0.12 / 0.14 / **0.11** / 0.27 | 0.28 / **0.17** / 0.25 / 0.76 | 0.18 / 0.18 / **0.16** / 0.49 |
| 3 s | 0.15 / 0.15 / **0.13** / 0.34 | 0.45 / **0.19** / 0.31 / 0.81 | 0.24 / 0.20 / **0.20** / 0.63 |
| 5 s | 0.21 / 0.15 / **0.14** / 0.44 | 0.61 / **0.25** / 0.31 / 0.87 | 0.39 / **0.20** / 0.25 / 0.69 |
| 10 s | 0.39 / 0.18 / **0.16** / 0.57 | 0.80 / 0.40 / **0.32** / 1.23 | 0.74 / **0.28** / 0.29 / 0.81 |

Development-fitted prior weights: 0.55, 0.30, 0.25, 0.40, 0.50 and 0.85 at 0.5–10 s. GPS association: 1,350 of 7,749 fixes matched the Dec 7 drive, none ambiguous. The opposite carriageway and other roads are rejected by heading and cross-track.

**Full 33-point plan, Dec 7 (433) full logs, with 46b as the road prior (reverse in calendar: an offline check only).** Same metrics, on origins where the prior matched. Blend weights are the 46b development fit:

| Horizon | All | Entry | Exit |
|---|---|---|---|
| 0.5 s | **0.08** / 0.12 / 0.09 / 0.12 | **0.09** / 0.16 / 0.11 / 0.16 | **0.11** / 0.22 / 0.14 / 0.19 |
| 1 s | **0.08** / 0.12 / 0.08 / 0.14 | 0.11 / 0.18 / **0.10** / 0.23 | 0.12 / 0.20 / **0.11** / 0.19 |
| 2 s | **0.09** / 0.12 / 0.09 / 0.19 | **0.10** / 0.18 / 0.11 / 0.34 | 0.15 / 0.19 / **0.14** / 0.31 |
| 3 s | 0.10 / 0.12 / **0.09** / 0.22 | **0.10** / 0.13 / 0.10 / 0.40 | 0.18 / 0.19 / **0.17** / 0.37 |
| 5 s | 0.15 / **0.12** / 0.12 / 0.27 | 0.35 / **0.14** / 0.22 / 0.46 | 0.35 / **0.23** / 0.27 / 0.49 |
| 10 s | 0.24 / **0.12** / 0.12 / 0.34 | 0.52 / 0.21 / **0.20** / 0.56 | 0.52 / **0.20** / 0.21 / 0.52 |

- **Dec 16 (458, plan, prior 433), all phases:** camera 0.06, 0.07, 0.09, 0.10, 0.11 and 0.18 against prior 0.10 at every horizon. Too few matched entry and exit origins to split.
- **Dec 18 (45f):** no prior coverage. That drive used other roads.

**What this says**

- **The full plan predicts curve entry and exit well out to 3 s:** about 0.10 m/s² at entry. The steering reads 0.43–0.50 s.
- **The 46b "camera is poor at entry" result comes from the degree-4 polynomial in the qlogs, not the plan.** On the same Dec 7 origins the polynomial gives 0.23 at 0.5 s entry against the plan's 0.09.
- **An earlier-drive road prior adds value only beyond about 3 s**, where the camera degrades. The current controller does not use that range.
- **Lack of foresight does not explain the wider bend swing.** §3 points to sustained-curve gain instead.
- **This is closed loop:** the plan predicts the truck's own future path, which it then steers. It is not lane-centre truth.

## 5. Leftward bias

Straight road (`qx_bias.py`): gyro |a| < 0.15 m/s² over 4 s, >45 mph, line probability >0.6, no press, blinker or lane change. Median offset, + = left (cm):

| Date | Route | Assisted | Manual (2 Hz samples) | Roll (deg) |
|---|---|---:|---|---:|
| 12/07 | 433 | −4.4 | −18.5 (597) | +1.29 |
| 12/11 | 444 | −8.3 | −16.7 (258) | +1.26 |
| 12/15 | 454 | −7.0 | −21.3 (201) | +1.21 |
| 12/16 | 456 | −6.2 | +5.1 (64) | −1.27 |
| 12/16 | 458 | −6.7 | +5.7 (266) | −0.08 |
| 12/17 | 45d | −2.0 | −38.7 (159) | +0.53 |
| 12/17 | 459 | −11.7 | +3.4 (689) | +1.44 |
| 12/18 | 45f | −9.2 | −29.1 (34) | −0.38 |
| 12/18 | 462 | −0.7 | – | −0.31 |
| 12/19 | 464 | −5.1 | – | −0.49 |
| 12/20 | 466 | −10.9 | – | +2.22 |
| 12/20 | 46b | **+1.1** | +6.5 (125) | −0.46 |

- **No persistent leftward bias in assisted driving.** 12 of 13 assisted drives sit slightly right of centre, 1–12 cm. Dec 7 is −4.4.
- **46b is the exception**, about 6 cm left of the typical drive. On the matched bend approaches it is +7.0 vs −2.4.
- **46b's roll estimate was −0.46°,** against about +1.2° on the summer drives.
- **Lane choice and road crown are unverified explanations.** This is a road or lane effect visible in the roll estimate, not a build effect. Lane choice is not in the logs.
- **The manual samples are short and spread wide**, so they can't settle where the owner centres.
- **ChatGPT's derived arrays read −10 to −24 cm on Dec 20 morning windows.** That agrees with 466's −10.9 here.

## 6. v4 and preview

- **Below 70 mph, v4 equals 4fd26a0 in steady state.** It keeps the gyro-assisted measurement, PUSH_SHARE 0.78 and the soft push-back. It changes nothing on the request side, where preview would act. Above 70 mph it returns toward the 48cb508 controller by 78 mph.
- **They are complementary in mechanism:** v4 changes what the controller measures; preview changes what it is asked.
- **They conflict in one respect.** The bend evidence in §3 says the truck already meets or exceeds the request in sustained curves. Adding anticipatory feed-forward from preview on top would deepen inside cutting unless sustained-curve gain is matched first.
- **Order of work:** first match sustained-curve tracking to about 0.95–1.00 (feed-forward factor for the winter tires, and the extra bend push). Then test preview only for entry and exit, where §4 shows the earlier-drive prior helps most.

## 7. Problems found in the package

Demonstrated unless marked otherwise.

- **A 0.79 s clock jump** at t = 1165.32 (9:19:25) in morning.npz, extended.npz and sunday.npz. After it, evaluate.py, closed.py, pulse_sim.py and attenuate.py look up today.npz lane data about 0.7 s off their rows.
- **2 Hz camera lane and request data are interpolated** and reported at 0.1 s lag resolution (timing20.py) and in bend peaks.
- **`controller/compare.py` passes `steer_limited_by_safety=True`.** That freezes the integrator in both replays, so the 0.78 share's effect on I is never compared.
- **`controller/src/now_modeld.py` is the SNPE `sunnypilot/modeld`, not `modeld_v2`.** The dec/now modeld diff is not like-for-like.
- **The 31% in MPC.md and Twin.md is the twin's yaw under-prediction**, not the bend command ratio. The bend figures in the PR comment are not in any file.
- **The preview test's "0.938 correlation" used the reversed opposite-carriageway trace.** `Matcher` rejects that case: `test_reversed_trace_rejected`.

## 8. Limits

- The 46b camera numbers come from the degree-4 path polynomial, not the plan.
- The prior covers only roads the earlier drive used in the same direction.
- Truth is gyro yaw × speed, which includes the truck's own lane motion.
- The phases are taken from the target's own motion.
- There are few bend pairs, and the speeds, tires and light differ: Dec 7 was at night.
- Full-rate 46b logs had not uploaded when this ran.

## Files

- `preview_adapter.py`, `test_preview_adapter.py`: 14 tests, plus the 7 existing ones, all pass.
- `claude_tools/*.py`: the measurement scripts. They need raw logs and the log reader (`RAM_LOG_READER`, `RAM_QX_DIR`), print no positions, and none are included.
- `claude_results.txt`: the raw outputs behind the tables.
