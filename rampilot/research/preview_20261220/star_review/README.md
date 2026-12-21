# StarPilot on the December 20 Ram entries

**Offline replay only.** The 3:38 left is the strongest candidate for further testing. Enabling lane centering in the replay reduced the early inward torque request on that left and gave no repeatable reduction on either right. This is evidence about commands. The changed truck trajectory, eventual exit and driver comfort are unresolved.

## Entry comparison

Average requested torque, positive into the bend, scaled to 350 before vehicle limiting. Each entry starts with the same trigger as [the full-rate study](../entry/README.md) and spans 120 control cycles. The first three columns are command levels. The final two are changes between paired StarPilot runs.

| Anchor CT | Recorded | Generic Ram | Generic + centering | Centering effect | Effect with shared initial state |
|---|---:|---:|---:|---:|---:|
| 15:37:06 R | 89.8 | 98.6 | 101.4 | +2.8 | +2.3 |
| 15:37:35 R | 52.3 | 61.9 | 84.2 | +22.3 | −0.4 |
| 15:38:28 L | 52.4 | 55.1 | 31.5 | −23.6 | −23.1 |
| Dec 7, eight medians | 88.7 | 76.3 | 48.8 | −43.0 | −22.1 |

Each median is independent. Six of eight December 7 entries began inside lane center. All three December 20 entries began outside. In the two outside-start right controls on Dec 7 (77715 and 78132), centering added 3.5 and 0.1 inward units respectively. There is no starting-position-matched left control. Speeds were 78.8–82.1 vs 82.6–85.0 mph, different roads. No tire attribution.

For the first and second right the early change in curvature request expressed as acceleration was +0.005 and +0.037 m/s². The left was −0.066. On the second right the shared-state change was −0.001. The controller history entering the bend matters. During the remaining bend the mean changes were −0.350, −0.102 and −0.691 m/s². That late response cannot prevent the initial crossing. Step sizes in results.csv are changes in requested torque per tick, not passenger vibration.

## What the source does

Inspected [StarPilot stable at fe2b7d2](https://github.com/StarPilotHQ/StarPilot/tree/fe2b7d289c14d2c12674b3ad40e96f9506caea0e/openpilot/starpilot/lateral). The logged RAM_1500_5TH_GEN is torque controlled. This study selects the generic StarPilot policy explicitly. No claim about the installed default, vehicle admission or a learned Firestar profile.

- controller_selection.py and torque_extension.py route generic torque to GenericTorquePolicy. Its parent hkg_torque_policy.py combines a delayed curvature request with filtered, bounded change in demand. Feedforward uses the current request. This differs from using the delayed request alone in the separate standard branch.
- generic_torque_policy.py recognizes the Ram specifically. With valid hands-off inputs it reduces feedback by up to 60% and friction by up to 48% near center. The demand weight fades to zero by 0.85 m/s². A separate release of old torque falls to zero at 14 m/s (31 mph). It cannot explain highway results.
- lane_centering.py compares plan and lane geometry at 35 m at these speeds. It uses qualification checks, a nominal 8 cm deadband, smoothing, bounded correction rate and delayed tracking checks for position trim. controlsd.py applies the candidate before final curvature limiting. This is not a 10-second steering solution.

## Limits and follow-up

Model frames, wheel response, roll, and recorded limiting history stay fixed. As alternative requests diverge, feedback keeps reacting to the original truck. On the long left the centered run even reaches the 350-unit bound. Treat later torque and exit values as replay diagnostics only. Do not interpret those commands as the steering a live closed loop would have produced.

The short sensitivity test propagates differential pre-limit commands from a common zero deviation through the earlier study's 100 Hz bicycle approximation, for 1.2 s only. Four transport delays (0.30/0.50/0.70/0.80 s), two gains, two time constants and three stiffness multipliers give 48 cases. The paired centering-only median displacement on the left is only −0.08 cm by 1.2 s (range −2.36 to approximately zero), despite a large mean command change. This illustrates how late the change arrives. Uncalibrated sensitivity only. No new camera frames, EPS limits, simulated driver or reliable whole-bend lane prediction.

Claude should check lane-relative heading and 35 m geometry before entry, especially on the rights. Codex should carry the pre-entry state forward and compare a responsive camera and wheel model against the common-state control. Hold out additional bends matched by approach offset, heading, direction and demand. Keep lane centering, Ram shaping and supplemental bend feedforward as separate interventions.

## Reproduce

Use Python 3.12, NumPy, SciPy, pycapnp and the matching cereal reader from the prior entry study. Work in an empty scratch directory. RAM_LOG_READER should export read(filename) and log. Set RAM_LOG_DIR as in ../entry/README.md. Set STAR_SRC to a flat directory containing these files from the pinned commit under openpilot. SHA256SUMS checks the source after normalizing trailing whitespace.

- common/{scalar_clip,pid,filter_simple}.py
- selfdrive/controls/lib/drive_helpers.py
- starpilot/lateral/{lane_tracking,lane_clearance,lane_centering,torque_shaping,hkg_torque_policy,generic_torque_policy}.py

Run run.py once with PAIRED unset and once with PAIRED=1, then metrics.py. The harness runs pinned method bodies with local import adapters. It uses 100 Hz ticks, the exact model stamp referenced by controlsState, 20 Hz model frames, logged liveDelay for lateralDelay, Ram factor 2, friction 0.05, zero deadzone, logged wheel-derived acceleration, and linear torque conversion. It assumes healthy host inputs and omits optional learned refinements, turn assistance, unrelated platform extensions and the separate body envelope. Centering uses zero offset, strength 1.5 and model preference 0.5. Warmup starts four seconds before each trigger with the logged integral. PAIRED copies the off-state at the trigger and starts lane correction there. This isolates the effect of prehistory. All 11 windows passed active/no-press/no-blinker/frame-age checks. Lane controller qualification was 100% in scored frames.

The CSV identifies cases by Central seconds after midnight. Entry, remaining bend and five-second exit are reported separately. The raw column is logged controller demand, centered is the replayed centered demand, delta compares centering on vs off, all in m/s². Signed lane position is recorded only. Policy displacement compares generic off to recorded commands, centering displacement compares paired on to off. Results contain no raw log dumps.
