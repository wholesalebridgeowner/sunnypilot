"""Every real moment above 40 mph where the rule would act: how much farther out would the truck go in the next 2 s? The recorded final request (after the hand-off) is replayed, every control cycle, rule off while the driver steers or the hand-off returns torque, with and
without the rule through the real step limit; the difference goes through the 12/26 truck (2.18 m/s^2 per full torque, 230 ms), no camera reaction (upper bound). + = right."""
import sys, time, glob, numpy as np
from types import SimpleNamespace as NS
from shipped import U
r = sys.argv[1]; z = np.load("../q/inc_00000%s.npz" % r); D = z["data"]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda k: D[:, C[k]]
Z = [np.load(f) for f in sorted(glob.glob("../q/plans/%s_*.npz" % r))]; Z = [q for q in Z if len(q["t"])]; T = np.concatenate([q["t"] for q in Z]); K = np.concatenate([q["k"] for q in Z]); o = np.argsort(T); T, K = T[o], K[o]
t, v = g("t"), g("v"); lat = g("lat") > .5; j = np.clip(np.searchsorted(T, t, "right") - 1, 0, len(T)-1); fresh = (t - T[j]) < .2; laf = np.where(np.isfinite(g("laf")) & (g("laf") > .5), g("laf"), 2.); p, i, f = (g(k) for k in "pif"); des = g("des"); lc = g("lc") > .5
gd = lat & fresh & np.isfinite(des) & np.isfinite(p + i + f) & np.isfinite(v); s0 = np.sign(np.corrcoef(f[gd], des[gd])[0, 1]); out = np.clip(s0*(p + i + f)/laf, -1, 1); se = g("sent"); ss = np.sign(np.nansum(se[gd]*out[gd]))

q0 = ss*g("cmd"); gi = np.flatnonzero(np.isfinite(q0)); q0 = q0[gi[np.clip(np.searchsorted(gi, np.arange(len(q0)), "right") - 1, 0, len(gi) - 1)]]; out = np.clip(q0, -1, 1); wi = np.flatnonzero(np.isfinite(g("wall")))
KT, DL = float(sys.argv[2]) if len(sys.argv) > 2 else 2.18, 23; N = 250; u = U.LimitUnwind(); kk = K[j]; vv = np.maximum(v, 1.); rec = np.nan_to_num(ss*se); wl = g("wall"); yl, yr, pl, pr, dv = (g(c) for c in ("yl", "yr", "pl", "pr", "pressed")); left = 0; ev = []
step = lambda s, q: s + np.clip(q - s, -6/350, 6/350)
ctrl = np.clip(s0*(p + i + f)/laf, -1, 1); push = np.nan_to_num(np.abs(g("drv"))) >= 100; lastp = np.maximum.accumulate(np.where(push, np.arange(len(t)), -10**6)); held = np.arange(len(t)) - lastp <= 150; hand = (np.nan_to_num(dv) > .5) | held; dt_ = np.diff(t, prepend=t[0]); path15 = (t - T[j]) <= .15; last = -1
for k in range(len(t)):
  if left and k != last + 1: left = 0
  ok = lat[k] and gd[k] and not lc[k]; good_ = path15[k] and dt_[k] <= .05; m = NS(orientationRate=NS(z=(kk[k]*vv[k]).tolist()), velocity=NS(x=[vv[k]]*20)) if good_ else None; last = k
  sC = c1 if left else rec[k]; o2 = -u.apply(bool(ok), float(v[k]), float(-out[k]), float(-np.nan_to_num(sC)), NS(p=float(s0*p[k]), i=float(s0*i[k]), d=0., f=float(s0*f[k])), float(laf[k]), float(des[k]/vv[k]**2), m, bool(hand[k]))
  if not left and u.cut*350 > 10 and v[k] >= 18: left = N; c0 = c1 = rec[k]; cur = dict(k=k, B=[], C=[]); ev.append(cur)
  if left:
    if (N - left) % 2 == 0: c0 = step(c0, out[k]); c1 = step(c1, o2)
    cur["B"].append(c0); cur["C"].append(c1); left -= 1
for e in ev:
  n = len(e["B"]); du = np.array(e["C"]) - np.array(e["B"]); da = KT*np.concatenate([np.zeros(DL), du])[:n]; dy = np.cumsum(np.cumsum(da)*.01)*.01; n2 = min(n, 200); q = np.arange(e["k"], e["k"] + n2); y = dy[:n2]; w = int(np.argmax(np.abs(y))); s = np.sign(y[w]) or 1.
  room = (yr[q] if s > 0 else -yl[q]) - 1.03; pq = (pr if s > 0 else pl)[q]; good = np.isfinite(room) & (pq > .5); a = np.nanmin(np.where(good, room, np.nan)) if good.any() else np.nan; b = np.nanmin(np.where(good, room - s*y, np.nan)) if good.any() else np.nan
  print("%s %s | %2.0f mph | asked %.2f of full | hand %d | %5.1f cm farther %s in 2 s | room to that line %4.0f -> %4.0f cm" % (r, time.strftime("%m/%d %H:%M:%S", time.gmtime(wl[wi[np.argmin(np.abs(wi - e["k"]))]] - 21600)), v[e["k"]]*2.237, np.abs(out[q]).max(), dv[q].max() > .5, 100*abs(y[w]), "right" if s > 0 else "left", 100*a, 100*b))
