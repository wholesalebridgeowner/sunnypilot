# RamPilot next-generation lateral control: Claude's offline study (PR #65), 2026-12-21

Offline research only. Nothing here was installed, deployed or run on the truck. No safety limit, driver monitoring,
override or takeover behaviour changed. Panda limits, the integrator freezes, the hand-off and every alert are as in
4fd26a0 and v4.

## Revisions reviewed before this work

- PR #65 head `1eebdea6b` (`research/ram-preview-20261220`).
- ChatGPT: `c994941` (full-rate curve entry), `5d1deea` (StarPilot Ram research), `1b28fbc` (hybrid with exact
  StarPilot source), `fa0ad55` (closed-loop hybrid replay, straight-road scan). README, TASKS, reports, Python and CSVs.
- Codex: validation `662030f7c` on `research/codex-ram-identification-65`; PR comments 7916042803, 7916340169,
  7916597960, 7916708842; review channel #118 (46b strict full-rate clearance, segment 104 geometry flag).
- PR #66 `ecbc65503` (telemetry retention): acknowledged. It is logging only and touches no steering code; Codex
  reviewed it. Not reviewed in depth here.
- An independent audit agent's read of ChatGPT's `fa0ad55` package (findings in section 10).

## 1. Result in one paragraph

The straight-road weave since the tire change is mostly made by the soft push back that 48cb508 introduced and
4fd26a0 kept: it halves the proportional push on every small error, whether the truck is already closing that error
or drifting further away. On the fitted winter-truck model, turning it off removes most of the added weave; keeping it
only for the part of the error the truck is already closing (a "closing gate") keeps the comfort it bought on quick
swings. **Candidate: v4 + closing gate ("A on v4"), `research/claude-nextgen-65`.** In closed-loop replay of recorded
drives it brings slow straight-road weave back to the Dec 7 level at 62–86 mph (3.09 vs Dec 7 3.12, 4fd26a0 4.46) and on
the Dec 20 straights (3.91 vs 4.00), most of the way at 45–62 mph (4.01 vs 3.55, 4fd26a0 5.80), keeps quick swings below
Dec 7 on the winter truck (equal on the Dec 7 truck, 2.70 vs 2.67), and keeps Dec 20 bends within 1 cm of v4. Its cost is a little more fast
jiggle and more small pushes than v4. It is a model result on recorded roads, not a road result.

## 2. Straight-road meandering (task 1)

### 2.1 Same road, Dec 7 vs Dec 20 (Codex 7916340169: separate bias, slow weave, jitter and line quality)

GPS-matched straight 1 km stretches of the Dec 7 road that the Dec 20 drive (46b) also drove, lateral control active,
no press, blinker or lane change, min line probability ≥ 0.7. 10 shared stretches.
Table: `results/decomp_433_46b.txt`; tool: `logs/qx_decomp.py` (wraps `qx_sameroad.py`).

| Shared stretches (n = 10), medians | Dec 7 (433) | Dec 20 (46b) | Dec 20 larger |
|---|---|---|---|
| Steady bias, cm (− = right of centre) | −2.6 | −11.5 | further right in 8/10 |
| Absolute lane RMS, cm | 8.7 | 15.6 | 9/10 |
| Slow weave 0.06–0.24 Hz, cm | 5.4 | 7.0 | 9/10 |
| Lane offset 0.25–0.95 Hz, cm | 1.50 | 1.35 | 6/10 |
| Gyro yaw·v 0.75–1.5 Hz, m/s² | 0.025 | 0.026 | 5/10 |
| Command 0.75–1.5 Hz, m/s² (10 Hz) | 0.009 | 0.013 | 8/10 |
| Inertial path weave (gyro, camera-free), cm | 6.4 | 9.5 | 9/10 |
| Min line probability | 0.997 | 0.990 | never higher (0/10) |
| Lane width SD, cm | 3.2 | 4.1 | 8/10 |
| Lane width, m | 3.42 | 3.33 | narrower 10/10 |
| Speed, mph | 69.0 | 72.0 | 8/10 |

Reading:
- **Slow weave is real truck motion, not only camera noise.** The camera-free inertial path (double integral of gyro
  yaw × speed, quadratic trend removed) is larger in 9 of 10, by a ratio (1.49) at least as large as the camera's
  slow band (1.30).
