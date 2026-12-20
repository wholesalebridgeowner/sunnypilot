# Ram 1500 | Preview and In-Flight Comp

**Offline research branch. No vehicle runtime changes.** Start with [the engineering assignments](TASKS.md). The immediate goal is a causal, testable estimate of where the truck will be when the steering already in progress has taken effect.

## Run without driving data

From this directory with Python 3 and NumPy installed, run `python -m unittest -v test_shadow_preview`. [shadow_preview.py](shadow_preview.py) implements separate time-aligned forecasts and short-horizon motion integration. It returns diagnostics only. The forecast caller must supply a route association and a causal estimate of queued response. Synthetic checks cover stale input, opposite carriageway, ambiguous matches, data gaps, horizon bounds and turn direction. The screening values are research assumptions.

## What to retain

- [Pinned controller comparison](controller/README.md) and [results](controller/stats.txt). The December 7 controller passed a 3,200-sample full-rate cross-check with integral free after initialization. Both logged revisions had local modifications. December 20 only had reduced logs at analysis time.
- [Bend sensitivity](controller/sensitivity.txt). Full rollback worsened both right-turn medians. Removing supplemental bend torque reduced median estimated excursion on all three turns among retained cases. Between 6 and 20 of 96 cases per turn left the model envelope. [The isolated patch](controller/review-only.patch) is a negative-control experiment for review. Do not apply it to a vehicle.
- [Preview test](controller/preview.txt). A reversed historical GPS trace described the sequence of bends, but it was a different carriageway and missed much of the sharpest peak. The 0.938 correlation is for one selected section, not a measure of lane accuracy or general performance.
- [Four-change study](experiments/README.md), [physics assumptions](experiments/Twin.md), [MPC](experiments/MPC.md), [closed-loop analysis](experiments/Closed_Loop.md) and [earlier studies](earlier/). Treat prior analyses as historical evidence. Several favorable results disappeared with feedback or longer delay.

## Reproduce the recorded tests

The 25 derived data files and six plots are included in this branch. No separate download, device connection or credentials are required. The data include motion, commands, relative GPS geometry and timings. Raw device logs, video and absolute coordinates are outside this replay package. The December 20 data are still reduced-rate.

From this directory with NumPy, SciPy and Matplotlib installed, verify the manifest before regenerating results.

```sh
sha256sum --check --quiet SHA256SUMS
export OPENBLAS_NUM_THREADS=1
python -m unittest test_shadow_preview
(cd experiments && python -m unittest test_mpc validate_twin test_replay verify_closed)
(cd controller && python validate.py && python preview.py && python candidate.py)
```

See the [road preview](controller/Ram_Preview.png), [reported bends](experiments/Ram_Bends.png), [twin](experiments/Ram_Twin.png), [MPC](experiments/Ram_MPC.png), [timing](experiments/Steering_Timing.png) and [closed-loop](experiments/Closed_Loop.png) plots.

The historical scripts depend on their working directory. Read the README in the relevant subfolder and use Python with NumPy, SciPy and Matplotlib. The source snapshots under controller/src are for comparison, not import into vehicle processes. controller/compare.py checks the two controller Git blob hashes. Default test collection excludes recorded-data scripts.
