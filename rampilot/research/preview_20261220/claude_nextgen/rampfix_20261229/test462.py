import sys, numpy as np, ev, fixes as X, loopfit as L, lf462 as G
from loopfit import HZ
S = L.Ev("462", seeds=(1, 2)); Ps = np.concatenate([np.load("lf_462_%d.npz" % s)["P"][:1] for s in range(1, 7)])
def coefs(P):
  Z = np.load("../q/plan_462_78.npz"); T = Z["t"] - S.E["t0"]; m = (T > -.6) & (T < 4.); Tm = T[m]; TI = 10*(np.arange(33)/32)**2; sg = np.sign(np.corrcoef(Z["a"], np.interp(T, S.t, S.E["des"]))[0, 1]); v2 = np.interp(Tm, S.t, S.E["v"])**2
  Y = np.array([np.interp(HZ, TI, q) for q in Z["k"][m]])*sg*v2[:, None]; lt = P[7]; I = lambda q: np.interp(Tm - lt, S.t, q); C = []; r2 = []
  for i, h in enumerate(HZ):
    A = np.stack([I(S.ay) - G.road(P[None], Tm - lt), I(S.vy), I(S.off)], 1); y = Y[:, i] - G.road(P[None], Tm + h); c = np.linalg.lstsq(A, y, rcond=None)[0]; C.append(c); r2.append(1 - np.var(y - A@c)/np.var(Y[:, i]))
  C = np.array(C); C[1] = P[4:7]; return C, r2
R = [coefs(p) for p in Ps]; CO = np.stack([r[0] for r in R], 2); print("plan R2 by horizon", np.round(np.median([r[1] for r in R], 0), 2))
VAR = [("fitted", {}), ("delay +100", dict(delay=.1)), ("K 1.2", dict(K=1.2)), ("K .8", dict(K=.8)), ("cam 1.25", dict(law=1.25)), ("cam .75", dict(law=.75))]
for nm, f in [("48cb508 as driven", None), ("rule pace 1.1", X.preview2(1.1, 1.1)), ("rule pace 1.2", X.preview2(1.2, 1.2)), ("rule pace 1.3", X.preview2(1.3, 1.3))]:
  row = []
  for vn, var in VAR:
    t, O, _ = L.sim(S, Ps, mk=lambda: G.mk0(fix=f), var=var, coef=CO, t0=G.T0, t1=9.); o = O["off"]*100; a = (t > 0) & (t <= 4.1); b = t > 4.1; row.append("%4.0f..%3.0f then %4.0f..%3.0f" % tuple(np.median(q) for q in (o[a].min(0), o[a].max(0), o[b].min(0), o[b].max(0))))
  print("%-18s" % nm, " | ".join(row))
print("columns:", ", ".join(v[0] for v in VAR), "; cm, + right of centre; first part up to the driver's hand, then what would have followed (not validated)")
