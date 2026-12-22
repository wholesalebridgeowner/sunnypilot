"""Per drive: assisted highway minutes, wheel pushes by the driver while assisted (count, per 10 min), assist drop-outs, lane changes,
speed mix. Prints no positions."""
import sys, numpy as np
from qx_common import load, central, at, hold, MPH
for name in sys.argv[1:]:
  d = load(name); CS = d["CS"]; t = CS[:, 0]; v = CS[:, 1]; pr = CS[:, 3] > .5; la = CS[:, 7] > .5; tq = np.abs(CS[:, 4])
  dt = np.r_[np.diff(t), 0]; hw = v > 55/MPH
  on = la & hw; mins = dt[on].sum()/60
  ed = np.flatnonzero(np.diff(pr.astype(int)) == 1) + 1
  pushes = [i for i in ed if la[i] and hw[i]]
  drop = np.flatnonzero((np.diff(la.astype(int)) == -1)) + 1; drops_hw = [i for i in drop if hw[i]]
  dur = []
  for i in pushes:
    j = i
    while j < len(pr) and pr[j]: j += 1
    dur.append(t[min(j, len(t)-1)] - t[i])
  st = central(d, t[0], "%m/%d %H:%M") if d["mono2unix"] is not None else "?"
  sp = np.percentile(v[on]*MPH, [10, 50, 90]) if on.any() else [np.nan]*3
  print("%-4s %s | assisted >55 mph %5.1f min, speed p10/50/90 %3.0f/%3.0f/%3.0f | wheel pushes %3d (%4.1f per 10 min, median %.1f s, %d over 2 s) | assist off at speed %d | peak hand torque %.0f" % (
    name.split("/")[-1][-3:], st, mins, *sp, len(pushes), 10*len(pushes)/max(mins, .1), np.median(dur) if dur else np.nan, sum(x > 2 for x in dur), len(drops_hw), np.percentile(tq[on], 99) if on.any() else np.nan), flush=True)
