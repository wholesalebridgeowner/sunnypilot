"""Lane-line confidence and lane width on assisted highway driving per drive, and slow lane weave split by confidence. No positions."""
import sys, numpy as np
from qx_common import load, central, at, hold, lane_cm, MPH
def band(y, fs, lo=0.06, hi=0.24):
  y = y - np.polyval(np.polyfit(np.arange(len(y)), y, 1), np.arange(len(y)))
  f = np.fft.rfftfreq(len(y), 1/fs); s = np.abs(np.fft.rfft(y))**2/len(y)**2; return float(np.sqrt(2*s[(f >= lo) & (f < hi)].sum()))
print("drive start       | min | conf<0.7 %% | conf<0.5 %% | left/right prob p10 | width p10/50 m | slow weave 30 s: conf>=0.7 (n) / low (n)")
for name in sys.argv[1:]:
  d = load(name); D = d["D"]; CS = d["CS"]; tl, lane, conf, width = lane_cm(d)
  v = at(CS, 1, tl); la = hold(CS, 7, tl); pr = hold(CS, 3, tl)
  k = (v > 62/MPH) & (la > .5)
  hi_, lo_ = [], []
  for t0 in np.arange(tl[k][0] if k.any() else 0, tl[-1] - 30, 15):
    w = (tl >= t0) & (tl < t0 + 30)
    if w.sum() < 50 or not k[w].all() or (pr[w] > .5).any() or (np.nan_to_num(D[w, 7]) > 0).any(): continue
    fs = (w.sum() - 1)/(tl[w][-1] - tl[w][0]); b = band(lane[w], fs)
    (hi_ if conf[w].min() >= 0.7 else lo_).append(b)
  st = central(d, tl[0], "%m/%d %H:%M")
  print("%-4s %s | %4.1f | %5.1f | %5.1f | %.2f/%.2f | %.2f/%.2f | %.2f (%d) / %.2f (%d)" % (name[-3:], st, k.sum()/2/60, 100*np.mean(conf[k] < .7), 100*np.mean(conf[k] < .5),
        np.percentile(D[k, 4], 10), np.percentile(D[k, 5], 10), np.percentile(width[k], 10), np.median(width[k]),
        np.median(hi_) if hi_ else np.nan, len(hi_), np.median(lo_) if lo_ else np.nan, len(lo_)), flush=True)
