# RamPilot | December 17 morning steering comparison

Mark wants his own comfortable driving to serve as the reference. He describes frequent, very small corrections. Test whether assisted steering produces larger, slower reversals that move the truck side to side even when the swing detector stays quiet. Also test whether tight centering is causing repeated corrections. Both are hypotheses.

## Driver markers (Central standard time, UTC−6)

- 08:36 (14:36 UTC) — manual steering starts, adaptive cruise remains active, lane keeping off.
- 08:40 — first manual lane change. A second followed roughly 42 seconds later. The corrected first marker is 08:40.
- Around 08:43 — left pass. Check whether ACC actually decelerated, when the perceived lead changed and how this aligned with lane crossing. The driver described potential braking.
- 08:48 (14:48 UTC) — driver reports returning steering to Comma. Confirm the actual transition and subsequent overrides in telemetry.

## Data and coverage

Read private Railway ram-drive-log-bridge / ram-drive-logs. Find the logs/ route ending in 00000459--9d9fe1f696. At handoff 57 qlogs (0–56) and 27 rlogs (1–27) were visible. Re-list before analysis. Verify capture times from clock anchors and monotonic timestamps, never upload times. Verify the running commit and lateral engagement independently of cruise state. Report gaps and restrict each comparison to verified coverage. Keep raw telemetry and device identifiers private.

## Analysis requested

1. Match straight and mild-curve sections by speed, curvature and lane confidence. Separate lane changes, braking, bumps, overrides and transitions. Report usable duration and sample counts by mode.
2. Align steering angle, rate, driver torque, commanded steering and actual yaw with lane offset, drift velocity and lane confidence. Account for road curvature and sensor noise. Compare correction amplitude, frequency, delay, overshoot and time to settle. Distinguish wheel movements from sustained truck motion.
3. Use calibrated vehicle-frame acceleration and gyro where available. Account for gravity, mounting orientation and road bank. Compare lateral and longitudinal acceleration and filtered jerk. Document filtering. Show synchronized plots of representative human corrections and assisted meandering.
4. Replay the existing swing detector. Identify missed cycles and the exact gates responsible. Compare against the driver's baseline and line clearance. Test any proposed metric on held-out drives before drawing conclusions.
5. Review all three lane changes separately. Check lead continuity, relative speed, ACC behavior, blind-spot state and any validated rear tracks. Keep 0x2B1 and 0x332 interpretations provisional. Revisit highway gap in seconds and meters at matched settings using RAM_FOLLOWING_CAN_AND_MEANDERING_2026-12-17.md. Separate observed spacing from commanded targets.

Return findings, uncertainty, annotated timestamps and offline tests on PR #2. Preserve collision safeguards. No live tuning, deployment or automatic steering re-engagement.
