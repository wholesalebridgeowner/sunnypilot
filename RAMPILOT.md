# RamPilot

RamPilot is Mark Werner's own build of [sunnypilot](https://github.com/sunnypilot/sunnypilot), itself a fork of comma.ai's [openpilot](https://github.com/commaai/openpilot), for his 2021 Ram 1500 Limited EcoDiesel (platform `RAM_1500_5TH_GEN` / RAM_DT).

**This is driver-assistance software. The driver stays responsible and keeps hands on the wheel.**

## Branches

The public comma three branch is `rampilot`. Its sunnypilot 0.10.1 base is `1f7233cb` on `staging-tici`. The restore branch `baseline-2026-11-21-staging-tici` pins the exact build that ran on the truck. The reviewed advisor is published on `rampilot` with live parking logging disabled.

The lane-change work is a local candidate in the `rampilot-tici` checkout. The owner reviews each change before authorizing a separate parked installation.

## Lane-change candidate

Two drivers described a swing into the target lane followed by a correction. The baseline derives its request from the model's planned heading and initial yaw rate. In `drive_helpers.curv_from_psis`, it doubles the average curvature over the look-ahead interval and subtracts the initial yaw rate divided by speed.

The candidate smoother runs in `controlsd.py` before stock curvature clipping. It limits the change per control tick in the requested curvature using the 0.75 m/s³ setting selected for the first supervised test. It activates at or above 9 m/s during the model's starting and finishing states and has a one-second tail. The first tick below 9 m/s clears that tail and passes through the stock request.

**Offline review.** The original 38-event comparison used a recorded request sampled at 50 Hz after stock clipping. The live smoother receives the model's pre-clip request at 100 Hz. Across 38 maneuvers replayed with the live hook's input at 100 Hz, this setting reduced the median entry request from 0.84 to 0.70 m/s². The median time to reach 90% of the entry peak increased from 0.41 to 0.96 seconds. Open-loop comparisons measure requested curvature and its timing. Vehicle response, lane completion, driver comfort and warning behavior under the candidate remain unmeasured.

The threshold and tail regression tests run offline in `selfdrive/controls/lib/tests/test_rampilot_lane_change.py`.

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

`rampilot/device.sh` installs RamPilot on the comma three from a git bundle and rolls back to the pinned baseline. Steps: `rampilot/INSTALL.md`. Offline tests: `rampilot/tests/test_device.sh`, plus an install and rollback of the real branch on a simulated device holding only the baseline. `install` reads the bundle's branch inside the device checkout, so the caller's directory does not matter (before, a folder whose `.git` pointed nowhere stopped it before its checks).

## Gas and brake: factory braking goes first (branch `rampilot-long`, held and off)

The gas-and-brake option stays off by default and held: not for installation. This part carries the comma four's priority forwarding to the comma three's F4 Panda.

- Priority forwarding (`rampilot/panda-patches/0002-priority-forwarding.patch`, applied after 0001 to sunnyhaibin/panda `7eab6fd6`). The F4 Panda sends each bus's messages one at a time through transmit mailbox 0 from a 416-slot queue, and a forwarded message joins the end of it: behind up to 414 waiting messages, or lost when the queue is full. With the option on, an 8-byte factory DAS_3 with a standard identifier and a valid checksum that requests braking or brake preparation now goes to the head of the bus 0 queue (`bxcan.h`, `can_send_front`). Older DAS_3 frames still waiting there (the comma's copies or forwarded factory frames) are removed first, so the truck's DAS_3 COUNTER never steps back; if the queue is still full, the brake frame replaces the oldest waiting message. A frame already in mailbox 0 goes first. Removed and replaced messages count as `tx_buffer_overflow`. The safety mode decides through a new optional hook, `safety_fwd_priority`, which the firmware asks only about a message it forwards and which is never true while forwarding is off; it never changes what is forwarded or blocked. A DAS_3 that isn't 8 bytes, or has a bad checksum, is still never blocked when the rule says so, but gets no priority. With the option off, and in every other safety mode, nothing has priority.

