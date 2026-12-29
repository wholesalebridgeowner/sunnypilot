"""Whole-loop fit of the Dec 26 swing: truck (separately fitted), 2346cfd controller, step limit, a simple ramp (curve A that ends at te over w seconds into C),
camera reaction (a, b, g at 0.5 s) and camera delay. Everything free-runs from T0; nothing recorded is fed back. + = right."""
import sys, numpy as np, ev
from free2 import Ctl, HZ, KB, DT, RD, ss
NM = "A te w C a b g lat dvy doff slope".split(); LO = np.array([-2.7, -.6, .3, -.5, 0., -3.2, -1.2, .02, -.6, -.4, -.3]); HI = np.array([-1.7, 2.2, 3., .5, 1., -.5, .3, .30, .6, .4, .3]); T0, T1 = -1.5, 10.5
class Ev:
  def __init__(s, name, seeds=(1, 2, 3)):
    s.E = E = ev.load(name); s.p = min((np.load(RD + "p_%s_%d.npz" % (name, q)) for q in seeds), key=lambda z: float(z["j"]))["p"]; s.ay = ev.mm(E["ay"], 15); s.off = ev.mm(E["off"], 25); s.vy = np.gradient(ev.mm(s.off, 25), .01); s.t = E["t"]
    s.sI = -1 if np.corrcoef(E["p"], E["des"] - E["act"])[0, 1] < 0 else 1
def road(P, tq):
  A, te, w, C, slope = P[:, 0], P[:, 1], P[:, 2], P[:, 3], P[:, 10]; x = np.clip((tq - te)/w, 0, 1); return A + slope*np.minimum(tq, 0) + (C - A)*(x*x*(3 - 2*x))
def sim(S, P, mk=Ctl, var=None, coef=None, t1=T1, t0=T0, noise=None):
  """coef: (len(HZ), 3) plan reaction per horizon; None = the 0.5 s law at every horizon (only plan[1] is then used)."""
  N = len(P); one = np.ones(N); var = var or {}; K, d, sp, Fm, Bq, c, rs = [q*one for q in S.p]; K = K*var.get("K", 1.); d = np.minimum(np.round(d + 100*np.asarray(var.get("delay", 0.))*one).astype(int), 79); Fm = Fm*var.get("Fm", 1.); E = S.E; t = S.t
  i0 = np.searchsorted(t, t0); n = np.searchsorted(t, t1) - i0; x = S.ay[i0]*one; rg = E["rg"]; z = np.clip(K*E["u"][i0-d] - (x - rs*rg[i0]) - c, -Fm, Fm)/sp; H = np.empty((n+80, N)); H[:80] = E["u"][i0-80:i0, None]; J = np.arange(N); sent = E["u"][i0]*one; I = S.sI*E["i"][i0]*one
  vy = S.vy[i0] + P[:, 8]; y = S.off[i0] + P[:, 9]; lg = var.get("law", 1.); a, b, g = P[:, 4]*lg, P[:, 5]*lg, P[:, 6]*lg; lt = np.minimum(np.round((P[:, 7] + var.get("lat", 0.))*100).astype(int), 59); B = np.empty((n+60, 3, N)); B[:60] = np.stack([x, vy, y])[None]
  ctl = mk(); O = {q: np.empty((n, N)) for q in ("ay", "sent", "req", "des", "off")}; frz = np.zeros(N, bool)
  for k in range(n):
    q = i0 + k; v = E["v"][q]; R0 = road(P, t[q]); b0 = B[60+k-1-lt, :, J] if k else np.stack([x, vy, y], 1); xm, vm, ym = b0[:, 0], b0[:, 1], b0[:, 2]; Rm = road(P, t[q] - P[:, 7])
    if coef is None: plan = [None, road(P, t[q] + .5) + a*(xm - Rm) + b*vm + g*ym]
    else: plan = [road(P, t[q] + h) + lg*(coef[i][0]*(xm - Rm) + coef[i][1]*vm + coef[i][2]*ym) for i, h in enumerate(HZ)]
    if noise is not None: plan = [p if p is None else p + noise[k] for p in plan]
    req, I = ctl(plan, x, rg[q], v, I, frz, sent)
    if k % 2 == 0: ls = np.round(sent*350); sent = np.clip(np.round(req*350), ls - 6, ls + 6)/350
    frz = np.abs(req - sent) > 1e-2; H[80+k] = sent; ud = H[80+k-d, J]
    e = K*ud - (x - rs*rg[q]) - c - sp*z; dx = np.clip(e/Bq, -8, 8); z = z + dx*(1 - np.clip(z*np.sign(dx)*sp/Fm, -1, 1))*DT; x = x + dx*DT; vy = vy + (x - R0)*DT; y = y + vy*DT; B[60+k] = np.stack([x, vy, y])
    for kk, val in (("ay", x), ("sent", sent), ("req", req), ("des", plan[1]), ("off", y)): O[kk][k] = val
  R = dict(ay=S.ay[i0:i0+n], sent=E["u"][i0:i0+n], des=E["des"][i0:i0+n], off=S.off[i0:i0+n]); return t[i0:i0+n], O, R
def cost(S, P):
  t, O, R = sim(S, P); m = t > -.8; J = 0
  for k, w in (("ay", 1.), ("sent", 1.), ("des", 1.), ("off", 1.2)): J = J + w*np.mean((O[k][m] - R[k][m][:, None])**2, 0)/np.var(R[k][m])
  return J
if __name__ == "__main__":
  import time; name, seed, secs = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]); S = Ev(name); rng = np.random.default_rng(seed); N, D = 90, len(LO); P = LO + rng.random((N, D))*(HI - LO); J = cost(S, P); T = time.time(); g = 0
  while time.time() - T < secs:
    A, Bq, Cq = (P[rng.permutation(N)] for _ in range(3)); V = np.where(rng.random((N, D)) < .85, A + rng.uniform(.45, .8)*(Bq - Cq) + .35*(P[np.argmin(J)] - A), P); V = np.where((V < LO) | (V > HI), LO + rng.random((N, D))*(HI - LO), V); Jv = np.nan_to_num(cost(S, V), nan=1e9); w = Jv < J; P[w] = V[w]; J[w] = Jv[w]; g += 1
  o = np.argmin(J); t, O, R = sim(S, P[[o]]); m = t > 0; print("%s seed %d gens %d J %.3f | %s | R2 ay %.2f sent %.2f des %.2f off %.2f | off sim %.0f..%.0f rec %.0f..%.0f" % (name, seed, g, J[o], " ".join("%s %.2f" % x for x in zip(NM, P[o])), *[1 - np.mean((O[k][m, 0] - R[k][m])**2)/np.var(R[k][m]) for k in ("ay", "sent", "des", "off")], 100*O["off"][m].min(), 100*O["off"][m].max(), 100*R["off"][m].min(), 100*R["off"][m].max())); np.savez("lf_%s_%d.npz" % (name, seed), P=P[np.argsort(J)[:20]], J=np.sort(J)[:20])
