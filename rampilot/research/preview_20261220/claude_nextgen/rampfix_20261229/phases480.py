"""Codex #189: score the approach, the first excursion and the rebounds of 12/26 separately. Shipping code; six fits, eleven versions. + = right, cm."""
import sys, numpy as np, testfix as T
from loopfit import sim
from shipped import Ship
CO = np.stack([T.coefs(p) for p in T.Ps], 2); VS = T.VAR + [("delay+K1.2", dict(delay=.05, K=1.2)), ("delay+cam", dict(delay=.05, law=1.25)), ("cam late 100 ms", dict(lat=.1))]
A = {"base": ("2346cfd", dict(rule=False, push=False)), "rule": ("rule only", dict(push=False)), "both": ("rule + push", dict())}; nm, kw = A[sys.argv[1]]
W = [("-1.5..0", -1.5, 0.), ("0..1.6", 0., 1.6), ("1.6..4.0", 1.6, 4.), ("4.0..6.5", 4., 6.5), ("6.5..9.5", 6.5, 9.5)]; R = []
for _, var in VS:
  t, O, rec = sim(T.S, T.Ps, mk=lambda: Ship(**kw), var=var, coef=CO, t1=9.5); o = 100*O["off"]; R.append([(np.median(o[(t >= a) & (t < b)].min(0)), np.median(o[(t >= a) & (t < b)].max(0))) for _, a, b in W])
R = np.array(R)
if sys.argv[1] == "base": o = 100*rec["off"]; print("%-12s" % "recorded", " | ".join("%s: %4.0f..%4.0f" % (n, np.nanmin(o[(t >= a) & (t < b)]), np.nanmax(o[(t >= a) & (t < b)])) for n, a, b in W))
print("%-12s" % nm, " | ".join("%s: %4.0f..%4.0f (all versions %4.0f..%4.0f)" % (n, *R[0, i], R[:, i, 0].min(), R[:, i, 1].max()) for i, (n, _, _) in enumerate(W)))
