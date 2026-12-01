# RamPilot on the comma four

RamPilot is Mark Werner's own build of [sunnypilot](https://github.com/sunnypilot/sunnypilot) for his 2021 Ram 1500 Limited EcoDiesel (platform `RAM_1500_5TH_GEN`). This branch, `rampilot-four-port`, carries the comma three build's changes to the comma four.

**This is driver-assistance software. The driver stays responsible and keeps hands on the wheel.**

Base: sunnypilot `release-mici` v2026.002.004 (`802cfde`), the comma four release. The comma three build is branch `rampilot-lc-steer-back` (sunnypilot 0.10.1); its `RAMPILOT.md` has the evidence behind each change.

## Driving controls

1. **Blind-spot data at startup.** Stock turns blind-spot support on only if the blind-spot message (BSM_1) shows up in the one-second startup fingerprint. On this truck it once arrived 0.31 s late and blind-spot support stayed off for the whole drive. On `RAM_1500_5TH_GEN` only, and only when BSM_1 is missing, startup keeps listening for up to 3 s more (`opendbc/car/chrysler/rampilot_bsm.py`).
2. **Lane-change smoother, two limits.** During a model lane change only the rate of the requested curvature is limited: 0.75 m/s³ for the first swing toward the new lane, 2.5 m/s³ for everything after it (stock allows 5.0, and stock `clip_curvature` still runs afterwards). `selfdrive/controls/lib/rampilot_lane_change.py` is the same file as the comma three build's. In `controlsd.py`, lateral control off and a valid `lateralManeuverPlan` both pass the request through as stock and pause the smoother, so coming back inside the same lane change does not start a new gentle first swing.
3. **Blinker pause counted once per cycle.** `publish()` reuses the cycle's lateral-active decision instead of calling `get_lat_active()` again, which advances sunnypilot's blinker-pause countdown. This release already updates the steering-limit flag in steering-only mode.
4. **No steering-calibration learning in reverse** (`paramsd`), as in newer openpilot.
5. **Loop timing.** The Python `Ratekeeper` resets its next deadline after a missed interval.
6. **Chrysler checksum** by table lookup, the same result as the bit loop for every two-byte payload.
7. **Steering-delay selection.** The configured fixed delay applies when live delay learning is off; a received live sample applies when it is on; the stored value applies until the first sample. Covers the controller, both model paths and the torque estimator.

Unchanged by items 1-12: Panda firmware and safety code, torque and rate limits, driver monitoring, and driver override or disengagement. Item 13 (gas and brake, off by default) changes the Chrysler Panda safety code and the H7 Panda firmware file; torque and rate limits, driver monitoring and driver override stay as they are.

## Display on the comma four's screen

8. **Blind-spot data unavailable notice.** When a `RAM_1500_5TH_GEN` starts without blind-spot data, the screen shows a short notice for the first seconds and above each lane-change prompt; occupied-lane, steering-limit and collision warnings take priority. Event `rampilotBlindSpotUnavailable` is number 24 in `cereal/custom.capnp`, after the four's existing event numbers.
9. **Truck speed-limit sign** in the MICI road view, from the truck's own speed-limit broadcast, published to its own display field (`ramHudSpeedLimit`) so sunnypilot's speed assistance keeps reading its original field. The sign shows only when the reading comes from the current drive and is fresh.
10. **EcoDiesel panel**, firmware-gated. While its validation switches are off (as shipped), the whole panel is hidden. Once switched on, fuel shows only after it matches the dash exactly, and DPF regen reads Unknown until it is validated and fresh. The sign and panel give way to alerts, active blind-spot indicators and Reverse.
11. **Readouts can never stop driving or the screen.** The decoding runs inside `card`'s loop, whose `carState` drives steering. Any failure in decoding or publishing the readouts clears them, turns them off for the drive and logs once; `card` carries on. On the screen, a failure in drawing them hides them until the screen restarts, and the stock HUD, blind-spot icons and alerts keep drawing.

`cereal/gen/cpp` and `openpilot/cereal/gen/cpp` are regenerated for the new event and fields. This release ships prebuilt binaries; the screen is Python and reads the schema at runtime, and an older native reader keeps the original speed-assist value.

## Phone dashboard

12. **The same readouts on the phone.** `rampilot/dash` is the comma three's phone dashboard service, off by default and started by hand while parked (`rampilot/dash/README.md`). On the comma four the screen feeds it from `selfdrive/ui/sunnypilot/screen_dashboard.py`, called from the UI state's existing update: no new subscriptions, at most two nonblocking packets a second, silent when the dashboard is off, and sent only when the screen itself would draw the readings. The phone builds its sign and diesel rows with the screen's own functions, so units, rounding, wording and hidden or Unknown states match. A failure in the feed turns it off until the screen restarts; it can never stop the screen. The packet format is the comma three's plus one optional entry with the screen's unit choice; the comma three's service reads it.
    - The phone lags the screen by up to about 1 s, keeps the sign when the comma's screen gives that corner to a blind-spot icon, Reverse or an alert, and shows nothing without the advisor running.

