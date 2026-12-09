# RamPilot

RamPilot is Mark Werner's own build of [sunnypilot](https://github.com/sunnypilot/sunnypilot), itself a fork of comma.ai's [openpilot](https://github.com/commaai/openpilot), for his 2021 Ram 1500 Limited EcoDiesel (platform `RAM_1500_5TH_GEN` / RAM_DT).

**This is driver-assistance software. The driver stays responsible and keeps hands on the wheel.**

## Branches

The public comma three branch is `rampilot`. Its sunnypilot 0.10.1 base is `1f7233cb` on `staging-tici`. The restore branch `baseline-2026-11-21-staging-tici` pins the exact build that ran on the truck. The reviewed advisor is published on `rampilot` with live parking logging disabled.

The lane-change work is a local candidate in the `rampilot-tici` checkout. The owner reviews each change before authorizing a separate parked installation.

## Lane-change candidate

Two drivers described a swing into the target lane followed by a correction. The baseline derives its request from the model's planned heading and initial yaw rate. In `drive_helpers.curv_from_psis`, it doubles the average curvature over the look-ahead interval and subtracts the initial yaw rate divided by speed.

The candidate smoother runs in `controlsd.py` before stock curvature clipping. It limits the change per control tick in the requested curvature. It activates at or above 9 m/s during the model's starting and finishing states and has a one-second tail. The first tick below 9 m/s, or lateral control turning off, clears that tail and passes through the stock request.

**Two limits (branch `rampilot-lc-steer-back`, after the 2026-11-30 overshoots).** 0.75 m/s³ applies only to the first swing toward the new lane, the gentle start. Every other change during the lane change and its tail is limited to 2.5 m/s³; stock allows 5.0. That covers the steer back once the truck reaches the new lane, the release of the counter-steer after it, and anything later. The first swing ends, for that lane change, at the first of three events. The first is the model's request coming back by half of its largest swing toward the side (measured from the curvature in use when the lane change started; swings under 0.2 m/s² do not count). The second is the model reporting laneChangeFinishing. The third is a pause (under 9 m/s or lateral off). Coming back inside the same lane change does not re-arm the gentle limit. The side comes from the model's `laneChangeDirection`; openpilot's curvature is positive to the right.

Why: the first version used 0.75 both ways, and it also held back the steer back. On 2026-11-30 the truck overshot the new lane's centre at highway speed (worst 1.28 m; 4 of 27 lane changes put its side over the far line, against 1 of 44 on stock). A first rewrite limited by direction alone fixed the steer back but slowed the release of the counter-steer, pulling the truck back toward the lane it left. An independent review caught that; it also caught a speed dip re-arming the gentle limit and a curve keeping it on. All three are fixed and tested.

**Offline replay of the two-limit version** (`ram-advisor-private/rampilot/incidents-2026-11-30/lc_smoother_replay_v3.py`, 110 recorded lane changes on 28 drives, the branch's file run as controlsd calls it):
- Set to 0.75 both ways it reproduces the first version tick for tick (largest difference 2 × 10⁻¹⁸), so only the limits changed. The first version reproduces the logged command (51 of 53 lane changes within 1.2 × 10⁻⁴ /m).
- The logged side matched the way the model's request moved in 110 of 110 lane changes.
- Entry unchanged: 1.04 s median to 90 % of the swing, the same as the first version (stock 0.56 s).
- After the model asks to steer back, the extra sideways speed the command adds toward the far side is +0.02 m/s median (+0.06 for 9 in 10); stock +0.01, first version +0.16 (+0.48). On the two worst lane changes of 2026-11-30: first version +1.26 and +2.23 m/s, two-limit version −0.06 and +0.07.

**Offline review (first version).** The original 38-event comparison used a recorded request sampled at 50 Hz after stock clipping. The live smoother receives the model's pre-clip request at 100 Hz. Across 38 maneuvers replayed with the live hook's input at 100 Hz, this setting reduced the median entry request from 0.84 to 0.70 m/s². The median time to reach 90% of the entry peak increased from 0.41 to 0.96 seconds. Open-loop comparisons measure requested curvature and its timing. Vehicle response, lane completion, driver comfort and warning behavior under the candidate remain unmeasured.

The threshold and tail regression tests run offline in `selfdrive/controls/lib/tests/test_rampilot_lane_change.py`.

## Lane changes into a curve: wait for the curve entry (branch `rampilot-lc-curve-hold`)

An automatic lane change waits while the truck is about to enter a curve that bends toward the lane-change side, and goes once the truck is in the curve (or the curve has passed). If that takes more than 3 s of waiting, the automatic start is off for that blinker: the stock "Steer Left/Right to Start Lane Change Once Safe" prompt stays up and a nudge starts the lane change. 3 s is the longest automatic delay stock sunnypilot offers, so the truck never starts a lane change on its own much later than the driver expects. A nudge always starts it at once; a lane change already under way is never touched. Only at 25 m/s (56 mph) and faster.

Why: on the drive logs (100 highway lane changes, 69 to 85 mph, routes 3f6 to 433), 25 lane changes ended in a curve bending the same way, and 4 of those put the truck's side over the far line (1.28, 1.07, 0.74 and 0.59 m past the new centre). Of the other 75, 2 crossed, both on the 11/30 smoother that `8c0f838` replaced. Lane changes made while already in a steady curve came out like straight-road ones. The trouble is the curve's entry arriving as the lane change ends: the model's turn-in replaces the steer back. On 12/7 (CGWM, 79 mph, right) that put the truck 0.74 m past the new centre and its side 0.08 m over the far line, hands off the wheel.

Rule (`selfdrive/controls/lib/rampilot_lc_curve_hold.py`): from the model's own plan for the frame (time, forward speed, yaw rate), the largest lateral acceleration toward the lane-change side 3 to 8 s ahead, minus what the plan has toward that side now (counted as 0 if the truck turns the other way now). A wait begins when that is 0.3 m/s² or more. It ends only when it has stayed under 0.2 m/s² for 0.5 s on usable plans at 25 m/s or faster; a speed dip or an unusable plan keeps the wait on and does not count toward ending it. Waiting adds up over the blinker; at 3 s the automatic start is off for that blinker. Timers count model frames, like the stock auto-lane-change timer. At the moment each logged lane change started, the plan already showed the curve the truck met (correlation 0.89, 93 lane changes). The model processes (`selfdrive/modeld`, `sunnypilot/modeld`, `sunnypilot/modeld_v2`) pass each frame's plan to `DesireHelper.update`; without a plan nothing waits (stock). The wait's state is not published; post-drive checks recompute it from modelV2 and carState.

Replay of this file on the logged plans (`ram-advisor-private/rampilot/enhancements-2026-12-02/lc-curve-hold/`): of 93 highway lane changes, 14 were nudges (never held); 9 of the 79 automatic starts would have begun a wait. By each plan (an estimate), 7 needed more than 3 s to reach the curve and would have become nudge-only, 12/7's among them; 2 would have gone on their own after about 1 and 2.7 s (one of them 411's, 11/30, 85 mph, a curve that tightened). What a lane change started inside the curve then does cannot be replayed from logs; the first drives tell. Tests: `selfdrive/controls/lib/tests/test_rampilot_lc_curve_hold.py` (module, the real DesireHelper with cereal including real message-builder lists, and the three model processes' wiring); each of 8 broken versions of the rules fails them.

## Steering in curves: the learned torque factor (branch `rampilot-learned-factor`)

The torque controller works in lateral acceleration (request, error, P, I and feed-forward) and turns its output into steering torque by dividing by a factor, fixed at 2.0 for the Ram 1500 (`torque_data/override.toml`). RamPilot makes the Ram 1500 use the factor the comma's steering learner (torqued) measures on the truck, held between 1.5 and 2.0. For a given request and error the whole torque (feed-forward, P and I) is then up to 2.0 / 1.5 = 1.33 times what the fixed factor gives, and never less. torqued collects data only at 15 m/s and faster, so the fixed 2.0 stays at and below 15 m/s (34 mph), the learned factor applies from 20 m/s (45 mph), with a straight-line blend between. With sunnypilot's neural-network lateral control on (off on this truck) the fixed factor stays. Friction (0.05 of torque) and offset stay fixed. The maximum steering torque, its rate limits and the Panda limits are unchanged: the controller's output is clipped to the same full torque.

Why: on the two early-November drives (3f6, 3f8) steady highway bends reached 99 to 101 % of the request, and 98 to 99 % on 40a. On 405 and on every drive from 410 on they reach 90 to 97 % (410, 411, 414, 416 on WD40; 433 and 438 on CGWM), so this is the truck, not the driving model. The torque sent equals the torque requested (ratio 1.00 on every drive checked), the steering motor reports it, and the learned steer ratio and stiffness hold steady; the truck needs more torque for the same cornering. Fitted from the logs, its cornering per unit torque went from about 2.0 to 2.3 in early November to about 1.5 on 433; torqued read 1.96 then, 1.49 on 433 and 1.40 on 438, which is torqued's own floor (0.7 x 2.0), so in December the truck runs at this change's 1.5. With the fixed 2.0 the controller falls short in each bend and the slow integrator carries the rest. Stock openpilot applies torqued's values only for Toyota, Hyundai, Rivian and Honda; its learned friction sits at its upper bound on every Ram drive, so only the factor is used. The learned factor carries from drive to drive and moves slowly (at most 0.0002 per sample; 1.94 to 1.53 to 1.82 over 411's two hours).

Replay (`ram-advisor-private/rampilot/enhancements-2026-12-02/CURVE-TRACKING.md`): a copy of this controller, checked against the logged controller terms on 433 (P and torque match exactly; F within 0.003 m/s² on 99 % of samples), in closed loop with a steering-response model fitted to each drive (replay against the logged truck: R2 0.82 to 0.99 on 14 drives), at highway speed. Steady bends with the learned factor: 0.97 to 0.98 of the request on the late-November drives instead of 0.92 to 0.95; 433: 1.02 instead of 0.98; early November about unchanged (0.99 and 1.02). Two drives go past the request: 405 to 1.03 and 40a to 1.06. Straight-road tracking is unchanged; torque activity on straight road rises 1 to 30 %. If the truck's response went back to early-November levels while the learned factor is low, the controller would run up to 1.33 times too strong until torqued catches up (tens of minutes): bends past the request, more torque activity, within the same full torque. The replay does not model the driving model's own response to the truck's path; the first drives tell. Tests: `selfdrive/controls/lib/tests/test_rampilot_torque_factor.py` (the module and speed blend, the real torque controller built for the Ram 1500, a real liveTorqueParameters message, the neural-network path, the controlsd wiring as source checks since controlsd needs the comma's compiled messaging, and a check that torqued still leaves chrysler out); each of 18 broken versions of the rules fails them. An independent review found no safety-limit problem.

