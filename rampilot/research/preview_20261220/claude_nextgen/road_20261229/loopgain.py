"""What the controller really did, from each drive's log: the factor that turns lateral accel into torque (fit out = -(p+i+f)/F), the share of
push back on small errors (p per m/s2 of request-minus-measured, |err| < .25), the f term's slope on the same error (friction help), and the
total torque in units per m/s2 of small error. 45-60 and 70-85 mph, engaged, no driver press."""
import sys, numpy as np
r = sys.argv[1]; z = np.load(f"inc_{r}.npz"); D = z["data"][::5]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda k: D[:, C[k]]
v = g("v") * 2.23694; e = g("des") - g("act"); tot = g("p") + g("i") + g("f"); s = r[-3:]
base = (g("lat") > 0) & ~(g("pressed") > 0) & np.isfinite(tot) & np.isfinite(e) & (np.nan_to_num(g("lc")) == 0)
for lo, hi in ((45, 60), (70, 85)):
  k = base & (v > lo) & (v < hi) & (np.abs(g("out")) < .95)
  if k.sum() < 1500: s += " | %d-%d too few" % (lo, hi); continue
  F = -np.sum(tot[k] * tot[k]) / np.sum(tot[k] * g("out")[k]); m = k & (np.abs(e) < .25)
  P = np.polyfit(e[m], g("p")[m], 1)[0]
  A = np.c_[e[m], g("des")[m], g("roll")[m], np.ones(m.sum())]; ok = np.isfinite(A).all(1); fr = np.linalg.lstsq(A[ok], g("f")[m][ok], rcond=None)[0][0]
  s += " | %d-%d factor %.2f p/err %.2f fric/err %.2f => %4.0f units per m/s2 of small error" % (lo, hi, F, P, fr, 350 * (P + fr) / F)
print(s)
