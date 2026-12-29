"""Whole-loop fit of the Dec 18 34 mph event up to the driver's hand (4.1 s). Road = right bend that builds, then turns into a left bend."""
import sys, time, numpy as np, loopfit as L
from free2 import Ctl
NM = L.NM + ["te2", "w2", "C2"]; LO = np.array([.4, -.6, .3, 1.6, 0., -3.2, -1.5, .02, -.6, -.4, -.4, 2., .4, -2.2]); HI = np.array([1.5, 1.2, 2.5, 3.2, 1., -.2, .3, .30, .6, .4, .4, 4.2, 2.5, -.4]); T0, T1 = -.6, 4.1
def road(P, tq):
  s = lambda te, w: (lambda x: x*x*(3 - 2*x))(np.clip((tq - te)/w, 0, 1)); return P[:, 0] + P[:, 10]*np.minimum(tq, 0) + (P[:, 3] - P[:, 0])*s(P[:, 1], P[:, 2]) + (P[:, 13] - P[:, 3])*s(P[:, 11], P[:, 12])
L.road = road; mk0 = lambda **k: Ctl(**{**dict(k=1., share=1.), **k})
def cost(S, P):
  t, O, R = L.sim(S, P, mk=mk0, t0=T0, t1=T1); m = t > -.2; J = 0
  for k, w in (("ay", 1.), ("sent", 1.), ("des", 1.), ("off", 1.2)): J = J + w*np.mean((O[k][m] - R[k][m][:, None])**2, 0)/np.var(R[k][m])
  return J
if __name__ == "__main__":
  seed, secs = int(sys.argv[1]), float(sys.argv[2]); S = L.Ev("462", seeds=(1, 2)); rng = np.random.default_rng(seed); N, D = 90, len(LO); P = LO + rng.random((N, D))*(HI - LO); J = cost(S, P); T = time.time(); g = 0
  while time.time() - T < secs:
    A, B, C = (P[rng.permutation(N)] for _ in range(3)); V = np.where(rng.random((N, D)) < .85, A + rng.uniform(.45, .8)*(B - C) + .35*(P[np.argmin(J)] - A), P); V = np.where((V < LO) | (V > HI), LO + rng.random((N, D))*(HI - LO), V); Jv = np.nan_to_num(cost(S, V), nan=1e9); w = Jv < J; P[w] = V[w]; J[w] = Jv[w]; g += 1
  o = np.argsort(J); np.savez("lf_462_%d.npz" % seed, P=P[o[:20]], J=J[o[:20]]); t, O, R = L.sim(S, P[o[:1]], mk=mk0, t0=T0, t1=T1); m = t > 0
  print("seed %d gens %d J %.3f | %s | R2 ay %.2f sent %.2f des %.2f off %.2f | off sim %.0f..%.0f rec %.0f..%.0f" % (seed, g, J[o[0]], " ".join("%s %.2f" % x for x in zip(NM, P[o[0]])), *[1 - np.mean((O[k][m, 0] - R[k][m])**2)/np.var(R[k][m]) for k in ("ay", "sent", "des", "off")], 100*O["off"][m].min(), 100*O["off"][m].max(), 100*R["off"][m].min(), 100*R["off"][m].max()))