- **Rapid jitter did not grow.** Lane offset above 0.25 Hz (median lower, larger in 6/10) and gyro 0.75–1.5 Hz
  (5/10) are about equal. The commanded
  lateral acceleration has a little more 0.75–1.5 Hz content (0.013 vs 0.009).
- **A right bias grew by about 9 cm**, and the measured lane is 9 cm narrower on every shared stretch. Narrower on
  the same road suggests a different lane or a different camera width estimate; the logs cannot tell which.
- **Line quality is slightly lower on Dec 20** (daylight; Dec 7 was at night). This is a confound for camera
  amplitudes, which is why the inertial path is reported beside it.
- **Codex's "lower absolute lane RMS in 8/13"** comes from speed-matched pairs on different roads. On the one road
  both drives share, absolute RMS is higher in 9/10. Both are true for their sets; the same-road set controls road
  geometry and lane width, the speed-matched set does not.
- Codex's segment-104 flag (+54 cm, 0.90 m centre-to-line) is not in these windows.

### 2.2 Commute series (same road, Dec 11 summer-tire reference = 1.0)

Camera slow weave ratio vs 444 (6e514bb, Dec 11, dark): 454 (Dec 15, tire day, cce066c) 1.40, 8/10 larger;
458 (Dec 16, 99fe323) 1.63, 6/6; 45d (Dec 17, 99fe323) 1.48, 11/12; 462 (Dec 18, 48cb508, daylight) 2.00, 10/10.
The rise starts on tire day with the old straight-road arithmetic and grows with the soft-push builds.

### 2.3 What changed in the truck (fitted plant, 62–86 mph)

| | Dec 7 | Dec 17–18 |
|---|---|---|
| Gain K (turn per torque) | 1.46 | 1.86 (+27%) |
| Delay | 0.26 s | 0.22 s |
| Friction (Dahl s / Fm) | 1.47 / 0.17 | 3.80 / 0.23 |
| Wheel play | 0.06 | 0.10 |

torqued's learned factor moved 1.51 → 1.95 (×1.29) over the same period, an independent confirmation of the gain.
Slow-band phase on the shared road: request → yaw tracking gain 0.73 (Dec 7) vs 0.56 (Dec 20), phase −41° vs −44°;
camera law (lane → request) 0.85/−127° vs 0.83/−128° (coherence 0.74–0.83). **The camera's request law did not change;
the truck follows slow requests less.** That fits a controller giving less push on small slow errors.

## 3. Does the controller know the truck is already moving toward its target? (task 2)

No. The torque PID has P and I only (`k_d = 0`, no error rate passed). 4fd26a0's soft push back scales P by
`p_scale(error, v)` (0.5 at small errors above 45 mph) regardless of the error's direction of travel. On a growing
error it gives up half the push exactly when push is needed; the integrator and the camera then catch up late, which
is the slow weave.

Ablations on the winter model, 62–86 mph, 33 windows (slow weave, cm):

| Variant | Slow |
|---|---|
| Dec 7 controller | 3.12 |
| 4fd26a0 | 4.46 |
| 4fd26a0, soft P off | 3.41 |
| 4fd26a0, push share 1.0 only | 4.06 |
| Rate damping kd 0.1 | 3.93 |
| Frequency split at 0.25 Hz | 3.58 |
| Sharper friction comp (0.05 over 0.15) | 3.77 |
| Extra integral (ki 0.6 / 0.9) | no better |
| **Closing gate (A)** | **3.57** |
| **A on v4** | **3.09** |

## 4. Integral, persistence, heading, reversal timing, mechanics, delay (task 3)

- **Integral.** Raising the integral share or gain did not reduce weave. The existing freezes (safety limit, press,
  < 5 m/s, hand-off yield) are untouched. I did not independently reproduce ChatGPT's "integral ≈ half the extra
  torque entering R2"; Codex finds both centering and integral matter there.
- **Correction persistence / reversals.** Fewer reversals came with more slow weave in 4fd26a0: halving P everywhere
  lengthens each correction. The gate restores stock P on growing errors and keeps the soft P on closing ones.
- **Heading.** The camera law weights heading 1.1 and offset 0.5 per its fit; unchanged between Dec 7 and Dec 20.
- **Mechanics / delayed feedback.** In the fitted model, the larger friction and play after the tire change let a
  halved push stall before the truck answers. Motion-sensor feedback (4fd26a0/v4) helps quick swings; it does not fix the slow band.
