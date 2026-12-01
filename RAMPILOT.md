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

Unchanged: Panda firmware and safety code, torque and rate limits, driver monitoring, and driver override or disengagement.

## Display on the comma four's screen

8. **Blind-spot data unavailable notice.** When a `RAM_1500_5TH_GEN` starts without blind-spot data, the screen shows a short notice for the first seconds and above each lane-change prompt; occupied-lane, steering-limit and collision warnings take priority. Event `rampilotBlindSpotUnavailable` is number 24 in `cereal/custom.capnp`, after the four's existing event numbers.
9. **Truck speed-limit sign** in the MICI road view, from the truck's own speed-limit broadcast, published to its own display field (`ramHudSpeedLimit`) so sunnypilot's speed assistance keeps reading its original field. The sign shows only when the reading comes from the current drive and is fresh.
10. **EcoDiesel panel**, firmware-gated. While its validation switches are off (as shipped), the whole panel is hidden. Once switched on, fuel shows only after it matches the dash exactly, and DPF regen reads Unknown until it is validated and fresh. The sign and panel give way to alerts, active blind-spot indicators and Reverse.
11. **Readouts can never stop driving or the screen.** The decoding runs inside `card`'s loop, whose `carState` drives steering. Any failure in decoding or publishing the readouts clears them, turns them off for the drive and logs once; `card` carries on. On the screen, a failure in drawing them hides them until the screen restarts, and the stock HUD, blind-spot icons and alerts keep drawing.

`cereal/gen/cpp` and `openpilot/cereal/gen/cpp` are regenerated for the new event and fields. This release ships prebuilt binaries; the screen is Python and reads the schema at runtime, and an older native reader keeps the original speed-assist value.

## Phone dashboard

12. **The same readouts on the phone.** `rampilot/dash` is the comma three's phone dashboard service, off by default and started by hand while parked (`rampilot/dash/README.md`). On the comma four the screen feeds it from `selfdrive/ui/sunnypilot/screen_dashboard.py`, called from the UI state's existing update: no new subscriptions, at most two nonblocking packets a second, silent when the dashboard is off, and sent only when the screen itself would draw the readings. The phone builds its sign and diesel rows with the screen's own functions, so units, rounding, wording and hidden or Unknown states match. A failure in the feed turns it off until the screen restarts; it can never stop the screen. The packet format is the comma three's plus one optional entry with the screen's unit choice; the comma three's service reads it.
    - The phone lags the screen by up to about 1 s, keeps the sign when the comma's screen gives that corner to a blind-spot icon, Reverse or an alert, and shows nothing without the advisor running.

## Not on this branch

- The drive advisor lives in its own repository and has its comma four changes on its own branch (`advisor-four`).
- Gas and brake control (`rampilot-long`) is being ported to the comma four separately, and stays held and off.

## Checks (offline)

- RamPilot tests on this release in WSL (x86-64, no network): lane-change smoother 41 tests and 6 subtests (including the real `cereal` left/right mapping and the four's own `controlsd` statements run cycle by cycle through stock `clip_curvature` with real `modelV2` messages; swapping left and right, or dropping the pause, makes these fail); steering-limit and blinker gate 7; steering delay 7; reverse calibration 3; Ratekeeper 3; checksum 3; blind-spot startup 11; blind-spot notice 7 and 7 subtests; display fields, speed limit, diesel, MICI readouts and readout isolation 29 and 34 subtests (removing either readout guard makes its test fail); phone dashboard service 30; screen feed and phone/screen parity 39, including real CAN through the Chrysler decoder with the diesel switches off, on and partly on, all 22 speed-limit samples in both units, stale and new-drive cases, the decoder fault and 2,000 random messages, with 18 deliberate mistakes all caught. None skipped.
- With x86 builds of the four's compiled Python modules on a test copy, the nearby stock suites give the same results with and without this branch: `selfdrived` 20 passed (13 stock plus the notice), blinker pause, lane change and lane-turn tests 56, `calibrationd` 7, `torqued` 1, `latcontrol` 4, `longcontrol` 3, leads 1, UI 50. Failures that need missing PC packages or native builds (`casadi`, `rednose`, the MPC libraries, `test_params`, one `lagd` case, `test_raylib_ui`) fail the same way on the unmodified release.
- The notice's test reloads the event tables to switch to the comma four's layout; it now restores the original modules afterwards, because reloading them again left the stock state-machine tests holding stale tables.
- Stock `clip_curvature` and its limits are the same as the comma three's, so the comma three's offline replay of the smoother on 110 recorded lane changes describes the same request path.
- Install rehearsal on a simulated comma four (stock release, updates on, a staged update waiting) with `rampilot/device.sh` from the comma three branch: refusals while onroad, for the wrong commit and for a short hash; install; tree equal to the branch; `verify` with the four's process names; rollback to the stock release with updates restored.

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
