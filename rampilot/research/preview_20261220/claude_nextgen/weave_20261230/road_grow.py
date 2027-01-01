"""Recorded drives only. Every 25 s and 30 s piece at 45-55.5 mph, steering on, hands off, no blinker or lane change, mostly straight (share rule of 575bca154 under .25 on average).
quick = 0.25-0.9 Hz side acceleration (gyro x speed, cm/s2); grown = last 10 s over 2.5 times the first 10 s (Codex's rule); wheel takeovers = hands-on starts per minute of steering on at 45-55.5 mph."""
import sys, os, glob, numpy as np
from wv import brms
import shipmid
DT = .01; SETS = (("Dec 16-18 builds", ("456", "458", "459", "45d", "45f")), ("48cb508", ("462",)), ("4fd26a0", ("46b", "46c", "46d")), ("59f3892", ("46f", "472", "474")), ("2346cfd", ("473", "475", "476", "477", "47a", "480", "481", "482", "483", "485", "486", "487", "488")))
def one(r, L):
  f = "../q/inc_00000%s.npz" % r
  if not os.path.exists(f): return None
  z = np.load(f); a = z["data"]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda n: a[:, C[n]]; v = g("v"); ay = g("yaw")*v; lat = g("lat") > .5; pr = g("pressed") > .5; lc = (g("lblink") > .5) | (g("rblink") > .5) | (g("lc") > .5); mph = v*2.23694; band = (mph > 45) & (mph < 55.5)
  on = lat & band; mins = on.sum()/6000; take = np.sum(np.diff((pr & on).astype(int)) == 1); ok = on & ~pr & ~lc & np.isfinite(ay) & np.isfinite(g("des")) & np.isfinite(g("act")); c = np.r_[0, np.cumsum(~ok)]; i = 0; out = []
  while i + L < len(ok):
    if c[i+L] != c[i]: i += 50; continue
    m = shipmid.MS.MidSpeed(); sh = np.mean([m.update(True, v[j], g("des")[j], g("act")[j]) for j in range(i, i+L, 1)]) if L else 1
    if sh < .25: q = ay[i:i+L]*100; out.append((brms(q[:, None], .25, .9, 0)[0], brms(q[-1000:, None], .25, .9, 0)[0]/brms(q[:1000, None], .25, .9, 0)[0], brms(q[-1000:, None], .25, .9, 0)[0], np.abs(g("sent")[i:i+L]).max()))
    i += L
  return mins, take, np.array(out).reshape(-1, 4)
for L in (2500, 3000):
  print("pieces of %d s" % (L//100))
  for lab, rs in SETS:
    R = [(r, one(r, L)) for r in rs]; miss = [r for r, x in R if x is None]; R = [(r, x) for r, x in R if x is not None]; X = np.concatenate([x[2] for _, x in R]); mn = sum(x[0] for _, x in R)
    if len(X): print("  %-17s drives %2d, steering on at 45-55.5 mph %5.1f min, pieces %3d | quick mean %.1f, worst %.1f | grown %d of %d (%.0f%%), loudest last 10 s %.1f | hands-on starts per min %.1f%s" % (lab, len(R), mn, len(X), X[:, 0].mean(), X[:, 0].max(), (X[:, 1] > 2.5).sum(), len(X), 100*np.mean(X[:, 1] > 2.5), X[:, 2].max(), sum(x[1] for _, x in R)/max(mn, .01), " | no file: " + " ".join(miss) if miss else ""))
    else: print("  %-17s no pieces, %.1f min" % (lab, mn), miss)
