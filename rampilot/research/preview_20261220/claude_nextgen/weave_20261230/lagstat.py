"""Slow-band (0.06-0.3 Hz) delay and gain from torque sent to the truck's own turning, 34 pieces, 45-62 mph: recorded, and the same statistic on simulated
trucks in the closed loop with their own outside pushes shuffled. Bootstrap over pieces. The closed-loop bias is in all rows alike."""
import sys; MY = sys.argv[1:]; sys.argv = sys.argv[:1]
import os
src = open("../weave/rev.py" if os.path.exists("../weave/rev.py") else "rev.py").read().split("U, Y = [], []")[0].replace("ARG = sys.argv[1:]; sys.argv = sys.argv[:1]", "ARG = ['x', '0']"); exec(src)
kind, seeds = MY[0], [int(x) for x in MY[1].split("_")]
def stat(Us, Ys, lab):
  u, y = [], []
  for U, Y in zip(Us, Ys): a, b, c = gains(U, Y); u.append(b); y.append(c)
  u, y = np.concatenate(u, 1), np.concatenate(y, 1); n = len(Us[0]); f = np.fft.rfftfreq(n, .01); f = f[(f >= .06) & (f < .3)][:, None]
  def one(k):
    H = np.sum(y[:, k]*np.conj(u[:, k]), 1)/np.sum(np.abs(u[:, k])**2, 1); w = np.sum(np.abs(u[:, k])**2, 1); ph = -np.unwrap(np.angle(H)); return np.sum(w*ph/(2*np.pi*f[:, 0]))/np.sum(w), np.sqrt(np.sum(w*np.abs(H)**2)/np.sum(w))
  rng = np.random.default_rng(0); m = u.shape[1]; B = np.array([one(rng.integers(0, m, m)) for _ in range(500)]); d, g = one(np.arange(m)); print("%-22s pieces %3d | delay %.2f s [%.2f %.2f] | gain %.2f [%.2f %.2f]" % (lab, m, d, *np.percentile(B[:, 0], [5, 95]), g, *np.percentile(B[:, 1], [5, 95])), flush=True)
U, Y = [], []
for nm in ("tune", "held"):
  if kind == "rec": W = get(nm); U.append(W["u"][PRE:][:2400]); Y.append((W["ays"] - W["rg"])[PRE:][:2400]); continue
  z = np.load("../weave/stick_%s.npz" % kind); f = "../weave/P_%s_s.npz" % kind; np.savez(f, p=z["p"], w=np.load("plant_45_now.npz")["w"]); W = prep2(TUNE if nm == "tune" else HELD, plant=f); r0 = W["res"].copy()
  for s in seeds: W["res"] = r0[:, np.roll(np.arange(r0.shape[1]), 1 + s)]; O = run2(W, pose(ctl2())); U.append(O["sent"][:2400]); Y.append((O["ay"] - W["rg"][PRE:])[:2400])
stat(U, Y, "recorded" if kind == "rec" else "simulated " + kind)