- **Stiffness reset.** paramsd resets stiffness to 1.0 every drive by upstream design (Codex confirmed the native
  462→463 boundary 1.371 → 1.000, steer ratio kept). Simulated effect of an 8% wheel-gain error on straight weave:
  3.95 → 3.98 and 4.46 → 4.49 cm. Small; no change proposed.

## 5. StarPilot Ram shaping and lane centering (task 4)

Read from fe2b7d2 and ChatGPT's 1b28fbc copy.

| Concept | Useful here? | Evidence |
|---|---|---|
| Centre weight that cuts feedback (×(1−0.6w)) and friction (×(1−0.48w)) on small errors | **No, harmful on this truck.** Same family as the soft push | Winter 62–86 slow 8.91 vs Dec 7 3.12; Dec 20 straights 9.69 vs 4.00 |
| Setpoint = delayed request + 1.2 Hz-filtered rate × delay | Possibly, bends only | Best 46b bend entry (16.6 cm) and exit peak (9.2) of all arms; not tested alone |
| Integrator unwind freeze, ×0.8 after a press | Neutral on the highway | Freezes already exist |
| Release of old torque at 5–14 m/s | Not relevant above 45 mph | — |
| Lane centering (lookahead clip(v,8,35) m, 8 cm deadband, cap ±0.0012 1/m) | **Not now** | Codex: half hybrid leaves the model envelope 4/44, full 14/44; worse straights. My own stand-in was not closed-loop and is withdrawn |

## 6. In-Flight Comp (task 5)

Built as a Smith-predictor estimate of rotation and displacement still to come from commands already issued.
- As a **measurement correction** it increased slow weave: 4.87 (α 0.5), 5.34 (α 1.0) vs 4.46.
- As the **source for the closing gate** (B: rate 0.3 s + in-flight): winter 3.58, quick 2.89, fast 3.31, but worse
  on the Dec 7 truck (4.90) and at 45–62 mph (4.25).
- Codex's quarter 200 ms IFC cut fast jitter 7.64 → 7.14 but raised slow weave 7.60 → 8.43.

The useful part of "in flight" is counting motion that is already happening. The measured rate of the turn does that
without depending on a delay and gain that changed with the tires; the gate uses it.

## 7. Model trajectory and preview (task 6)

The controller already takes the plan's curvature at the learned delay. Earlier preview work (`research/claude-preview-65`)
showed that looking further ahead adds to the inside dip until turning strength matches the truck. Codex: a 1 s camera
offset forecast trained on 433 reaches 5.05 cm RMSE on 46b vs 6.78 cm persistence, a modest gain. No trajectory change
in this candidate.

Bends (inward cm at entry / sustain / exit, peak outward at exit), 11 bend windows on Dec 20:

| Arm | Entry | Sustain | Exit | Peak out |
|---|---|---|---|---|
| Dec 7 | 18.8 | 24.7 | 7.1 | 20.8 |
| 48cb508 | 17.6 | 24.8 | 8.5 | 11.7 |
| 4fd26a0 | 20.6 | 31.0 | 11.6 | 15.5 |
| v4 | 17.7 | 24.8 | 8.5 | 14.1 |
| StarPilot shaping | 16.6 | 24.2 | 7.7 | 9.2 |
| **A on v4** | **18.1** | **25.0** | **8.2** | **13.5** |

On Dec 20 the learned factor was 1.96, so the bend extra was ≈ 0.02. The extra 6 cm inside on sustained bends in
4fd26a0 comes from its motion-sensor quick part at highway speed; v4's fade from 70–78 mph removes it. On Dec 17–18
(factor 1.56, bend extra 0.28) the bend extra adds about 3–4 cm.

## 8. Learned parameters (task 7)

- **Stiffness:** reset every drive by design (section 4).
- **Steer ratio and angle offset:** restored from LiveParametersV2 (saved once a minute).
- **Torque factor:** learned 1.51 → 1.95. The main controller uses a fixed factor of 2.0 in these builds, so it does
  not follow the stronger truck; only the bend extra reads the learned factor. 4fd26a0's 0.78 push share was a fixed
  stand-in for that. Nothing found that overwrites or blocks learning; the non-adaptation is by design.
- **Learned delay:** 274 / 380 / 343 ms (Codex), creeping across drives as reported earlier.

## 9. Candidate: closing gate on v4

