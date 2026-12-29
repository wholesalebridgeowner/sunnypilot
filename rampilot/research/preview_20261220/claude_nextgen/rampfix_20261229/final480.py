import sys, numpy as np, testfix as T
from loopfit import sim
from shipped import Ship
CO = np.stack([T.coefs(p) for p in T.Ps], 2); VS = T.VAR + [("delay+K1.2", dict(delay=.05, K=1.2)), ("delay+cam", dict(delay=.05, law=1.25)), ("cam late 100 ms", dict(lat=.1))]
A = {"a": ("2346cfd as driven", dict(rule=False, push=False)), "b": ("new push, no rule", dict(rule=False)), "c": ("this build", dict()), "d": ("this build, plan 70%", dict(late=.7)), "e": ("this build, plan 85%", dict(late=.85)), "f": ("this build, plan 115%", dict(late=1.15)), "g": ("this build, plan 130%", dict(late=1.3)), "h": ("rule with 2346cfd push", dict(push=False))}
nm, kw = A[sys.argv[1]]; R = []; hi, lo = [], []
for _, var in VS: t, O, _ = sim(T.S, T.Ps, mk=lambda: Ship(**kw), var=var, coef=CO, t1=9.5); R.append([np.median(q) for q in T.score(t, O)]); o = 100*O["off"][t > 0]; hi.append(np.median(o.max(0))); lo.append(np.median(o.min(0)))
R = np.array(R); w = np.maximum(R[:, 0], R[:, 1]); print("%-24s widest: fitted %3.0f median %3.0f worst %3.0f | leftover swing: fitted %3.0f median %3.0f worst %3.0f | per version %s | fitted truck left %4.0f right %3.0f | full reversals %s" % (nm, w[0], np.median(w), w.max(), R[0, 3], np.median(R[:, 3]), R[:, 3].max(), " ".join("%.0f" % x for x in w), lo[0], hi[0], " ".join("%.0f" % x for x in R[:, 2])), flush=True)
if nm == "2346cfd as driven": print("versions:", ", ".join(v[0] for v in VS))
