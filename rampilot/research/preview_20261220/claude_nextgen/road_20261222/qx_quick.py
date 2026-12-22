"""Truck motion bands from the gyro on assisted highway driving (30 s pieces, no driver input, no lane change), per drive:
slow 0.06-0.24 Hz, quick 0.25-0.7 Hz, fast 0.7-1.5 Hz of yaw rate x speed (m/s^2, x100). Also steering request jitter 0.75-1.5 Hz. No positions."""
import sys, numpy as np
from qx_common import load, central, at, hold, MPH
def band(y, fs, lo, hi):
  y = y - np.polyval(np.polyfit(np.arange(len(y)), y, 1), np.arange(len(y)))
  f = np.fft.rfftfreq(len(y), 1/fs); s = np.abs(np.fft.rfft(y))**2/len(y)**2; return float(np.sqrt(2*s[(f >= lo) & (f < hi)].sum()))
print("drive start       | pieces | mph | slow  quick  fast (yaw x speed, x100) | request jitter x100")
for name in sys.argv[1:]:
  d = load(name); CS, PO, CT, D = d["CS"], d["PO"], d["CT"], d["D"]
  t = np.arange(CS[0, 0] + 2, CS[-1, 0] - 2, 0.2); v = at(CS, 1, t); la = hold(CS, 7, t); pr = hold(CS, 3, t); lc = hold(D, 7, t)
  y = at(PO, 1, t)*v; out = at(CT, 5, t)
  R = []
  for t0 in np.arange(t[0], t[-1] - 30, 15):
    w = (t >= t0) & (t < t0 + 30)
    if w.sum() < 140 or not ((v[w] > 62/MPH) & (v[w] < 86/MPH) & (la[w] > .5)).all() or (pr[w] > .5).any() or (np.nan_to_num(lc[w]) > 0).any() or np.isnan(y[w]).any(): continue
    R.append([np.mean(v[w])*MPH, band(y[w], 5, .06, .24), band(y[w], 5, .25, .7), band(y[w], 5, .7, 1.5), band(np.nan_to_num(out[w]), 5, .75, 1.5)])
  R = np.array(R); st = central(d, CS[0, 0], "%m/%d %H:%M")
  print("%-4s %s | %4d | %4.1f | %5.2f %5.2f %5.2f | %5.2f" % (name[-3:], st, len(R), *np.median(R, 0)[:1], *(100*np.median(R, 0)[1:])), flush=True)
