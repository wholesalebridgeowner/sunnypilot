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

S1 = (1., .78, .78); VS = T.VAR + [("d+K", dict(delay=.05, K=1.2)), ("d+cam", dict(delay=.05, law=1.25)), ("lat", dict(lat=.1))]
def mk6(rule, late):
  def f():
    c = C2(fix=rule()); c.push = S1
    if late != 1: c.bias = lambda p: [p[1] + (q - p[1])*late if i != 1 else q for i, q in enumerate(p)]
    return c
  return f
hm, tb = float(sys.argv[1]), sys.argv[2]
def rule():
  a = X.preview2(float(sys.argv[5]), float(sys.argv[5]), hmax=hm) if hm > 0 else (lambda st, out, raw, fb, plan, sent, F: out)
  return a if tb == "0" else X.both(a, X.turnback2(tau=float(sys.argv[3]), thr=float(tb), gap=float(sys.argv[4]), reach=float(sys.argv[6])))
row = []
for late in (.7, .85, 1., 1.15, 1.3):
  w, l = [], []
  for _, var in VS: t, O, _ = sim(T.S, T.Ps, mk=mk6(rule, late), var=var, coef=CO, t1=9.5); q = [np.median(x) for x in T.score(t, O)]; w.append(max(q[0], q[1])); l.append(q[3])
  row.append("%3.0f/%3.0f (%3.0f/%3.0f)" % (np.median(w), max(w), np.median(l), max(l)))
print("reach " + sys.argv[6] + " look-ahead %.1f s, turn-back %s tau %s gap %s pace %s | %s" % (hm, tb, sys.argv[3], sys.argv[4], sys.argv[5], " | ".join(row)))