- A limit of the F4, not changed by this part (independent review, 12/2): every bxCAN error interrupt aborts whatever waits in mailbox 0 (`can_clear_send`, ABRQ0), a factory brake frame included. The frame is not sent and not echoed, the next queued frame goes out, and the safety mode keeps the aborted frame's COUNTER as the truck's, since nothing reports the abort. The factory module's next DAS_3 follows 20 ms later. The H7 retransmits instead and resets only on bus-off. Measured on this truck's recorded drives (`pandaStates` canState0.canCoreResetCnt, 36 drives, 28.5 driving hours): 260 aborts, 9.1 an hour, 14.8 per million bus-0 transmissions. Factory brake or brake-prep frames are about 0.5 % of bus-0 transmissions (71,273 in 22.7 hours of the replay set), so even if every abort found a frame in mailbox 0, about 0.05 brake frames an hour are lost, one in roughly 20 hours, each followed by the next 20 ms later. Pinned by `test_bus_error_aborts_the_brake_frame_in_the_mailbox`. Back-to-back aborts: the safety mode records a DAS_3 as on bus 0 when it is forwarded, not when the F4 confirms the transmission, so its 60 ms delivery timeout does not see aborts; in the queue-stall replay, 4 brake frames aborted in a row left the truck without a new DAS_3 for 80 ms (longest bus-0 gap 100 ms) and 6 for 120 ms (140 ms), with controls still allowed. The recordings (27.56 h, Panda counters sampled at 10 Hz) show no two aborts in the same 100 ms interval. Not changed here; reporting an aborted DAS_3 to the safety mode, or re-queueing an aborted priority frame, is a firmware change for later.
- Drop reports. When the bus 0 queue is full, a message cannot be queued at all; until now the rule had already counted an accepted comma copy, or a forwarded factory frame, as being on bus 0. The firmware now reports such a drop to the safety mode (`safety_tx_dropped`): the rule restores its record of the last DAS_3 on bus 0, so the COUNTER rule and the 60 ms delivery timeout follow what the truck has. A dropped factory frame is recorded as dropped, and the comma is allowed to fill its gap only with the byte-identical copy, also in a factory emergency window. While no DAS_3 has reached bus 0 since the Panda started, the delivery timeout counts from the engagement. Other messages lost to a full queue are lost as before, and ordinary frames still wait at the end of the queue.
- The comma's "not delivered" count. On the F4 a bus-0 echo (src 128) comes back only once the frame went out and another module acknowledged it (mailbox 0 transmit OK). A copy with added braking counts as not delivered when the truck got the factory frame instead, and also when it never came back at all (neither echoed nor refused) once the echo of a frame that reached the host after it arrives: that is what a copy removed or dropped by the queue looks like. The count orders by arrival and sending, not by the 4-bit COUNTER, matches echoes to frames by their bytes, and waits for the end of each update, so a refusal (src 192, which `carstate.py` now passes on) later in the same batch is not counted. It also handles the comma four's order, where an echo arrives before its frame.
- Time with interrupts off: removing waiting copies moves the messages behind them, at most 414 of 16 bytes in the F4 build (one four-word load and store each). That is estimated, not measured, at about 0.15 ms or less at the F4's 96 MHz, once per brake frame and only when the queue is long; in normal driving the queue holds a few messages. The F4's receive FIFO holds 3 frames, about 0.7 ms of traffic on a fully loaded 500 kbit/s bus. A bench measurement is still needed. Delivery on the wire (bus load, arbitration, bus-off) is not measured.
- Firmware: `panda/board/obj/panda.bin.signed` (sha256 `0e797194…`, 70,368 bytes, signature `7b2d84dbc4919d4a`) is built on the laptop with both panda patches and pinned in `rampilot/ALLOWED_BINARIES` with the safety tree and both patch files; `rampilot/device.sh` installs it only with `--panda-sha256`.

