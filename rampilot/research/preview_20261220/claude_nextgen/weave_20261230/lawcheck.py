"""Is the plan's extra reaction 0.9 s ahead (against 0.45 s) there on every drive? Per drive: des_.9 - des_.45 on lane accel, sideways speed, offset, plus road terms; then predicted on drives left out."""
import glob, os, numpy as np
R = []
for lo in (45, 62):
  for f in sorted(glob.glob("law_*_ram_%d.npz" % lo)):
    z = np.load(f)
    if z["X"].ndim == 3: X = z["X"]; X = X[np.isfinite(X[:, 10].real).all(1)]; R.append((os.path.basename(f).split("_")[1], lo, X, z["w"]))
def des(X, w): e = np.exp(-w*.05); return np.stack([X[:, 0].ravel(), X[:, 1].ravel()] + [(X[:, q]*e).ravel() for q in (2, 3, 4)], 1), (X[:, 10] - X[:, 6]).ravel()
ri = lambda a: np.concatenate([a.real, a.imag])
for lo in (45, 62):
  S = [(n, X, w) for n, l, X, w in R if l == lo and len(X)]; print("from %d mph: drive, pieces | extra on lane accel, sideways speed, offset | share of the extra explained when this drive was left out of the fit" % lo)
  for n, X, w in S:
    A, b = des(X, w); c = np.linalg.lstsq(ri(A), ri(b), rcond=None)[0]; O = [des(X2, w2) for n2, X2, w2 in S if n2 != n]; c2 = np.linalg.lstsq(ri(np.concatenate([o[0] for o in O])), ri(np.concatenate([o[1] for o in O])), rcond=None)[0]; print("  %s n%3d | %+.2f %+.2f %+.2f | %.2f" % (n, len(X), *c[2:], 1 - np.sum((ri(b) - ri(A)@c2)**2)/np.sum(ri(b)**2)))
