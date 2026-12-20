"""How well the truck's real turning matches the request, by bend strength, on each drive. Clean assisted samples only.
truth = gyro yaw x speed (livePose, independent of the steering model); ctl = the controller's own measurement
(torqueState.actualLateralAccel); des = torqueState.desiredLateralAccel. All oriented so + = toward the inside of the bend
(curvature/yaw + = right turn). Lane offset + = truck left of lane centre."""
import sys, numpy as np
from scipy.ndimage import uniform_filter1d
from qx_common import *
print("date  drive build   band(|des| m/s2)  n    des   truth  ctl   truth/des ctl/des truth/ctl | lane in-bend(+inside) | roll deg  ratio  stiff  delay")
for r in sys.argv[1:]:
  d = load(r); CT, CS, PO, LP, LD = d["CT"], d["CS"], d["PO"], d["LP"], d["LD"]
  t = PO[:, 0]; v = at(CS, 1, t); act = hold(CS, 7, t); pr = hold(CS, 3, t); bl = hold(CS, 5, t) + hold(CS, 6, t)
  des = hold(CT, 4, t); ctl = hold(CT, 3, t); truth = PO[:, 1] * v
  tl, lane, prob, width = lane_cm(d); ln = at(np.c_[tl, lane], 1, t); pb = at(np.c_[tl, prob], 1, t)
  roll = hold(LP, 1, t); sr = hold(LP, 2, t); st = hold(LP, 3, t); dl = hold(LD, 1, t)
  ok = (v * MPH > 45) & (act > .5) & (pr < .5) & (bl < .5) & np.isfinite(des + ctl + truth)
  # also drop 3 s around any press/blinker
  bad = ~((act > .5) & (pr < .5) & (bl < .5)); badw = uniform_filter1d(bad.astype(float), 31) > 0; ok &= ~badw
  sg = np.sign(des)
  for lo, hi in [(0, .2), (.2, .6), (.6, 1.2), (1.2, 9)]:
    k = ok & (np.abs(des) >= lo) & (np.abs(des) < hi)
    if k.sum() < 20: continue
    D, T, C = (sg * des)[k], (sg * truth)[k], (sg * ctl)[k]
    L = (-sg * ln)[k & (pb > .5)] if lo > 0 else ln[k & (pb > .5)]
    print("%s %4.1f-%-4.1f %6d  %5.2f  %5.2f  %5.2f   %5.2f    %5.2f   %5.2f  | %6.1f              | %5.2f  %5.2f  %5.2f  %5.3f" % (
      (central(d, t[0], "%m/%d ") + r[-3:] + " " + ",".join(d["commits"])[:7]), lo, hi, k.sum(), np.median(D), np.median(T), np.median(C), np.median(T) / np.median(D), np.median(C) / np.median(D), np.median(T) / np.median(C),
      np.nanmedian(L), np.degrees(np.nanmedian(roll[k])), np.nanmedian(sr[k]), np.nanmedian(st[k]), np.nanmedian(dl[k])))
