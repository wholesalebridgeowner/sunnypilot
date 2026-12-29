"""Final candidate on the Dec 26 swing: S1/L.78 push + rule, with/without holding the integral while the rule cuts; pace and decay sensitivity; plan errors."""
import sys, numpy as np, fixes as X, testfix as T
from loopfit import sim, Ctl
CO = np.stack([T.coefs(p) for p in T.Ps], 2)
class C2(Ctl):
  hold = False
  def __call__(s, plan, meas, rg, v, I, frz, sent):
    s.share = 1.; small, large, ish = s.push; des = plan[1]; er = des - meas; lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; err = er*(1 + lsf/v**2); kk = small + (large - small)*np.clip((np.abs(er) - .3)/.5, 0, 1)
    if s.hold: frz = frz | s.st.get("cut", np.zeros_like(frz))
    I = np.where(frz, I, np.clip(I + err*ish*.3*.01, -2, 2)); fb = kk*err; raw = (fb + I + des - rg)/s.f + np.clip(er/.3, -1, 1)*.05; out = np.clip(raw, -1, 1); o2 = s.fix(s.st, out, raw, fb/s.f, s.bias(plan), sent, s.f) if s.fix else out; s.st["cut"] = np.abs(out - o2) > .01; return o2, I
  bias = staticmethod(lambda p: p)
def mk(push, pace, decay=.6, hold=False, late=0.):
  def f():
    c = C2(fix=X.preview2(pace, pace, decay=decay) if pace else None); c.push = push; c.hold = hold
    if late: c.bias = lambda p: [p[1] + (q - p[1])*late if i != 1 else q for i, q in enumerate(p)]
    return c
  return f
S1, NOW = (1., .78, .78), (.624, .78, .78); part = sys.argv[1]
A = {"a": [("today", mk(NOW, None)), ("S1, no rule", mk(S1, None)), ("today + rule 1.1", mk(NOW, 1.1))], "b": [("S1 + rule 1.1", mk(S1, 1.1)), ("S1 + rule 1.1, integral held", mk(S1, 1.1, hold=True)), ("S1 + rule 1.0", mk(S1, 1.))],
     "c": [("S1 + rule 1.1 decay .4", mk(S1, 1.1, .4)), ("S1 + rule 1.1 decay .9", mk(S1, 1.1, .9)), ("S1 + rule 1.15", mk(S1, 1.15))], "d": [("S1 + rule, plan sees 70% of the change", mk(S1, 1.1, late=.7)), ("S1 + rule, plan sees 130%", mk(S1, 1.1, late=1.3)), ("S1 + rule 1.05", mk(S1, 1.05))]}[part]
VS = T.VAR + [("delay+K1.2", dict(delay=.05, K=1.2)), ("delay+cam", dict(delay=.05, law=1.25)), ("cam late 100 ms", dict(lat=.1))]
for nm, m in A:
  R = []
  for _, var in VS: t, O, _ = sim(T.S, T.Ps, mk=m, var=var, coef=CO, t1=9.5); R.append([np.median(q) for q in T.score(t, O)])
  R = np.array(R); w = np.maximum(R[:, 0], R[:, 1]); print("%-40s widest: fitted %3.0f median %3.0f worst %3.0f | leftover swing: fitted %3.0f median %3.0f worst %3.0f | %s" % (nm, w[0], np.median(w), w.max(), R[0, 3], np.median(R[:, 3]), R[:, 3].max(), " ".join("%.0f" % x for x in w)), flush=True)