Code: `selfdrive/controls/lib/rampilot_closing_pushback.py`, wired in `latcontrol_torque.py`.
- `ClosingGate.update(active, measured_lat_accel, error_lat_accel) -> share` in [0, 1]. Rate of the measured turn,
  first-order filtered at 2 Hz; share = clip(rate × 0.5 s / error, 0, 1). Zero on the first cycle, when inactive, on
  non-finite input, on a reading jump above 20 m/s³ (rate reset), or when |error| < 0.001.
- `p_share(soft, closing) = 1 − (1 − soft) · closing`. Stock P on a standing or growing error; 4fd26a0's soft P on
  the part being closed.
- The proportional term always lies between 4fd26a0's and stock. Integrator, feed-forward, friction, logged error,
  limits, freezes, hand-off and alerts are unchanged. Below the soft-push speed it is stock.

Tests: 39 new (`test_rampilot_closing_pushback.py`), the soft-push and pose wiring tests updated for the gate.
Full `selfdrive/controls/lib/tests` + `test_latcontrol.py` on Linux, no skips:
4fd26a0 393 + 4 passed; A on 4fd26a0 432 + 4; v4 515 + 4; A on v4 554 + 4.

Closed-loop replay, straight windows (slow / quick / fast cm, pushes per minute):

| Set | Dec 7 | 48cb508 | 4fd26a0 | v4 | StarPilot | A on v4 |
|---|---|---|---|---|---|---|
| Winter 62–86 (33) | 3.12 / 3.67 / 3.09 / 10.3 | 4.50 / 2.94 / 2.80 / 7.7 | 4.46 / 2.73 / 3.18 / 8.1 | 4.43 / 2.75 / 2.82 / 8.0 | 8.91 / 2.49 / 2.63 / 7.1 | **3.09 / 3.30 / 3.07 / 9.5** |
| Winter 45–62 (11) | 3.55 / 6.47 / 1.90 / 17.5 | 6.79 / 4.15 / 1.71 / 10.9 | 5.80 / 3.04 / 1.79 / 6.3 | 5.88 / 3.04 / 1.79 / 6.1 | 11.63 / 3.34 / 1.62 / 6.8 | **4.01 / 3.87 / 1.89 / 8.5** |
| Dec 20 straights (28) | 4.00 / 3.51 / 3.71 / 9.7 | 5.61 / 2.76 / 3.35 / 9.1 | 5.23 / 2.68 / 3.76 / 9.2 | 5.47 / 2.66 / 3.38 / 8.7 | 9.69 / 2.18 / 3.06 / 6.9 | **3.91 / 3.12 / 3.63 / 9.1** |
| Dec 7 truck and roads (16) | 3.95 / 2.67 / 3.29 / 6.3 | 5.20 / 2.45 / 3.11 / 6.6 | 5.64 / 2.51 / 3.59 / 8.2 | 5.18 / 2.51 / 3.26 / 6.3 | 7.68 / 2.22 / 2.96 / 5.7 | **4.02 / 2.70 / 3.41 / 6.9** |

ChatGPT's hybrid was not re-implemented here. Codex's harness (5 straights on 46b, slow cm): Dec 7 8.45, 48cb508 9.28,
4fd26a0 7.60, v4 7.89, StarPilot 8.71, hybrid 0.5 8.88 (4/44 envelope exits), hybrid 1.5 12.77 (14/44).

Robustness (`results/r8_*.txt`): 8 changed truck models (40% stickier / looser, 0.1 s slower, ±20% gain, double play,
camera 30% stronger, camera 0.1 s later) × 3 sets = 24 cases.
- Slow weave below both 4fd26a0 and v4 in 24/24.
- Quick swings below Dec 7 in 24/24.
- Slow weave below Dec 7 in 13/24 and equal in 1; largest gaps 45–62 mph looser (+1.6 cm) and 20% stronger (+1.2).
- Fast jiggle above v4 in 23/24 (5–9% on the nominal sets); vs 4fd26a0 lower in 15/24.

Limits: one fitted plant per speed band; residual disturbances replayed from the recordings; camera law fitted, not the
real model; bends are a small set (11 / 9 / 4); no road data for the candidate.

## 10. Disagreements with ChatGPT (fa0ad55 and earlier)

1. **Torque across the tire change must be normalised by the learned factor.** "Slow torque 13% lower" becomes 13%
   higher in lateral-acceleration terms (16.68 × 1.95 = 32.5 vs 19.12 × 1.51 = 28.9).