## Steering-limit flag (sunnypilot #1716 backport)

The installed build updates `steer_limited_by_safety` only while cruise is engaged. In steering-only mode the flag froze at its last value, which holds the steering-limit warning timer and the torque integrator. RamPilot updates it whenever steering is active, as newer sunnypilot does (7a43e2cb). It reuses the lateral-active value from `state_control()` instead of a second `get_lat_active()` call, because newer sunnypilot's blinker-pause timer counts down on each call.

A replay of the recorded drives found no warning the fix would have added. On this truck the flag is on most of the time even when fully engaged, because the torque sent trails the request by more than its 1% threshold. Tests: `selfdrive/controls/lib/tests/test_rampilot_steer_limited.py`.

## Timeout sound in steering-only mode (sunnypilot #1717 backport)

If the driving software stops responding, the "stopped responding" warning sounded only when cruise was engaged. RamPilot also sounds it when steering-only mode was engaged, as newer sunnypilot does (538e1e8a). No full-rate recorded drive showed a gap of over 1 s in the driving state while engaged. Tests: `selfdrive/ui/tests/test_rampilot_timeout_sound.py`, plus upstream's messaging test in `test_soundd.py`.

## Blind-spot startup

Blind-spot support turns on only if the blind-spot message (BSM_1, address 720) is seen during the startup fingerprint, which listens for about a second. On this truck BSM_1 arrives every 0.5 s, and on one recorded start its first frame came 0.31 s after the window closed. Blind-spot support then stayed off for the whole drive, so sunnypilot could start a lane change with a vehicle in the blind spot. The truck's own blind-spot lights kept working.