Checks on this branch:
- Chrysler Panda safety tests 243 passed (232 before), including priority (every engagement state, 4,000 random payloads with valid and invalid checksums, short frames with a checksum valid for their length, every address, the option off, a relay malfunction) and drop reports (a dropped copy undone, a dropped factory frame, an emergency window, the delivery timeout from the engagement, a drop mark that stays with its frame). The full opendbc safety suite: 5,134 passed (5,123 before), no failures before or after.
- Chrysler car tests 291 (281 before), including copies that never come back, echoes up to 20 frames late, an echo ahead of its frame and a refusal later in the same batch.
- The F4 firmware file was built twice with `panda-fw/tools/build_fw.sh`, from the local repository and from a fresh clone of the public repository: byte-identical, signed with the debug key as stock is; the bootstub is unchanged. Compared with the firmware it replaces, only the CAN queue and driver functions, the two new safety functions, the Chrysler rule and every mode's hook table (two new entries) change; three other functions differ only by moved addresses.
- On the PC: the queue code from the patched panda tree (8 tests, including 40,000 random steps against a model of the intended queue) and the F4 driver itself, `bxcan.h`'s receive and transmit interrupts on simulated bxCAN registers with the real queues and safety rule (15 tests: a brake frame first with older copies removed, full queues, the option off, a bad checksum, ordinary frames in order, frames waiting for mailbox 0, an older DAS_3 already in the mailbox going first, a dropped comma copy undone up to the delivery timeout, a dropped factory frame, the host link resuming, the echo after its frame, no echo without an acknowledgement, and a bus error aborting the frame in mailbox 0 and with an empty mailbox; every FIFO release and mailbox write checked). The PC build uses the test library's CAN packet layout (64-byte data, 72-byte queue slots); the F4 firmware's packets carry 8 data bytes (16-byte slots). The queue logic does not depend on the layout, and these tests say nothing about the F4's timing.
- Deliberate mistakes caught: 11 of 11 in the queue code, 8 of 8 in the driver (including the stock queueing), 22 of 25 in the safety hooks (the other 3 change nothing the firmware can reach: undoing twice restores the same values, with the option off nothing reads the flags, and every engagement sets its own time), 12 of 12 on the comma side.
- MISRA C:2012 with cppcheck 2.16.0 (opendbc's pinned version): opendbc's safety check and its mutation test pass, and panda's own check of the whole F4 and H7 firmware passes; the coverage tables and checker lists match the committed ones. Violations planted in the new safety hooks and next to the patched `bxcan.h` and `can_common.h` code are each reported. This was the first MISRA run on this branch, and it found two problems already in the firmware it replaces, both fixed here: three time checks in `chrysler_das_3_expire` written inside `if` conditions (rule 17.3; now assigned first, the same firmware bytes) and rule 8.7 (advisory) on `safety_fwd_hook`, which the patched firmware no longer calls (an inline suppression with that reason, as the comma four's branch has).
- Installer tests 111 of 111 with gawk and with mawk; the previous `device.sh` fails exactly the new directory check. Install rehearsal on a simulated comma three (offline, nothing contacted): the expected refusals, install with both patch pins and the firmware pin, the Panda check before and after a simulated flash, `verify`, and rollback to the stock firmware.
- Replay through the real Panda safety code and car side over 1,362 recorded segments of this truck's drives (8.08 million CAN batches), at 5, 15 and 25 ms host delay and in each comma mode (off, adding nothing, adding braking): identical to the firmware it replaces in every count, event list and timing histogram apart from the new priority counters. All 71,273 factory braking or brake-prep frames are forwarded, none blocked, and no refusal latches; priority went to exactly those 71,273 frames and to no other forwarded message (8,168,411 to 8,168,413 asked, by delay), with no mismatch against the rule.

## 3X and four

The comma four is on order. Newer sunnypilot already includes features the comma three build lacks:
- cruise-button speed control
- steering-tune settings
- newer driving models
- map speed limits

RamPilot's changes will be ported to that base after a baseline period on stock. The research notes are in the owner's private project folder. Old-build measurements are re-checked on the new device before reuse.

## Provenance

Changes and their evidence come from the owner's offline analysis of his own drives (2026-11-21). The advisor provides drive monitoring and reporting. Its reviewed source is included on the public `rampilot` branch.