## Gas and brake control (branch `rampilot-four-long`): OFF by default, release held

13. **The comma can only add braking** (`rampilot-long`, comma three release 27c3bf3, ported). Same param gating as on the
    comma three: nothing changes unless `AlphaLongitudinalEnabled` is set, which sets Panda safety bit 4 on the Ram DT.
    Then the comma answers each factory DAS_3 with a copy that may only add braking; the Panda checks every copy
    against the factory frame, never blocks a factory frame that requests braking or brake preparation, passes factory
    frames for 2 s after a factory emergency frame, and hands bus 0 back to the factory after refusals or silence.
    `opendbc/car/chrysler/rampilot_long.py` is the comma three's code (one comment corrected, below); the Panda rule is
    the comma three's code with the four's helper names. The four's Panda is an H7: `panda/board/obj/panda_h7.bin.signed`
    (sha256 `0dd5f29e…`, signature `9a6ce536d33d9225`) is built on the laptop from this tree with
    `rampilot/panda-patches/0001-packet-aware-forwarding.patch` (H7 `fdcan.h`) and pinned in `rampilot/ALLOWED_BINARIES`;
    `rampilot/device.sh` installs it only with `--panda-sha256`. The comma three's open blockers (Codex items 57-59: queue
    saturation, late service, receiver-side delivery) apply here unchanged; this port does not clear them. Not for
    installation.
    - Differences from the comma three, each forced by the four's code: the four already reports resume and accel
      button presses, so the comma three's duplicate button events are dropped (a released button, and an ACC - press,
      are not a confirm); the warning is event 25 and the CarStateSP fields are 18-21; on the four's 1.9-inch screen the
      warning reads "No Comma Brake" / "Factory cruise only"; after a readout fault (item 11) turns the display decoding
      off, gas-and-brake mode turns the braking observation back on and the readouts stay off.
    - Cruise buttons: the four's stock Panda rule lets the comma press ACC + and - while controls are allowed. With this
      option on, the Panda refuses both, as on the comma three: the comma may press cancel at any time and resume while
      controls are allowed. With the option off, the stock rule is unchanged.
    - The four's pandad writes no `PandaSignatures` parameter (the comma three's does). `device.sh` reads the Panda's
      state from pandad's own swaglog lines in the order written: its "connected, version …, signature …, expected …"
      line, then "starting pandad", which pandad reaches only after the Panda reports exactly the file's full signature.
      `verify` also requires that check to come from the installed checkout. The device clock can read an older date
      early in a boot, so log times are shown but never used for ordering.
    - A bus-0 echo on the H7 means the Panda queued the frame for transmit, not that the truck's modules received it;
      the warning's "not delivered" count measures what the Panda sent.
    - The tree's `panda/board/obj/panda_h7/main.elf` and `main.bin` stay stock beside the RamPilot
      `panda_h7.bin.signed` (the installer refuses any change to them): debugging the RamPilot firmware needs the ELF
      from the laptop build, not the one in the tree.

## Not on this branch

- The drive advisor lives in its own repository and has its comma four changes on its own branch (`advisor-four`).

## Checks (offline)