RamPilot keeps listening for up to 3 s more, only on `RAM_1500_5TH_GEN` and only when BSM_1 is missing, before the car settings are built (`opendbc/car/chrysler/rampilot_bsm.py`, called from `car_helpers.get_car`). Once enabled, the stock checks apply: if BSM_1 stops, CAN validity fails as before. If BSM_1 never arrives, blind-spot support stays off as before and a log line records it.

Replaying the logged CAN after each recorded start: the missed start would have enabled blind-spot support after 0.31 s. The 19 other logged starts were unchanged and waited 0 s. Tests: `opendbc/car/chrysler/tests/test_rampilot_bsm.py`, including the real `get_car` path with simulated CAN.

## Missing blind-spot data notice

When a `RAM_1500_5TH_GEN` starts without blind-spot data for the Comma, the first 15 seconds include a “Comma Blind-Spot Data Unavailable” notice with a reminder to check mirrors. During a left or right lane-change prompt, the same title appears above the original directional instruction. Both displays are silent and give way to higher-priority alerts. The notice has no role in engagement decisions. RamPilot's schema names the recorded event `rampilotBlindSpotUnavailable` (19) in `cereal/custom.capnp`. Older readers see an unknown event number. Coverage is in `selfdrive/selfdrived/tests/test_rampilot_bsm_alert.py`.

