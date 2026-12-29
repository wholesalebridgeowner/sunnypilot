"""How right is the camera's own path when it says the bend ends? Predicted change of lateral accel h s ahead against what the plan then asked for (plan's 0.5 s point, h - 0.5 s later)."""
import sys, glob, numpy as np
r = sys.argv[1]; z = np.load("../q/inc_00000%s.npz" % r); D = z["data"]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda k: D[:, C[k]]
Z = [np.load(f) for f in sorted(glob.glob("../q/plans/%s_*.npz" % r))]; Z = [q for q in Z if len(q["t"])]; T = np.concatenate([q["t"] for q in Z]); K = np.concatenate([q["k"] for q in Z]); o = np.argsort(T); T, K = T[o], K[o]
t = g("t"); v = np.interp(T, t, np.nan_to_num(g("v"))); near = lambda c: np.nan_to_num(g(c))[np.clip(np.searchsorted(t, T), 0, len(t)-1)]; ok = (near("lat") > .5) & (near("lc") < .5) & (near("pressed") < .5) & (v > 18); TI = 10*(np.arange(K.shape[1])/32)**2
now = np.array([np.interp(.5, TI, k) for k in K]); n = 0; out = []
for i, h in ((9, 10*(9/32)**2), (10, 10*(10/32)**2), (12, 10*(12/32)**2)):
  pred = (K[:, i] - now)*v**2; j = np.searchsorted(T, T + h - .5); good = ok & (j < len(T)); j = np.minimum(j, len(T)-1); good &= np.abs(T[j] - T - h + .5) < .08; good &= ok[j]
  real = (now[j] - now)*v**2; A = now*v**2; s = np.sign(A); m = good & (np.abs(A) > 1.) & (s*pred < -.4); out.append((h, pred[m]*s[m], real[m]*s[m]))
np.savez("pc_%s.npz" % r, **{"p%d" % i: a[1] for i, a in enumerate(out)}, **{"r%d" % i: a[2] for i, a in enumerate(out)}, h=[a[0] for a in out])
