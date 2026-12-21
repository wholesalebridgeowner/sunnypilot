# Independent 70% floor review for PR #65

Keep both alternatives offline. The 70% setting reduces median slow weave in both models but increases requested and limited command jitter on every held-out highway window. Neither 60% nor 70% passes the joint goal of smoother lane holding with no extra jitter or wider exits.

Reviewed 59f3892f8 against 4fd26a0 and the window definitions at c3d9f8ec5. The final soft pushback module differs from local 3fae5dac9 in documentation only. The replay loads the published p_scale into a private copy of the torque function. Only K0 varies between 0.5, 0.6 and 0.7. This is the share of the proportional contribution for small deviations above the speed blend, not a percentage of total steering torque.

## Results on the frozen windows

All 162 replays completed. Of 27 clips, 19 are highway straights, three are lower-speed straights and five are bends. Planner 0 uses the half-second difference in the parent replay. Planner 1 uses the lagged heading-times-speed approximation. Each row below compares the same 19 windows against 50%. Changes are ratios of medians. The peak and margin columns count worsening windows.

| Planner | Floor | Slow RMS change | Improved | Requested jitter | Limited jitter | Fast yaw × speed | Peak higher | Less distance to nearer line |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 60% | −11.5% | 15/19 | +2.5% | +3.4% | +5.2% | 6 | 14 |
| 0 | 70% | −15.8% | 14/19 | +10.6% | +11.7% | +8.4% | 4 | 13 |
| 1 | 60% | −9.0% | 16/19 | +5.6% | +5.6% | +2.4% | 7 | 12 |
| 1 | 70% | −13.5% | 17/19 | +12.9% | +13.3% | +6.2% | 7 | 12 |

- 46d slow wins at 70% were 6/9 and 8/9. For 462 they were 8/10 and 9/10. At mean 62–75 mph the six-window subset improved on 4 and 6 windows. Both stronger settings improved slow motion on all three 45–62 windows.
- Fast yaw × speed increased on 19/19 in all four comparisons. Quick motion increased on 17/19. Worst 70% peak offset increases were 7.64 and 3.79 cm. Distance is from the model origin to the nearest estimated marking. It cannot establish tire or body clearance.
- 16460 slow RMS with planner 0 went 4.80 → 4.07 → 4.87 cm. 153614 peak with planner 1 went 31.45 → 31.14 → 32.67 cm. These isolated wins for 60% do not hold across planners. It also increases jitter everywhere on these highway windows.

## Curve exits

The same recorded demand and timestamps select the exit ticks for every arm. The exact inc mask follows nextgen10.py. With the same >0.05 cm widening criterion the 70% setting worsens **2/5 and 3/5**. On 15440 it adds 3.63 and 1.05 cm. Even 60% adds 3.17 and 0.89 cm. On 15980 the 70% setting helps by about 4 cm. In exits_exact.csv signed positive means outside. A negative maximum means the entire selected part stayed inside center. The separate native-grid approximation in per_window.csv changes the classification of 15805 for planner 0. Prefer the exact mask. No inference of obstacle clearance.

The separate 22 matched 46d sections in primary.csv overlap and share data with the held-out windows. Do not add their counts. At 70%, slow RMS improves on 17 and 21 while jitter rises on all 22. Using the earlier ten-second post-bend definition on 46b, 56256, 56308 and 56905 widen under both planners at both stronger floors.

## Scope and reproduction

These are paired simulations. On 46d current steering anchors to the recording. On 462 the 48cb508 wheel-based reference anchors to the recording, so even 50% with pose is simulated. The latter uses a raw device yaw proxy, causal bias filter and approximate pose availability. Initial history is short. The nominal command delay is 220 ms, separate from total response lag. The two planners vary feedback while retaining the same vehicle model. Earlier opposite-anchor errors preclude extrapolating an even larger real improvement. Common lane estimation errors remain possible even after removing linear trends and width changes.

Scores use the last 25 seconds on a 100 Hz scoring grid. Slow is detrended midpoint RMS at 0.06–0.24 Hz after smoothing and sampling at 2 Hz. Command bands are 0.75–1.5 Hz on a 350 scale before and after the simplified limiter. Quick and rapid measure detrended yaw rate × speed RMS at 0.25–0.7 and 0.75–1.5 Hz, adding the simulated perturbation to the recorded motion. These physical proxies differ from the windowed quick score in gfx.py. No comfort rating or road validation is implied.

Run report.py directly for public summaries. Run short.py and sum.py from the enclosing closing directory. For full replay use the parent setup and private scratch with a floor120 subdirectory. Use the same locked source revisions for both the earlier setup and the new soft module in local Git. Set SIM to the c3d9f8ec5 sim source directory and QB to the private inc data directory. Use only trusted caches. Prepare full_462 segments 29–84 and full_46d segments 0–47 and the parent 46b plus 462 cases and road118.txt. Run these scripts by absolute path from private scratch in order.

1. windows120.py and prep120.py select and prepare data. Verify 27 clips.
2. hold.py and go.py run the held-out and additional sets. Trace arrays stay private.
3. score.py and exact.py compute per-window metrics and matched exit peaks.
4. check_rows.py compares selected reruns against the archived results. The parent recheck.py checks prior behavior.

The holdout labels describe the tuning split for the 70% exercise. These roads have already informed other research. Future tuning needs fresh validation.
