"""The shipping rampilot_limit_unwind.py run cycle by cycle over a whole recorded drive (open loop: logged controller terms, logged sent torque, the camera's own paths)."""
import sys, time, glob, numpy as np
from types import SimpleNamespace as NS
from shipped import U
r = sys.argv[1]; z = np.load("../q/inc_00000%s.npz" % r); D = z["data"]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda k: D[:, C[k]]
Z = [np.load(f) for f in sorted(glob.glob("../q/plans/%s_*.npz" % r))]; Z = [q for q in Z if len(q["t"])]; T = np.concatenate([q["t"] for q in Z]); K = np.concatenate([q["k"] for q in Z]); o = np.argsort(T); T, K = T[o], K[o]
t, v = g("t"), g("v"); lat = g("lat") > .5; j = np.clip(np.searchsorted(T, t, "right") - 1, 0, len(T)-1); fresh = (t - T[j]) < .2; laf = np.where(np.isfinite(g("laf")) & (g("laf") > .5), g("laf"), 2.); p, i, f = (g(k) for k in "pif"); des = g("des"); lc = g("lc") > .5
gd = lat & fresh & np.isfinite(des) & np.isfinite(p + i + f) & np.isfinite(v); s0 = np.sign(np.corrcoef(f[gd], des[gd])[0, 1]); out = np.clip(s0*(p + i + f)/laf, -1, 1); se = g("sent"); ss = np.sign(np.nansum(se[gd]*out[gd]))
u = U.LimitUnwind(); cut = np.zeros(len(t)); one = np.zeros(len(t)); n = 0; T0 = time.perf_counter(); idx = [q for q, _ in U.AHEAD]
kk = K[j]; vv = np.maximum(v, 1.)
for k in np.flatnonzero(lat):
  ok = gd[k] and not lc[k]; dc = des[k]/vv[k]**2; m = NS(orientationRate=NS(z=(kk[k]*vv[k]).tolist()), velocity=NS(x=[vv[k]]*20)) if fresh[k] else None
  u.apply(bool(ok), float(v[k]), float(-out[k]), float(-ss*se[k]), NS(p=float(s0*p[k]), i=float(s0*i[k]), d=0., f=float(s0*f[k])), float(laf[k]), float(dc), m); cut[k] = u.cut; n += 1
import ev
t0 = ev.load("480")["t0"]; x = t - t0
print("12/26 approach, open loop: rule on the recorded request, second by second (t rel to the exit; torque as share of full)")
for a in np.arange(-7, 5, .5):
  m = (x >= a) & (x < a + .5); print("%+5.1f s | request %5.2f sent %5.2f | rule takes off: mean %.2f most %.2f" % (a, np.mean(s0*(p+i+f)[m]/laf[m]), np.mean(ss*se[m]), np.mean(cut[m]), cut[m].max()))