- RamPilot tests on this release in WSL (x86-64, no network): lane-change smoother 41 tests and 6 subtests (including the real `cereal` left/right mapping and the four's own `controlsd` statements run cycle by cycle through stock `clip_curvature` with real `modelV2` messages; swapping left and right, or dropping the pause, makes these fail); steering-limit and blinker gate 7; steering delay 7; reverse calibration 3; Ratekeeper 3; checksum 3; blind-spot startup 11; blind-spot notice 7 and 7 subtests; display fields, speed limit, diesel, MICI readouts and readout isolation 29 and 34 subtests (removing either readout guard makes its test fail); phone dashboard service 30; screen feed and phone/screen parity 39, including real CAN through the Chrysler decoder with the diesel switches off, on and partly on, all 22 speed-limit samples in both units, stale and new-drive cases, the decoder fault and 2,000 random messages, with 18 deliberate mistakes all caught. None skipped.
- With x86 builds of the four's compiled Python modules on a test copy, the nearby stock suites give the same results with and without this branch: `selfdrived` 20 passed (13 stock plus the notice), blinker pause, lane change and lane-turn tests 56, `calibrationd` 7, `torqued` 1, `latcontrol` 4, `longcontrol` 3, leads 1, UI 50. Failures that need missing PC packages or native builds (`casadi`, `rednose`, the MPC libraries, `test_params`, one `lagd` case, `test_raylib_ui`) fail the same way on the unmodified release.
- The notice's test reloads the event tables to switch to the comma four's layout; it now restores the original modules afterwards, because reloading them again left the stock state-machine tests holding stale tables.
- Stock `clip_curvature` and its limits are the same as the comma three's, so the comma three's offline replay of the smoother on 110 recorded lane changes describes the same request path.
- Install rehearsal on a simulated comma four (stock release, updates on, a staged update waiting) with `rampilot/device.sh` from the comma three branch: refusals while onroad, for the wrong commit and for a short hash; install; tree equal to the branch; `verify` with the four's process names; rollback to the stock release with updates restored.
- Gas and brake (item 13), on this branch:
    - Chrysler Panda safety tests 292 passed, including the cruise-button rule with the option on and off. Four `test_tx_hook_on_wrong_safety_mode` cases fail the same way on the unmodified release: its stray `test_release_build.py` has no transmit list. The full opendbc safety suite, with that stray file set aside, fails only where the unmodified release does.
    - Chrysler car tests 288 (including an ACC - press during a stop hold). `selfdrived` and RamPilot tests 86; with the x86 overlay, `selfdrived` 57 (13 stock, 7 notice, 37 warning).
    - This branch's installer 144 (with gawk and with mawk), including pandad's log read in the order written, a check from another checkout, a failed or unfinished flash, an unsupported Panda, a late onroad, the default branch and a run from any directory; its install rehearsal on a simulated comma four with no `PandaSignatures` parameter, 31 checks: refusals, install, the simulated flash in pandad's own log lines, `verify`, and rollback to the stock firmware. Seven deliberate installer mistakes were each caught.
    - The H7 firmware file (sha256 `0dd5f29e…`) was built twice from clean copies and again from this tree: byte-identical, signed with the debug key as stock is; the bootstub is unchanged.
    - Replay over the comma three's 603 recorded segments at 5, 15 and 25 ms host delay gives exactly the comma three release's results: all 15,338 factory braking or brake-prep frames forwarded, none blocked, and no refusal latches.
    - MISRA C:2012 with cppcheck 2.16.0 (opendbc's pinned version, built from the upstream source): opendbc's safety check and its mutation test pass, and panda's own check of the whole H7 firmware (board/main.c with the patched fdcan.h) passes, on this branch and on the unmodified release alike; the coverage tables and checker lists match the ones committed. Violations planted inside the gas-and-brake rule, the forwarding hook and next to the patched fdcan.h call are each reported. The firmware check flagged rule 8.7 (advisory) on `safety_fwd_hook`, which the patched firmware no longer calls; it carries an inline suppression with that reason, as stock code does for similar cases (a comment: the firmware bytes are unchanged).
    - The porter's 11 deliberate mistakes (Panda rule, car side, warning) are each caught on this tree.
    - The Controls Mismatch test builds a fresh event table, because the stock alert-manager test changes the durations of randomly chosen shared alerts and never restores them; before that, it failed on 14 of 25 seeded orders.

An independent review of the gas and brake port found one blocking and one important problem, both fixed here: the comma four's pandad writes no `PandaSignatures`, so the installer could never confirm the Panda (it now reads pandad's log), and the comma could press ACC + and - with the option on (the Panda now refuses both). It confirmed the Panda rule matches the comma three's in behaviour, the H7 forwarding order, the readout-fault interaction, the gating and the schema. Its minor notes, all addressed: the H7 echo meaning, the short screen title, the Controls Mismatch test order, two test gaps (ACC - as a confirm; the second offroad check), the stock `main.elf` beside the RamPilot firmware, and the default branch name.

An independent review of the driving controls found no blocking or important problems. Its notes on behaviour:
- With live delay learning off, the model, the controller and the torque estimator now use the configured delay (steerActuatorDelay plus the set extra delay). With learning on, the setting this truck uses, nothing changes. A changed setting takes up to about 3 s to reach every process.
- The blinker-pause re-engage delay now lasts the time that is set; stock counted it down twice per cycle. At the default of 0 s there is no difference.
- A lane change that starts between 20 mph (8.94 m/s) and 9.0 m/s gets no gentle first swing, as on the comma three.
- `carState.cumLagMs` stays small after a stall; nothing reads it for control.

A separate independent review of the display additions found no blocking or important problems. It regenerated the bindings and found them byte-identical to Cap'n Proto 1.0.1 output; it confirmed that event 24 is PERMANENT-only, never affects engagement, and yields to FCW, steering-limit and occupied-lane alerts; and an 8,000-step random CAN test raised nothing. Its minor notes:
- Logs containing event 24 can only be read by number, not by name, in an unmodified sunnypilot checkout or tool. A future upstream event 24 or CarStateSP field 1 would collide on rebase, which the schema compiler catches.
- The sign decoder runs on any `RAM_1500_5TH_GEN` with the code table seen on this US truck; codes outside the table leave it blank.
- In metric units, a three-digit set speed shown in the 2.5 s after a change can overlap the sign (estimated from font metrics, not rendered). Imperial is clear.
- `openpilot/cereal/gen/cpp` was already older than the schema on the base release for every file; nothing in a prebuilt release compiles it.

Not measured: the comma four's hardware timing and rendering, the truck's response on this release, and how this release's model requests lane changes on this truck. The 0.75 and 2.5 m/s³ limits and the half-swing rule were set from comma three drives; the lane changes recorded on the four during its stock period get the same offline replay before this branch is installed.
