"""Every engaged spell at the steering cap: length, how close the truck side came to each line (during and 6 s after), request ahead of sent, reversals of request sign at |sent|>=300. t-based (monotonic)."""
import sys, time, numpy as np
r = sys.argv[1]; f = lambda x: time.strftime("%m-%d %H:%M:%S", time.gmtime(x - 21600))
z = np.load("inc_%s.npz" % r); D = z["data"][::5]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda k: D[:, C[k]]
t, w, v, u, c, lat, yl, yr, pr, lc = g("t"), g("wall"), g("v"), g("sent")*350, g("cmd")*350, g("lat"), g("yl"), g("yr"), g("pressed"), g("lc")
if np.nanmax(np.abs(g("sent"))) > 2: u, c = g("sent"), g("cmd")
u = np.nan_to_num(u); c = np.nan_to_num(c); ok = (g("pl") > .5) & (g("pr") > .5); sat = (np.abs(u) >= 345) & (lat > 0) & (v > 11); n = len(t); i = 0; k = 0; tot = 0; bad = []
while i < n:
  if not sat[i]: i += 1; continue
  j = i
  while True:
    m = np.flatnonzero(sat[j+1:j+41])
    if len(m) and t[j+1+m[0]] - t[j] < 2: j = j + 1 + m[0]
    else: break
  L = t[j] - t[i]
  if L >= .5:
    k += 1; tot += L; a = np.flatnonzero((t >= t[i]) & (t < t[j] + 6) & (lat > 0) & ok & (lc == 0)); left = -yl[a] - 1.03; right = yr[a] - 1.03
    s = np.sign(u[(t >= t[i]) & (t < t[j] + 12) & (np.abs(u) >= 300)]); s = s[s != 0]; rv = int(np.sum(np.diff(s) != 0)) if len(s) else 0
    q = (t >= t[i]) & (t < t[j] + 6); ah = 100*np.mean(np.abs(c[q] - u[q]) > 20)
    ml, mr = (100*np.min(left), 100*np.min(right)) if len(a) > 20 else (np.nan, np.nan)
    if ml < 5 or mr < 5 or rv: bad.append("   %s %2.0f mph, cap %4.1f s | left line %4.0f cm, right line %4.0f cm | full-effort reversals %d | request ahead %2.0f%% | driver %2.0f%%" % (f(w[i]) if np.isfinite(w[i]) else "?", v[i]*2.23694, L, ml, mr, rv, ah, 100*np.mean(pr[q] > 0)))
  i = j + 1
print("## %s engaged %.2f h | cap spells %d, total %.0f s | reached a line or reversed: %d" % (r[-3:], np.sum((lat > 0) & (v > 11))*.05/3600, k, tot, len(bad)))
print("\n".join(bad)) if bad else None
