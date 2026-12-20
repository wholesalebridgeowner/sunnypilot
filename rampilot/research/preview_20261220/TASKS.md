# Claude and Codex | Engineering assignments

Work from the draft research PR. Keep changes within this directory, on separate review branches. Report commit hashes, tests, blockers and evidence in the PR. Do not merge, change installed branches, connect to the vehicle, deploy, or change safety limits, driver monitoring or takeover behavior. All work here runs offline.

## Design decision

Keep the existing camera plan as the reference and forecast road geometry separately. Calculate the residual motion from already issued commands before evaluating a new correction. Evaluate a single controller in replay. Do not stack another independent correction on the current torque controller. Compare with both recorded December 7 and the December 20 smooth highway sections. Neither the old branch nor the bend patch is an approved release.

## Claude owns road preview and data alignment

1. Implement a timestamped adapter for the actual CGWM plan, yaw rate, velocity and confidence. Verify plan versus direct curvature output selection and log the actual path in use. The 33 samples span 10 seconds. The roughly 0.50 second curvature evaluation point is a different quantity. Check units and sign against controller/horizon.py.
2. Build a causal road-distance index for independent earlier drives. Match using current and past fixes only. Require direction, correct carriageway and route confidence. Reject ramps, parallel roads, forks, gaps and stale data. The December 19 reversed trace is a falsification case. Reject it for operational matching.
3. Use shadow_preview.compare_preview to compare camera-only, historical-only and a confidence-weighted candidate at 0.5, 1, 2, 3, 5 and 10 seconds. Measure lead time and errors in entry, peak, curvature sign and exit location. Preserve the camera-only comparator when the prior is unavailable. Include negative cases and coverage.
4. Deliver preview_adapter.py, tests, synthetic examples and a short report of the measured limits. If full-rate plans are missing, expose that gap. Do not infer camera performance from GPS or substitute the known future trace.

## Codex owns response identification, In-Flight Comp and independent validation

1. Audit controller/compare.py against both pinned revisions. Retrieve full-rate inputs through the owner's authorized data workflow when available. Resolve local modifications, units, rate limits, roll, handoff and integral history before claiming faithful replay. Preserve the independent December 7 reproduction.
2. Estimate command-to-wheel and wheel-to-yaw response separately with uncertainty. Separate disturbance from response. Use only samples available at the forecast origin. Compare with constant yaw, current controller and zero pending motion on disjoint drives. The old twin underpredicted yaw variation by 31 percent. A scalar correction alone failed.
3. Populate shadow_preview.pending_motion with causal response estimates and Claude's road geometry. Compute predicted heading and offset relative to the lane at several times up to 3 seconds. Package this as a read-only shadow estimator. Compare a single preview-aware controller offline against unchanged code, December 7, no supplemental bend torque and earlier additive MPC. Retain the failed cases and report cases leaving the model envelope.
4. Deliver response_forecast.py, paired_replay.py, tests and an independent results table. Review Claude's timestamps and prove that replacing future samples cannot change a prediction. Claude should independently verify signs, units and failure cases in this work.

## Shared interface and acceptance

Use a common monotonic clock. Yaw is radians per second, curvature inverse metres and lateral distance metres. Left is positive. Convert controller-internal positive-right acceleration once at the adapter. Surface age, confidence, missingness and input provenance. Retain separate model, requested, sent and measured channels. Treat the 3:37 right bends and 3:38 left bend as development examples, never as the holdout.

Score the two directions separately at matched speeds and road curvature. Report lane range, peak inside and opposite exit offsets, time to settle, yaw and torque spectra, overrides, saturation, phase delay and degraded-input behavior. The 30.7 cm range and 1.19 cm/s² jitter figures came from separate short samples near 62 mph. Use them as exploratory goals only. Do not apply them as safety thresholds on the faster bends. Report uncertainty by drive and worst cases. No cherry-picking or dropping divergent runs.

A candidate should show repeatable improvement on unseen drives, without worse tracking, jitter, delay or degraded behavior. If the evidence is inconclusive, deliver the diagnosis and leave the controller unchanged. Independent safety review, full-rate validation and controlled testing remain outside this offline PR.
