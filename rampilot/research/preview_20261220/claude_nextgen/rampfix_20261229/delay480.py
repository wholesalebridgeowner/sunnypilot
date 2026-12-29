"""Codex #191: the 12/26 fits with longer total delays. Both builds at each delay. cm, median of six fits, per phase."""
import sys, numpy as np, testfix as T
from loopfit import sim
from shipped import Ship
CO = np.stack([T.coefs(p) for p in T.Ps], 2); W = [(0., 1.6), (1.6, 4.), (4., 6.5), (6.5, 9.5)]; add = float(sys.argv[1]); d0 = float(np.median(T.Ps[:, 0]*0 + T.S.p[1])) if hasattr(T.S, "p") else 23
for nm, kw in (("2346cfd", dict(rule=False, push=False)), ("rule only", dict(push=False))):
  t, O, _ = sim(T.S, T.Ps, mk=lambda: Ship(**kw), var=dict(delay=add), coef=CO, t1=9.5); o = 100*np.abs(O["off"])
  print("delay %3.0f ms  %-10s peak per phase %s" % (10*d0 + 1000*add, nm, " / ".join("%4.0f" % np.median(o[(t >= a) & (t < b)].max(0)) for a, b in W)))
