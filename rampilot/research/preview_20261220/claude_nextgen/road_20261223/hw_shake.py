"""Has the 473 80 mph 1 Hz shake happened on other drives? 100 Hz incident traces. Speed > 70 mph, lateral active,
no driver torque flag. 10 s bins: 0.7-3 Hz RMS of the sent steering command (CAN units) and of yaw x speed.
Per drive: bins, median, P95, max, bins above 25 units, and for the top 3 bins the time since the last lane change ended."""
import sys, numpy as np
def band(x, lo, hi, fs=100):
  x = x - np.mean(x); f = np.fft.rfftfreq(len(x), 1/fs); F = np.fft.rfft(x); F[(f < lo) | (f > hi)] = 0; return np.fft.irfft(F, len(x))
for r in sys.argv[1:]:
  z = np.load("inc_%s.npz" % r); C = list(z["cols"]) if "cols" in z.files else None
  A = z[z.files[0]] if C is None else None
  if C is None: print(r, "files", z.files); continue
  X = z["data"]
  g = lambda k: X[:, C.index(k)]
  t, v, lat, pr, sent, yaw, lc = g("t"), g("v"), g("lat"), g("pressed"), g("sent"), g("yaw"), g("lc")
  ok = np.isfinite(sent) & np.isfinite(yaw) & np.isfinite(v)
  # contiguous 100 Hz runs
  rows = []; lc_end = t[np.where((lc[:-1] > 0) & (lc[1:] == 0))[0] + 1]
  i = 0; n = len(t)
  brk = np.where((np.diff(t) > .05) | ~ok[1:] | ~ok[:-1])[0]
  starts = np.r_[0, brk + 1]; ends = np.r_[brk + 1, n]
  for a, b in zip(starts, ends):
    if b - a < 1500: continue
    s = 350*band(sent[a:b], .7, 3); y = band(yaw[a:b]*v[a:b], .7, 2.45)
    for k in range(a, b - 1000, 1000):
      sl = slice(k, k + 1000)
      if not ((v[sl] > 70/2.23694).all() and (lat[sl] > .5).all() and (pr[sl] < .5).all() and (lc[sl] == 0).all()): continue
      j = slice(k - a, k - a + 1000)
      prev = lc_end[lc_end <= t[k]]; since = t[k] - prev[-1] if len(prev) else np.inf
      rows.append((t[k], np.sqrt(np.mean(s[j]**2)), 100*np.sqrt(np.mean(y[j]**2)), since, np.mean(v[sl])*2.23694))
  if not rows: print(r, "no qualifying bins"); continue
  R = np.array(rows); o = np.argsort(-R[:, 1])
  print("%s bins %3d | sent 0.7-3 Hz median %5.1f P95 %5.1f max %5.1f | bins >25: %2d | yaw x speed median %5.1f max %5.1f cm/s2 | top: %s" % (
    r[-3:], len(R), np.median(R[:, 1]), np.percentile(R[:, 1], 95), R[:, 1].max(), int((R[:, 1] > 25).sum()), np.median(R[:, 2]), R[:, 2].max(),
    "; ".join("%.0f u, %.0f mph, %s after LC" % (R[i, 1], R[i, 4], ("%.0f s" % R[i, 3]) if np.isfinite(R[i, 3]) else "no") for i in o[:3])))
