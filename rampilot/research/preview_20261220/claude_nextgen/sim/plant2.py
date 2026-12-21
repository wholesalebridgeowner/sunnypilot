"""Steering model with the truck's true turning and the wheel sensor apart.
 true push x:   B dx/dt = K u(t-d) - (x - bank) - c - F,   F = friction that first acts like a spring (slope s) and then slips at Fm (Dahl)
 wheel sensor:  follows x only after it has moved more than w either way (play)
Fitted on the gyro and the wheel angle of RamPilot's own drives, steering on, no lane change."""
import numpy as np, sys
from base import D, windows, mm
DT = .01; PRE = 60
def sim(p, u, rg, x0, c, n, res=None):
  K, d, s, Fm, B = p; d = int(round(d)); x = x0.copy(); z = np.zeros_like(x); out = np.empty((n, len(x)))
  z = np.clip(K*u[PRE-d] - (x - rg[PRE]) - c, -Fm, Fm)/s
  for k in range(n):
    e = K*u[PRE+k-d] - (x - rg[PRE+k]) - c - s*z; dx = e/B; dz = dx*(1 - np.clip(z*np.sign(dx)*s/Fm, -1, 1)); z = z + dz*DT; x = x + dx*DT; out[k] = x
  return out
def play(x, w, y0):
  y = y0.copy(); o = np.empty_like(x)
  for k in range(len(x)): y = np.clip(y, x[k]-w, x[k]+w); o[k] = y
  return o
def load(rs, vlo, vhi, N=1500):
  U, RG, AY, ACT, V, nm = [], [], [], [], [], []
  for r in rs:
    d = D(r); W = windows(d, "ram", 0, 86400, vlo, vhi, N + PRE, N, .6)
    for i in W:
      k = slice(i, i+N+PRE); U.append(-d.g("sent")[k]); RG.append(d.g("roll")[k]*9.81); AY.append(d.ay[k]); ACT.append(d.g("act")[k]); V.append(d.v[k]); nm.append(r)
  U, RG, AY, ACT, V = (np.array(q).T for q in (U, RG, AY, ACT, V)); s = np.sign(np.corrcoef(AY.ravel(), ACT.ravel())[0, 1]); return U, RG, AY*s, ACT, V, np.array(nm)
def hp(x):   # leave out what is slower than ~15 s
  t = np.linspace(-1, 1, len(x)); P = np.stack([np.ones_like(t), t, t**2], 1); return x - P @ np.linalg.lstsq(P, x, rcond=None)[0]
def cost(p, S, full=False):
  U, RG, AY, ACT, V, nm = S; n = len(U) - PRE
  if min(p) <= 0 or p[1] > 55 or (1 + p[2])/p[4] > 150: return 1e9
  x0 = AYS[PRE]; c = (p[0]*U[PRE:] - (AYS[PRE:] - RG[PRE:])).mean(0)
  X = sim(p, U, RG, x0, c, n); c = c + (X - AYS[PRE:]).mean(0); X = sim(p, U, RG, x0, c, n)
  e = hp(X) - hp(AYS[PRE:]); J = np.mean(e[100:]**2)/np.mean(hp(AYS[PRE:])[100:]**2); return (J, X, c) if full else J
if __name__ == "__main__":
  from scipy.optimize import minimize
  for lab, rs, lo, hi in (("45-62 mph", ("00000456", "00000458", "00000459", "0000044d"), 20., 27.7),):
    S = load(rs, lo, hi); AYS = np.apply_along_axis(lambda q: mm(q, 25), 0, S[2]); best = None
    for s0 in ([2., 25, 1.5, .25, .3], [2.2, 15, .6, .2, .5], [1.5, 30, 3., .3, .2]):
      r = minimize(cost, s0, args=(S,), method="Nelder-Mead", options=dict(maxfev=260, xatol=1e-2, fatol=1e-4, initial_simplex=[s0] + [[v*(1.35 if i == j else 1) for j, v in enumerate(s0)] for i in range(5)]))
      if best is None or r.fun < best.fun: best = r
    J, X, c = cost(best.x, S, True); act = hp(S[3][PRE:]); bw = min((np.mean((hp(play(X, w, S[3][PRE])) - act)[100:]**2)/np.mean(act[100:]**2), w) for w in np.arange(0, .4, .02))
    print("%s: %d windows of 15 s. Gain %.2f m/s2 per full, delay %.2f s, spring slope %.2f, slip at %.2f m/s2, time constant %.2f s | explains %.0f%% of the truck's real motion; wheel play +-%.2f m/s2 explains %.0f%% of the wheel reading (no play: %.0f%%)" % (lab, X.shape[1], best.x[0], best.x[1]/100, best.x[2], best.x[3], best.x[4], 100*(1-J), bw[1], 100*(1-bw[0]), 100*(1-np.mean((hp(X)-act)[100:]**2)/np.mean(act[100:]**2))), flush=True)
    np.savez("plant_%s.npz" % lab[:2], p=best.x, w=bw[1])
