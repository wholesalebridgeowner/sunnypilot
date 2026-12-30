"""Codex #197: the rule switches on in the middle of the 12/26 swing (after the driver's hand, a late path, ...). Whole-event closed loop, 2346cfd's push, median of six fits.
For each switch-on time: farthest from the lane centre AFTER it, and still swinging after 7 s, cm, against the same truck without the rule."""
import sys, numpy as np, testfix as T
from loopfit import sim
from shipped import Ship
CO = np.stack([T.coefs(p) for p in T.Ps], 2)
class Late(Ship):
  def __init__(s, t_on): super().__init__(rule=False, push=False); s.t_on, s.t = t_on, -1.5
  def __call__(s, *a): s.rule = s.t >= s.t_on - 1e-9; s.t += .01; return super().__call__(*a)
name, var = [(n, v) for n, v in T.VAR][int(sys.argv[1])]; t, B, _ = sim(T.S, T.Ps, mk=lambda: Late(99.), var=var, coef=CO, t1=9.5); row = []
for on in np.arange(-1.5, 7.1, .5):
  _, O, _ = sim(T.S, T.Ps, mk=lambda: Late(on), var=var, coef=CO, t1=9.5); f = lambda X: 100*np.median(np.abs(X["off"][t >= on]).max(0)); g = lambda X: 100*np.median(np.ptp(X["off"][t > 7], 0)); per = 100*(np.abs(O["off"][t >= on]).max(0) - np.abs(B["off"][t >= on]).max(0))
  row.append((on, f(B), f(O), g(B), g(O), per.max()))
print("%-20s" % name); [print("   on at %+4.1f s | widest after: without %4.0f with %4.0f %s| swinging after 7 s: without %4.0f with %4.0f | worst fit %+4.0f" % (r[0], r[1], r[2], "WORSE " if r[2] > r[1] + 5 else "      ", *r[3:])) for r in row]
