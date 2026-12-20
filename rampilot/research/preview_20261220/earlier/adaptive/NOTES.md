# Adaptive In-Flight Comp | December 19, 2026

Offline sensitivity analysis only. This is not a vehicle controller. The held-out results do not justify installation. In four new straight windows the median simulated 1.4–4 s movement fell 0.43% and faster jitter fell 0.77%. Only 23 of 36 modeled responses improved both. On 9.1 seconds classified as curve exit, absolute tracking error increased 0.69%. With compensation confined to straight corrections the straight results were similar and the exit penalty went away, but residual rotation following reversals did not improve.

## Reproduce
Extract to one folder. Run with Python 3 and NumPy, in that folder.

- python grid.py screens straight-road forecast weightings on development windows. Rows show index, median and worst percent changes in meandering then jitter, count improving both, and (second grid) peak command deviation. Selected second-grid index 4 balances peak command change and joint improvement.
- python score.py compares entry and exit settings on development windows. The selected candidate leaves entry and settled bends alone and applies modest anticipation on exit.
- python validate.py reproduces validation.txt including shifted windows. python reversals.py reproduces checks.txt including the straight-only comparison and null replay assertions. python drift.py reproduces drift.txt.

## Reading the test
Adaptive.py refits a ridge forecast from 6 recent differences in sent steering output. Training uses December 16 and 18 drives (456, 458, 45f and 462). Test data are December 19 route 464, reported base 4fd26a0 with local edits flagged. Segments 20 and 21 containing the sharp curve are excluded. Segments below 25 were development data. Segments 25–29 were held back from tuning and segment 25 had no eligible window. The later straight-only comparison is exploratory.

The phase classifier uses the size and trend of recorded lateral acceleration requests. This approximates road geometry and can mistake corrections for bends. It does not use future samples. The scoring windows use recorded rotation to distinguish broadly straight windows from bends. These labels are separate from the real-time phase estimate. Entry/exit scores include only the corresponding phases of bend windows. Straight windows include all phases to capture transition effects. Lane changes, driver presses and high output are excluded at sampled times. Window lengths are 16 seconds. Start offsets of 5 and 9 seconds re-use data and are sensitivity checks only.

The baseline is the recorded trajectory. A delayed linear response model applies changes around it, with recorded path request, driver and integrator history fixed. 36 combinations of gain, delay, response rate and friction sensitivity represent assumptions, not independent drives. Extra friction response is an approximation. Controller data at 10 Hz and interpolated 5 Hz yaw limit timing resolution. This cannot predict lane clearance, safety, a full closed-loop path or on-road effectiveness.

Straight scores use windowed yaw-rate spectral norms in 0.25–0.6875 Hz then 0.75–1.5 Hz, reported as median percent changes across windows, then scenarios. Slow band covers 0.0625–0.1875 Hz. Curve scores use mean absolute difference between speed times yaw rate and requested lateral acceleration in m/s². Reversal scores integrate same-direction yaw for 0.7 s after fixed baseline events. Lower is better. Small percentage changes may be indistinguishable from modeling error.

adaptive.npz holds derived signals without coordinates or camera imagery. Fit/pose rows contain relative time, yaw rate times speed, eligibility and 7 normalized torque samples newest first. Test rows contain relative time, speed, normalized output, desired acceleration, reconstructed feedback, P term, command, yaw rate in degrees/s, eligibility, lane offset estimate and confidence.
