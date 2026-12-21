# RamPilot × StarPilot offline hybrid

The [replay](replay.py) puts the pinned StarPilot lane correction and its curvature guard ahead of the Ram torque controller. One torque controller runs per case. The independent [trim check](diagnostic.py) examines individual decisions only. No vehicle integration, deployment or driver-monitoring changes.

## Results and decision

Hold the direct hybrid. At default 1.5 strength with supplemental torque removed, the change in mean inward pre-limit command over the first 120 ticks is +2.0, +22.3 and −22.2 for the two December 20 rights and left. The 0.5 strength changes are +0.7, +7.4 and −7.5. Both add inward command on the rights. Removing boost alone changed none of those first 120 ticks in the reference. During the long left the 1.5 centered replay hit the 350-unit limit on 788 bend ticks and 40 exit ticks. The recorded path keeps moving independently of the new commands, so this is a replay failure mode. No estimate of on-road saturation follows.

To isolate individual decisions, compare all alternatives at the same recorded PID integral. Mean inward command in equivalent units on a 350 scale follows.

| Central | Reference | Center 1.5 | Center 0.5 | Trim only |
|---|---:|---:|---:|---:|
| 15:37:06 R | 89.8 | 91.2 | 90.3 | 89.2 |
| 15:37:35 R | 52.3 | 63.4 | 56.0 | 52.2 |
| 15:38:28 L | 52.4 | 31.0 | 45.2 | 47.5 |
| Dec 7 median, 8 entries | 88.7 | 52.1 | 80.2 | 80.2 |

The center columns omit boost. Trim compares the 0.5 proposal to the unboosted controller at each recorded integral. It accepts only smaller commands with unchanged sign aligned to unmodified demand. This constrains individual command magnitude, with no guarantee of smooth transitions. It barely affects either right entry. During sustained turns the same rule can remove substantial steering. The first right's mean drops from 89.7 recorded to 51.2. Lower command is not a success metric. Rejection of opposite proposals can also create discontinuities. Do not use this diagnostic as a live controller.

## Scope and reproduction

- December 20 uses 4fd26a0d with soft pushback, 0.78 share and the inferred sensor shift held to the recorded observed error. December 7 uses 8c0f838f on its own logs without bend boost. Same study windows as ../star_review. Different roads and starting offsets limit the comparison. These are pinned controller bodies with harness adapters, not a reconstruction of every local edit, the full vehicle or the full StarPilot stack.
- The control branch consumes logged desired acceleration. Hybrid branches use modelV2 matched by exact plan stamp, clip the proposed curvature and run guard_applied. Generic StarPilot torque shaping is included for the prior harness but is not stacked into this hybrid. Settings use 0 m offset and 0.5 path preference. All scored windows require engaged assistance and no detected overrides, signals or lane changes. Warmup is four seconds except the 78132 anchor with two seconds because a pre-entry check failed earlier.
- [CSV](hybrid.csv) uses anchor seconds after midnight Central. Entry is the first 1.2 seconds, bend the remaining interval and exit the next five seconds. Signed values are positive inward. request is acceleration in m/s², same_i uses the logged integral, replay evolves each controller integral with recorded freeze timing. The delta fields subtract the corresponding reference. RMSE compares replay to recorded pre-limit commands. For trim only, request is the reference demand, replay fields are empty and step, limits and RMSE use same_i. All 33 native phase RMSEs are below one command unit. No simulated wheel, lane or camera response.
- Use Python 3.12, NumPy, pycapnp and the cereal reader described under ../entry, exporting read(filename) and log. Set RAM_LOG_DIR and RAM_LOG_READER. Run replay.py from an empty writable scratch directory with schema access. Compare the resulting hybrid.csv to the published copy. Run python -m unittest test_hybrid from this directory. The 5 tests cover trim behavior, source checksums and recorded-result regressions. The 7 shared preview tests also passed.
- Claude should validate the 35 m lane geometry across outside-start entries. Codex should test responsive wheel, heading and lane feedback before evaluating whole-bend travel, exit errors and command steps. Retain saturation failures. No release candidate.

## Source provenance

[StarPilotHQ/StarPilot at fe2b7d289c14d2c12674b3ad40e96f9506caea0e](https://github.com/StarPilotHQ/StarPilot/tree/fe2b7d289c14d2c12674b3ad40e96f9506caea0e) is included under upstream with its [license](upstream/LICENSE). Each file was verified against its Git blob ID. The previous star_review loader checks normalized SHA256 values and adapts imports for offline execution. Original paths follow.

- LICENSE
- openpilot/starpilot/lateral/lane_centering.py
- openpilot/starpilot/lateral/lane_clearance.py
- openpilot/starpilot/lateral/lane_tracking.py
- openpilot/starpilot/lateral/torque_shaping.py
- openpilot/starpilot/lateral/hkg_torque_policy.py
- openpilot/starpilot/lateral/generic_torque_policy.py
- openpilot/common/scalar_clip.py
- openpilot/common/filter_simple.py
- openpilot/common/pid.py
- openpilot/selfdrive/controls/lib/drive_helpers.py
