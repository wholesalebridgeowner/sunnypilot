"""Stick or plain lag? No truck model in the statistic. Torque reversals (0.5 s smoothing): how long until the truck's own turning reverses, slow
reversals against quick ones. Plain lag: the same time for both. Stick: the torque has to cross a band first, so slow reversals take longer.
Same statistic on two simulated trucks in the closed loop (lin = gain, delay, time constant; stick), outside pushes shuffled between pieces."""
import sys
ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
from wv2 import *
from real import real
from scipy.signal import find_peaks
from base import mm
kind, seed = ARG[0], int(ARG[1])
SETS = dict(TUNE=TUNE, HELD=HELD)
def smooth(x): return np.apply_along_axis(lambda q: mm(mm(q, 50), 25), 0, x)
def lags(U, Y, prom=.02, wait=300):
  R = []
  for j in range(U.shape[1]):
    for s in (1, -1):
      u, y = s*U[:, j], s*Y[:, j]; pu, _ = find_peaks(u, prominence=prom); py, _ = find_peaks(y, prominence=prom*.7)
      for a in pu:
        if a < 200 or a + wait >= len(u): continue
        q = py[(py >= a) & (py < a + wait)]
        rate = (u[a] - u[a+60])/.6                       # torque per s just after the reversal
        if rate > 0: R.append((rate, (q[0] - a)/100 if len(q) else np.nan, (u[a] - u[q[0]]) if len(q) else np.nan, j))
  return np.array(R)
def gains(U, Y):
  n = len(U); f = np.fft.rfftfreq(n, .01); b = (f >= .06) & (f < .3); h = np.hanning(n)[:, None]; t = np.linspace(-1, 1, n); dt = lambda X: X - np.array([np.polyval(np.polyfit(t, c, 2), t) for c in X.T]).T
  u, y = np.fft.rfft(dt(U)*h, axis=0)[b], np.fft.rfft(dt(Y)*h, axis=0)[b]; return np.sqrt(np.mean(np.abs(u)**2, 0)), u, y
def report(lab, U, Y):
  R = lags(smooth(U), smooth(Y)); k = np.argsort(R[:, 0]); T = np.array_split(k, 3); a, u, y = gains(U, Y); o = np.argsort(a); G = []
  for p in np.array_split(o, 3): H = np.sum(y[:, p]*np.conj(u[:, p]))/np.sum(np.abs(u[:, p])**2); G.append((abs(H), -np.angle(H)/(2*np.pi*.15)))
  rng = np.random.default_rng(0); d = [np.nanmedian(R[rng.choice(T[0], len(T[0])), 1]) - np.nanmedian(R[rng.choice(T[2], len(T[2])), 1]) for _ in range(1000)]
  print("%-26s n %3d | reversal answered after (slow, middle, quick torque) %.2f %.2f %.2f s, slow minus quick %+.2f [%+.2f %+.2f], none within 3 s %.0f %.0f %.0f %% | gain small to large torque %.2f %.2f %.2f, lag %.2f %.2f %.2f s" % ((lab, len(R)) + tuple(np.nanmedian(R[q, 1]) for q in T) + (np.median(d), *np.percentile(d, [5, 95])) + tuple(100*np.mean(np.isnan(R[q, 1])) for q in T) + tuple(g[0] for g in G) + tuple(g[1] for g in G)), flush=True)
U, Y = [], []
for nm in ("tune", "held"):
  if kind == "rec": W = get(nm); U.append(W["u"][PRE:]); Y.append((W["ays"] - W["rg"])[PRE:]); continue
  f = "../weave/P_%s.npz" % kind; z = np.load("../weave/stick_%s.npz" % kind); np.savez(f, p=z["p"], w=np.load("plant_45_now.npz")["w"])
  W = prep2(TUNE if nm == "tune" else HELD, plant="../weave/P_%s.npz" % kind); perm = np.random.default_rng(seed).permutation(W["res"].shape[1]); W["res"] = W["res"][:, np.roll(np.arange(len(perm)), 1 + seed)]
  O = run2(W, pose(ctl2())); U.append(O["sent"]); Y.append(O["ay"] - W["rg"][PRE:])
n = min(map(len, U)); report("recorded" if kind == "rec" else "simulated %s, shuffle %d" % (kind, seed), np.concatenate([q[:n] for q in U], 1), np.concatenate([q[:n] for q in Y], 1))
