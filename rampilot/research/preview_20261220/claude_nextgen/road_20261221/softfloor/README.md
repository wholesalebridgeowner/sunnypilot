# Shallower soft push-back (K0 0.5 → 0.7): replay results

Code: branch `research/claude-softfloor-65` = 4fd26a0 with `K0` 0.5 → 0.7 in `rampilot_soft_pushback.py`
(MAX_CHANGE tightened to the new maximum 0.12; tests updated). Nothing else changes. Not road-tested.

Simulator: `sim/nextgen10.py` (same fitted plants and closed loop as the rest of this study; Codex's #126/#129/#130
caveats on path anchoring and planner timing apply). Tuning sets leave out 46d and 462 (Codex #128). `t62` = 45d/45f/46b
62–86 mph, `t45` = 458/45d/45f 45–62 mph, `tb`/`tb45` = bends. Value frozen at 0.7 from those, then scored once on the
reserved drives (`h46d`, `h462`, `h462_45`, `hb`; 46d has no 45–62 mph window in this sampler) and on seven changed
plants (`t62_*`). Per-window counts are against K0 0.5 (4fd26a0). Plant `plant_62_now` was fitted on drives that
include 462, so 462 is reserved for scoring but not for the plant fit.

| Set | Slow drift 0.5 → 0.7 | Better | Quick | Request jitter 0.75–1.5 Hz | Bend exit peak |
|---|---|---|---|---|---|
| t62 (51) | 4.86 → 4.09 | 47/51 | 2.60 → 2.81 | 9.18 → 10.77 (51/51 higher) | — |
| t45 (8) | 6.16 → 5.12 | 7/8 | 2.88 → 3.20 | 6.20 → 7.14 | — |
| tb (16 bends) | — | — | — | — | 6.9 → 8.8 cm (10/16 larger, worst +3.5) |
| h46d (9) | 6.52 → 5.35 | 9/9 | 1.59 → 1.65 | 7.92 → 9.42 | — |
| h462 (10) | 4.05 → 3.50 | 8/10 | 3.17 → 3.38 | 10.15 → 12.25 | — |
| h462_45 (3) | 5.80 → 4.04 | 3/3 | 3.43 → 3.92 | 6.24 → 7.20 | — |
| hb (5 bends) | — | — | — | — | 31.0 → 30.9 cm (0/5 larger) |
| 7 stressed plants, t62 | −12 to −19 % | 44–49/51 | +4 to +12 % | +13 to +24 % | — |

For scale, the same windows: K0 1.0 (no soft push-back) gives t62 slow 3.63, quick 3.15, jitter 13.67; the road ratio
between the two road-tested settings was ≈ 1.5× slow drift, the simulator's 1.34× (0.5 vs 1.0 on t62).