## No calibration learning in reverse (openpilot #38573 backport)

The steering-calibration learner (`paramsd`) no longer updates steer ratio, stiffness or offset while the truck is in reverse, as in newer openpilot (612d97cf). On the recorded drives it had learned for 14.8 s in reverse across 35 reverse maneuvers, and the estimates moved little. Tests: `selfdrive/locationd/test/test_rampilot_paramsd_reverse.py`.

## Smaller backports

- **Chrysler checksum** (opendbc #3782): a table lookup gives the same checksum as the former bit loop. On 400,000 recorded frames it matched every one and was about 14 times faster per frame. Tests: `opendbc/car/chrysler/tests/test_rampilot_checksum.py`.
- **Fixed steering-delay setting** (sunnypilot #1906): with live delay learning off, controlsd now uses the fixed delay (steerActuatorDelay plus the software delay) as intended. The swapped branches made that setting have no effect. With learning on, as on this truck today, nothing changes. Tests: `sunnypilot/livedelay/test_rampilot_lat_delay.py`.
- **Loop timing** (openpilot #39095). Ratekeeper rebases the next deadline when a loop falls more than one frame behind. See `common/tests/test_rampilot_ratekeeper.py`.

`card`, `controlsd` and `selfdrived` call `monitor_time()` to record loop timing. Their messages govern when they run. Only callers of `keep_time()` sleep for the remaining interval, so only those callers change their pacing after a stall.

## Install and rollback

`rampilot/device.sh` installs RamPilot on the comma three from a git bundle and rolls back to the pinned baseline. Steps: `rampilot/INSTALL.md`. Offline tests: `rampilot/tests/test_device.sh`, plus an install and rollback of the real branch on a simulated device holding only the baseline.

## 3X and four

The comma four is on order. Newer sunnypilot already includes features the comma three build lacks:
- cruise-button speed control
- steering-tune settings
- newer driving models
- map speed limits

RamPilot's changes will be ported to that base after a baseline period on stock. The research notes are in the owner's private project folder. Old-build measurements are re-checked on the new device before reuse.

## Provenance

Changes and their evidence come from the owner's offline analysis of his own drives (2026-11-21). The advisor provides drive monitoring and reporting. Its reviewed source is included on the public `rampilot` branch.
