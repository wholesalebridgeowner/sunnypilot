# Independent review of 48cb508a | December 18, 2026

**Mark requests a hold on all installs.** Split [the combined candidate](https://github.com/wholesalebridgeowner/sunnypilot/commit/48cb508a02174a7126f74e0874f848ccfd8853c7) into two independently reviewable changes from the same baseline. Keep delay unchanged. Return separate diffs, regression results and remaining risks to Mark before any installation decision. This report contains no runtime change.

## Lane-change limiter

I reproduced two stale-data failures in both directions using the candidate's actual LaneChangeCeiling class. These are synthetic input sequences. Their frequency on the truck is unknown.

1. **Disengagement freezes road age.** After a valid observation, 10 seconds of pause calls, then 100 ms of active control without lines, the limiter still enters HOLDING and reduces a 0.75 m/s² request to 0.50. The same elapsed time with active missing-line updates passes 0.75 unchanged. The pause path clears request history but retains road values and freshness. Invalidate stale observations across disengagement and require fresh evidence to arm. Test re-engagement both before and during a lane change.
2. **Near and far observations share one age.** Ten seconds of valid straight near readings keep a missing far bend of 0.50 m/s² alive. A subsequent 0.90 request passes in full with that old baseline. Track freshness separately and verify both dropout directions, both turn directions and recovery. Preserve the intended short gap behavior. Check whether partial near/far loss occurs in real model frames.

## Soft proportional response

At 20 m/s and above the normalized proportional contribution for positive error e between 0.3 and 0.8 is e × (e + 0.2). Its derivative approaches 1.8 just below 0.8, then returns to 1.0. This is incremental sensitivity. The contribution itself never exceeds the original magnitude. A 0.001 grid reproduced 1.799. The largest observed same-state reduction including the speed factor was 0.20 m/s². Address the transition sensitivity and test noisy crossings in both directions and at speed boundaries. A continuous catch-up to full response requires some above-stock slope somewhere. Quantify the tradeoff.

Report lateral excursion, settling, reversals and command changes alongside comfort. Claude's simulation reported 20 s lane position range rising from 0.26 to 0.32 m at moderate speeds and 0.18 to 0.21 m on highways, plus gust settling from 7.0 to 8.8 s. Check saturation and integrator behavior because scaling follows the PID update. Verify behavior when proportional and feed-forward terms oppose. Separate these tests from lane-change effects.

## Independent checks

66 tests passed in the two candidate test files with pytest selection `not TestController and not TestRunsInControlsd`. The 24 controller/integration cases were excluded here. Please rerun the full relevant suites for each split candidate.

| Recorded sample | Samples | RMS command change | RMS change in consecutive command steps |
|---|---:|---:|---:|
| Dec 7 highway, 433 segments 191–195 | 2,862 | −4.8% | −23.6% |
| Dec 7 moderate, 433 segments 240–245 | 2,392 | −9.9% | −24.5% |
| Dec 17 early, 459 segments 12–19 | 3,054 | −14.6% | −25.1% |
| Dec 17 later, 459 segments 36–46 | 3,814 | −14.8% | −26.9% |
| Dec 18 early, 45f segments 0–11 | 2,807 | −14.0% | −24.8% |

Static qlog calculation holding the recorded state fixed. Active unsaturated torque control, nearest valid car state within 80 ms, no steering press or blinkers, nearest drivingModelData within 320 ms with lane change off. Moderate 45–62 mph, highway 70–85 mph. Compared (P + I + D + F)/2 against (P × p_scale(desired minus actual lateral acceleration, speed) + I + D + F)/2. Baseline reproduced sign-adjusted logged output within 1e-5. Steps are within-segment pairs 60–140 ms apart. These estimates cannot predict closed-loop motion. In seven Dec 18 samples the calculated output reversed sign with both magnitudes above 0.02. Inspect context before drawing conclusions.

## December 18 morning observation

Route 45f reports base 99fe32346 with local edits flagged. In segments 0–11, all 3,482 active unsaturated samples with absolute PID error above 0.02 had P/error of 1.0. No sign of the candidate's softened response in those data.

Mark reported that the truck settled during the drive. Compared segments 18–19 with 21–22 at nearly identical speed. Each group had twelve nonoverlapping blocks of 100 controlsState samples (~10 s), active throughout, no indicated turn, steering press, CAN invalidity or lane change, speed spread ≤6 mph and absolute mean yaw rate ≤0.45°/s. Median speed 74.94 → 74.92 mph. Median within-window linearly detrended livePose device yaw-rate SD 0.164 → 0.114°/s and normalized torque output SD 0.0947 → 0.0575. Segment median delay stayed at 369.16 ms. Stiffness stayed near 1.01. Check repeated matched segments, road curvature, wind, speed, steering offset, warm-up, and short stops before attributing the improvement to relearning. This single comparison cannot establish cause.

## Offline reproduction on the candidate checkout

Run with the repository imports available. The two failure descriptions above give the observed results on the original candidate. Convert to regression assertions on the split branches.

```python
from openpilot.selfdrive.controls.lib.rampilot_soft_pushback import p_scale
from openpilot.selfdrive.controls.lib.rampilot_lc_ceiling import LaneChangeCeiling
import numpy as np
for v in [18,19,20,25,30,38]:
 x=np.arange(0,1.001,.001)
 y=np.array([e*p_scale(e,v) for e in x])
 print(v,'max local P slope ratio',np.max(np.diff(y)/np.diff(x)),'max reduction',np.max((x-y)*(1+(np.interp(v,[0,10,20,30],[15,13,10,5])/v)**2)))
for side in [-1,1]:
 for pause in (True,False):
  c=LaneChangeCeiling()
  c.update(False,30,0,0,(0.,0.))
  for j in range(1000):
   if pause:c.pause(False)
   else:c.update(False,30,0,0)
  for j in range(10):c.update(False,30,0,0)
  for j in range(100):r=c.update(True,30,side,side*.0075*(j+1)/900)
  print('pause',pause,'side',side,'active',c.active,'result',r*900)
for side in [-1,1]:
 c=LaneChangeCeiling()
 c.update(False,30,0,0,(0.,side*.5/900))
 for j in range(1000):c.update(False,30,0,0,(0.,float("nan")))
 for j in range(120):r=c.update(True,30,side,side*.0075*(j+1)/900,(0.,float("nan")))
 print('stale far',side,c.active,c.base()*900,r*900)
```
