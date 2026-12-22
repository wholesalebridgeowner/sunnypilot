# Mid-speed push-back sensitivity, Dec 22

Offline hypothesis screen only. No runtime imports from this directory, vehicle interfaces, or changes to any deployed code. Mark asked for intermediate settings between 59f3892 and 0846846 at 45–55 mph. All results are estimates from one recorded drive. No road-use recommendation.

## Results

Median RMS, nominal planner and plant. K0 is the small-error proportional multiplier. Share scales the error supplied to P and I. A K0 of 1 alone does not give full feedback. Each row uses the same 10 nonoverlapping clips.

| K0 | Share | Slow lane cm | Quick motion cm/s² | Request jitter ×100 | Slow improved | Quick increased |
|---|---|---:|---:|---:|---:|---:|
| .70 | .78 | 12.743 | 2.551 | 1.477 | reference | reference |
| .75 | .78 | 12.105 | 2.498 | 1.498 | 9/10 | 3/10 |
| .80 | .78 | 11.800 | 2.478 | 1.550 | 9/10 | 5/10 |
| .85 | .78 | 11.466 | 2.459 | 1.603 | 9/10 | 5/10 |
| .85 | .89 | 10.616 | 2.490 | 1.746 | 9/10 | 5/10 |
| 1 | 1 | 9.181 | 2.415 | 2.060 | 9/10 | 3/10 |

Prioritize .75 and .80 with .78 unchanged for independent offline verification. At .80, nominal median slow −7.4%, quick −2.9%, jitter +4.9%. Under the lower planner response and shorter delay, quick rises in 6/10. The quick-motion sign is fragile. Widening just the speed screen to 55.5 mph gives 11 clips, nominal .80 quick 2.495 → 2.577. No evidence of eliminating weave without a tradeoff. The full arm underpredicts the quick-motion penalty compared with Claude's different 45–62 clips and simulation. Do not rely on this screen to clear that risk.

## Reproduction

Use the existing private read_local.py reader with its schema directory and route 472 rlogs 31–40 in a private working directory. Keep the sibling sim/plant_45_now.npz at revision 14ffafa20. Python 3, NumPy, SciPy, pycapnp and zstandard.

    python sweep.py /private/logdir
    MAX_MPH=55.5 python sweep.py /private/logdir

No raw logs, identifiers for hardware, or coordinates published. The second run changes clip boundaries and is a sensitivity analysis, not a holdout. The primary speed rule applies to every sample. Clip medians only span 47.7–50.9 mph, so the edges are poorly represented. Assisted, no press/brake/blinker/lane change, no logged saturation, valid pose, absolute desired lateral acceleration below 0.6 m/s². Weak lane lines included. 5 seconds settling then 20 seconds scored. Counts are descriptive and clips share road and driver. RMS of detrended 0.06–0.24 Hz camera offset, 0.25–0.7 Hz pose yaw × speed, and 0.75–1.5 Hz requested torque. Only a few slow cycles fit in each clip.

## Method and limitations

Incremental closed-loop approximation adapted from the sibling sim/loop.py and plant2.py. Anchors the reference to recorded requests, CAN output, lane midpoint, pose and controller error. Runs a parallel reference and perturbed truck model, adding only the simulated difference to observed motion. Uses the recorded speed and bank, simplified wheel response, pose sample delay and planner response. Retains recorded common feedforward. Uses differential P, I and friction, approximate CAN quantization and rate limiting. The reference matches by construction. Median reconstruction checks are sanity checks only. No exact wheel play, controller freeze, full planner, lane detection response, handoff, safety system, or saturation emulation. Changes inside fixed speed clips only, no transition testing. No road video or independent lane truth. Results cannot establish cause, actual comfort or safety. Separate model validation, worst cases, sensor dropouts, transition and bend testing remain open. No install.
