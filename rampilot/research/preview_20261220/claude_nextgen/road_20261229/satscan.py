"""After every spell at the steering cap (|sent| >= 345 units for 0.5 s+) while engaged: did the truck swing back and forth in the next 12 s?
Counts big reversals of measured lateral accel (|act| > 0.6 m/s2 each side), the lane-midpoint range, and max sent. One route per process."""
import sys, numpy as np, time
r = sys.argv[1]; f = lambda x: time.strftime("%m-%d %H:%M:%S", time.gmtime(x - 6 * 3600))
z = np.load(f"inc_{r}.npz"); D = z["data"][::5]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda k: D[:, C[k]]
t, w, v, u, lat, act, lc, pr = g("t"), g("wall"), g("v"), g("sent") * 350, g("lat"), g("act"), g("lc"), g("pressed")
mid = (g("yl") + g("yr")) / 2 * 100; ok = (g("pl") > .5) & (g("pr") > .5)
sat = (np.abs(u) >= 345) & (lat > 0) & (v > 11); n = len(t); i = 0; k = 0; out = []
while i < n:
  if not sat[i]: i += 1; continue
  j = i
  while j + 1 < n and (sat[j + 1] or (t[j + 1] - t[j] < .2 and np.any(sat[j + 1:j + 20]))): j += 1
  if t[j] - t[i] >= .5:
    a = (t > t[j]) & (t < t[j] + 12); aa = np.flatnonzero(a); L = lat[aa] > 0
    if len(aa) > 100 and L.mean() > .9:
      sg = np.sign(act[aa]) * (np.abs(act[aa]) > .6); sg = sg[sg != 0]; rev = int(np.sum(np.diff(sg) != 0)) if len(sg) else 0
      mm = mid[aa][ok[aa]]; rng = np.ptp(mm) if len(mm) > 50 else np.nan
      out.append((rev, "%s %s %4.1f mph cap %4.1f s peak act %5.2f | next 12 s: big reversals %d, lane range %4.0f cm, max sent %3.0f, driver %3.0f%% lanechg %d" % (r[-3:], f(w[i]), v[i] * 2.23694, t[j] - t[i], act[i:j + 1][np.argmax(np.abs(act[i:j + 1]))], rev, rng, np.max(np.abs(u[aa])), 100 * np.mean(pr[aa] > 0), int(np.nanmax(lc[aa]) > 0)))); k += 1
  i = j + 1
hrs = np.sum((lat > 0) & (v > 11)) * .05 / 3600
print("## %s engaged %.2f h, cap spells %d, with 2+ big reversals: %d" % (r[-3:], hrs, k, sum(1 for o in out if o[0] >= 2)))
for rev, s in out:
  if rev >= 2: print("  ", s)
