"""The shipped files on the 12/26 ramp at 47 mph: 2346cfd, the build, and the 12/16-12/18 steering (share 0) for reference; wheel play .03 and .10, motion sensor = the truck."""
import sys, os; os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../ramp"))
import numpy as np, testfix as T
from loopfit import sim, Ctl
from shipmid import Law
CO = np.stack([T.coefs(p) for p in T.Ps], 2); VS = T.VAR + [("cam late", dict(lat=.1))]; LO = [9.]
class C(Ctl):
  def __init__(s, mode, w): super().__init__(); s.mode, s.w, s.L, s.pl = mode, w, None, None
  def __call__(s, plan, x, rg, v, I, frz, sent):
    n = len(x); s.L = s.L or Law(n, s.mode); s.pl = x.copy() if s.pl is None else np.clip(s.pl, x - s.w, x + s.w); des = plan[1]; m, push, k = s.L(v, des, s.pl, x); LO[0] = min(LO[0], s.L.sh.min()); e = des - m
    lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; err = e*(1 + lsf/v**2)*push; I = np.where(frz, I, np.clip(I + err*.3*.01, -2, 2)); return np.clip((k*err + I + des - rg)/s.f + np.clip(e/.3, -1, 1)*.05, -1, 1), I
mode, w = sys.argv[1], float(sys.argv[2]); R = []
for _, var in VS + [("d100", dict(delay=.1)), ("d200", dict(delay=.2)), ("d300", dict(delay=.3))]:
  t, O, _ = sim(T.S, T.Ps, mk=lambda: C(mode, w), var=var, coef=CO, t1=9.5); o = 100*np.abs(O["off"][t > 0]); R.append((np.median(o.max(0)), o.max(), np.median(100*np.abs(O["off"][t > 7]).max(0))))
R = np.array(R); n = len(VS); print("ramp %-4s play %.2f fitted %3.0f (after 7 s %3.0f) | %d versions: median %3.0f worst %3.0f, after 7 s median %3.0f | +100/200/300 ms: %s | lowest share of 2346cfd used %.2f" % (mode, w, R[0, 0], R[0, 2], n, np.median(R[:n, 0]), R[:n, 1].max(), np.median(R[:n, 2]), " ".join("%3.0f" % q for q in R[n:, 0]), LO[0]))
