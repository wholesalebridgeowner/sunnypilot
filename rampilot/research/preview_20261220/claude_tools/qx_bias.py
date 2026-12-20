"""Lane-centre bias on straight road. Lane offset + = truck left of lane centre (cm). Assisted = steering on, no press,
no blinker (3 s margin); manual = steering off, no blinker. Straight = |measured yaw x speed| < 0.15 m/s2 over the
surrounding 4 s. Also: the same stretches on drive B by GPS (same heading, <= 20 m), when B is given."""
import sys, numpy as np
from scipy.ndimage import uniform_filter1d
from qx_common import *

def prep(r):
  d = load(r); CS, PO, LP, CT = d["CS"], d["PO"], d["LP"], d["CT"]
  tl, lane, prob, width = lane_cm(d); t = tl
  v = at(CS, 1, t); act = hold(CS, 7, t); pr = hold(CS, 3, t); bl = hold(CS, 5, t) + hold(CS, 6, t)
  a = at(PO, 1, t) * v; a4 = uniform_filter1d(np.nan_to_num(np.abs(a), nan=9), 9)
  lcs = d["D"][:, 7]
  bad = (pr > .5) | (bl > .5) | (lcs > 0); badw = uniform_filter1d(bad.astype(float), 13) > 0
  base = (v * MPH > 45) & (prob > .6) & (a4 < .15) & ~badw & np.isfinite(lane)
  return d, t, lane, width, act, base, hold(LP, 1, t), hold(CT, 4, t)

rows = {}
for r in sys.argv[1:]:
  d, t, lane, width, act, base, roll, des = prep(r)
  A = base & (act > .5); M = base & (act < .5)
  rows[r] = (d, t, lane, A)
  q = lambda k: "%6.1f (IQR %5.1f..%5.1f, n %5d)" % (np.median(lane[k]), *np.percentile(lane[k], [25, 75]), k.sum()) if k.sum() > 20 else "   n/a (n %d)" % k.sum()
  print("%s %s | assisted straight %s | manual straight %s | roll %+.2f deg  width %.2f m  commit %s" % (central(d, t[0], "%m/%d ") + r[-3:], central(d, t[0]), q(A), q(M),
        np.degrees(np.nanmedian(roll[A])) if A.any() else np.nan, np.nanmedian(width[base]), ",".join(d["commits"])))
