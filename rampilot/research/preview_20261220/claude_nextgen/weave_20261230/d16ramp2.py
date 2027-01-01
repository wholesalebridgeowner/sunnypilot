"""Ramp 12/26: small-error push ks, large-error push kl (shares of stock), integral share ki, motion sensor or wheel reading (play w), or the wheel reading only
while the request is gentle (wg: sensor back in between .35 and .7 m/s2 of request, as held for 1 s)."""
import sys, os; os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../ramp"))
import numpy as np, testfix as T
from loopfit import sim, Ctl
CO = np.stack([T.coefs(p) for p in T.Ps], 2); VS = T.VAR + [("cam late", dict(lat=.1))]
class C(Ctl):
  def __init__(s, ks, kl, ki, w=None, gate=False): super().__init__(); s.q = (ks, kl, ki, w, gate); s.pl = s.h = None
  def __call__(s, plan, x, rg, v, I, frz, sent):
    ks, kl, ki, w, gate = s.q; des = plan[1]; m = x
    if w is not None:
      s.pl = x.copy() if s.pl is None else np.clip(s.pl, x - w, x + w); m = s.pl
      if gate: a = np.abs(des); s.h = a if s.h is None else np.maximum(a, s.h + .01*(a - s.h)); g = np.clip((.7 - s.h)/.35, 0, 1); m = g*s.pl + (1 - g)*x
    e = des - m; lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; err = e*(1 + lsf/v**2); I = np.where(frz, I, np.clip(I + err*ki*.3*.01, -2, 2)); z = np.clip((np.abs(e) - .3)/.5, 0, 1); raw = ((ks + (kl - ks)*z)*err + I + des - rg)/s.f + np.clip(e/.3, -1, 1)*.05
    return np.clip(raw, -1, 1), I
M = {"2346cfd": (.624, .78, .78), "full all, wheel .03": (1, 1, 1, .03), "full all, wheel .10": (1, 1, 1, .1), "full small only, sensor": (1, .78, .78), "full small only, wheel .03": (1, .78, .78, .03), "full small only, wheel .10": (1, .78, .78, .1), "full small, wheel .10 on straight": (1, .78, .78, .1, True), "full small, wheel .03 on straight": (1, .78, .78, .03, True)}
k = list(M)[int(sys.argv[1])]; R = []
for _, var in VS + [("d100", dict(delay=.1)), ("d200", dict(delay=.2)), ("d300", dict(delay=.3))]:
  t, O, _ = sim(T.S, T.Ps, mk=lambda: C(*M[k]), var=var, coef=CO, t1=9.5); o = 100*np.abs(O["off"][t > 0]); R.append((np.median(o.max(0)), o.max(), np.median(100*np.abs(O["off"][t > 7]).max(0))))
R = np.array(R); n = len(VS); print("ramp %-34s fitted %3.0f (after 7 s %3.0f) | %d versions: median %3.0f worst %3.0f, after 7 s median %3.0f | +100/200/300 ms: %s" % (k, R[0, 0], R[0, 2], n, np.median(R[:n, 0]), R[:n, 1].max(), np.median(R[:n, 2]), " ".join("%3.0f" % q for q in R[n:, 0])))
