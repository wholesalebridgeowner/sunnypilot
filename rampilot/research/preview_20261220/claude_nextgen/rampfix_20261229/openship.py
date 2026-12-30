"""The shipping rampilot_limit_unwind.py run cycle by cycle over a whole recorded drive (open loop: logged controller terms, logged sent torque, the camera's own paths)."""
import sys, time, glob, numpy as np
from types import SimpleNamespace as NS
from shipped import U
r = sys.argv[1]; z = np.load("../q/inc_00000%s.npz" % r); D = z["data"]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda k: D[:, C[k]]
Z = [np.load(f) for f in sorted(glob.glob("../q/plans/%s_*.npz" % r))]; Z = [q for q in Z if len(q["t"])]; T = np.concatenate([q["t"] for q in Z]); K = np.concatenate([q["k"] for q in Z]); o = np.argsort(T); T, K = T[o], K[o]
t, v = g("t"), g("v"); lat = g("lat") > .5; j = np.clip(np.searchsorted(T, t, "right") - 1, 0, len(T)-1); fresh = (t - T[j]) < .2; laf = np.where(np.isfinite(g("laf")) & (g("laf") > .5), g("laf"), 2.); p, i, f = (g(k) for k in "pif"); des = g("des"); lc = g("lc") > .5
gd = lat & fresh & np.isfinite(des) & np.isfinite(p + i + f) & np.isfinite(v); s0 = np.sign(np.corrcoef(f[gd], des[gd])[0, 1]); out = np.clip(s0*(p + i + f)/laf, -1, 1); se = g("sent"); ss = np.sign(np.nansum(se[gd]*out[gd]))
dv = np.nan_to_num(g("pressed")); u = U.LimitUnwind(); cut = np.zeros(len(t)); one = np.zeros(len(t)); n = 0; T0 = time.perf_counter(); idx = [q for q, _ in U.AHEAD]
kk = K[j]; vv = np.maximum(v, 1.)
for k in np.flatnonzero(lat):
  ok = gd[k] and not lc[k]; dc = des[k]/vv[k]**2; m = NS(orientationRate=NS(z=(kk[k]*vv[k]).tolist()), velocity=NS(x=[vv[k]]*20)) if fresh[k] else None
  u.apply(bool(ok), float(v[k]), float(-out[k]), float(-ss*se[k]), NS(p=float(s0*p[k]), i=float(s0*i[k]), d=0., f=float(s0*f[k])), float(laf[k]), float(dc), m, bool(dv[k] > .5)); cut[k] = u.cut; n += 1
el = time.perf_counter() - T0; w = gd & ~lc & (v >= 18); c = cut[w]*350; ix = np.flatnonzero(cut*350 > 10); G = np.split(ix, np.flatnonzero(np.diff(t[ix]) > 1) + 1) if len(ix) else []
print("%s: %4.1f min above 40 mph | reduces by >10 units %.3f%% of the time (%.1f s, %d moments; longest %.1f s) | any %.3f%% | largest %3.0f units | %.0f us per call" % (r, w.sum()/6000, 100*np.mean(c > 10), np.sum(c > 10)/100, len(G), max([len(q) for q in G] or [0])/100, 100*np.mean(c > .5), c.max(), 1e6*el/n))
