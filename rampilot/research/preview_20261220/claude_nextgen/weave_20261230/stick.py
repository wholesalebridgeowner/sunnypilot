"""Is the stickiness real? Recorded torque -> recorded gyro turning, open loop, 15 s pieces, 40-62 mph. Two truck models fitted on the same drives:
with a stick-slip element (plant2) and without (gain, delay, time constant free). Scored on drives neither has seen. Slow band = .06-.3 Hz."""
import sys, os, numpy as np
os.chdir("../man")
import plant2 as P2
from base import mm
from scipy.optimize import minimize
fit, test = ("456", "458", "459", "45d", "45f"), ("46d", "46f", "472", "473", "474", "476", "47a", "480", "483", "486")
lo, hi = 40/2.237, 62/2.237
def S_(rs): return P2.load(["00000" + r for r in rs], lo, hi)
def ex(p, S):
  P2.AYS = np.apply_along_axis(lambda q: mm(q, 25), 0, S[2]); J, X, c = P2.cost(p, S, True); A = P2.hp(P2.AYS[P2.PRE:])[100:]; Xh = P2.hp(X)[100:]
  f = np.fft.rfftfreq(len(A), .01); b = (f > .06) & (f < .3); fa, fx = np.fft.rfft(A, axis=0)[b], np.fft.rfft(Xh, axis=0)[b]
  return 100*(1 - J), 100*(1 - np.sum(np.abs(fa - fx)**2)/np.sum(np.abs(fa)**2)), np.sum(np.abs(fa - fx)**2, 0)
def go(S, s0, free):
  P2.AYS = np.apply_along_axis(lambda q: mm(q, 25), 0, S[2])
  mk = (lambda q: np.array([q[0], q[1], .01, 1e-3, q[2]])) if free == "lin" else (lambda q: np.array(q)); best = None
  for s in s0:
    r = minimize(lambda q: P2.cost(mk(np.abs(q)), S), s, method="Nelder-Mead", options=dict(maxfev=200, xatol=1e-2, fatol=1e-4, initial_simplex=[s] + [[v*(1.35 if i == j else 1) for j, v in enumerate(s)] for i in range(len(s))]))
    if best is None or r.fun < best.fun: best = r
  return mk(np.abs(best.x))
Sf, St = S_(fit), S_(test); which = sys.argv[1]
p = go(Sf, [[1.0, 40, .3], [1.4, 25, .8]], "lin") if which == "lin" else go(Sf, [[1.4, 38, 3.8, .18, .1], [1.8, 25, 2., .25, .1]], "stick")
a, t = ex(p, Sf), ex(p, St); np.savez("../weave/stick_%s.npz" % which, e=t[2], nm=St[5], p=p)
print("%-5s K %.2f delay %.2f s slope %.2f slip %.3f B %.2f | fitted drives (%d pieces): all %.0f%%, slow band %.0f%% | new drives (%d pieces): all %.0f%%, slow band %.0f%%" % (which, p[0], p[1]/100, p[2], p[3], p[4], len(Sf[5]), a[0], a[1], len(St[5]), t[0], t[1]))