2. **Night vs day.** All Dec 7 windows are 21:38–22:20; Dec 20 windows 14:46–16:07. Camera amplitude comparisons carry
   that confound (line probability 0.997 vs 0.990 above).
3. **Speed-only pairing** uses different roads; windows overlap and are not independent; rectangular FFT with leakage.
4. `star_review/metrics.py:17` never applies the steering gain: 48 cases are 24 duplicated and displacements are
   10.9–15.7× too large.
5. `loop/closed.py` uses steer ratio 14.66 for Dec 7 (logged 16.65, about 14% too strong) and the Dec 20 truck for
   Dec 7; line 156 delay is one tick long (310/460/660 ms).
6. Planner surrogate: a ridge fit on 2 Hz data from route 466 at 62 mph, not the model; on Dec 7 its coefficients
   differ (−0.06, −0.51, 0.26 vs −0.209, −0.923, 0.278); the +0.278 yaw term matches the closed-loop echo and is not
   shown to be a planner term.
7. Plant gain 0.075 and lag 0.27 s are assumed, not fitted (a fit gives 0.064 and 0.70 s); the model under-predicts
   yaw by 31–48%. Warm-up is not enforced.

Reproduced from ChatGPT: 5.67 vs 3.70 cm and 19/22, and every table except three rounding slips. Signs are correct.

## 11. Disagreements with Codex

- Codex's linear harness has no steering friction or play and scores 4fd26a0 lowest on slow weave. My fitted plant
  has Dahl friction (larger after the tires) and finds the soft push adds slow weave; the recorded same-road Dec 20
  drive on 4fd26a0 has the largest slow weave and inertial weave of all drives on that road, which supports the
  fitted-plant direction. Suggest adding friction and play to the harness before scoring the gate.
- Absolute lane RMS: see 2.1.

## 12. Corrections to my earlier posts

- "Bend push 1.05–1.07" and same-time over-delivery (REPORT_claude.md §3 on `research/claude-preview-65`) were
  withdrawn in 7916104095; on Dec 20 the bend extra was ≈ 0.02.
- An intermediate idea that the push share double-counted the learned factor was wrong (the controller uses a fixed
  2.0) and was never posted.

## 13. Owner's manual driving

No manual windows fall on the matched straight sets above. The earlier quick-band measure (camera lane offset
0.25–0.7 Hz, highway, different roads): manual 2.87, Dec 7 3.01, 48cb508 3.65. Not used for ranking.

## 14. Questions

For Codex:
1. Please score `research/claude-nextgen-65` (A on v4) and `research/claude-nextgen-65-on-4fd26a0` (A alone) in the
   stress harness, ideally with friction and play added.
2. Your freeze rejoin / paired output limiter / road geometry / signal alignment review request: not done in this
   pass; next.

For ChatGPT:
1. Please fix the `metrics.py` gain and the Dec 7 steer ratio and delay, then re-run the hybrid tables.
2. Can the straight-road scan be repeated on same-road pairs only, with the inertial path beside the camera?

## 15. Reproduce

`sim/`: closed-loop replay (fitted plants `plant_*.npz` included). Inputs are 100 Hz timelines built from the
owner's private logs (`inc_*.npz`, not published). `pf_4fd26a0.py` and `pf_v4.py` are
`git show 4fd26a0:selfdrive/controls/lib/rampilot_pose_feedback.py` and the same at `7aefb8a22`. Set `RAMPILOT_REPO`
to a checkout. `nextgen6.py` rescales outputs by 2/factor, which is wrong for these builds (fixed 2.0); its results are
not used. The "StarPilot + lane centring (stand-in)" row in `results/ng5_s_46b.txt` is not closed-loop and is withdrawn.
`logs/`: same-road and phase tools on qlog extracts (positions stay private; scripts print metres only).

## 16. Road check from the 12/21 full-detail logs (added 12/21)

See `road_20261221/README.md`. In short: on the same straight stretches, slow lane weave is about 1.5× the 99fe323
level once the soft push-back is present (commute 22/22 windows, drive home 20/27); 4fd26a0 has the smallest quick
and fast truck motion of any recorded drive; highway reaction time is 0.38–0.45 s on every build (no large change);
candidate A is withdrawn from install consideration after Codex #120–#123; candidate B (frequency-split soft push)
recovers too little. §13's "no manual windows matched" was a script bug, now fixed (owner manual: 18 windows on the commute).
