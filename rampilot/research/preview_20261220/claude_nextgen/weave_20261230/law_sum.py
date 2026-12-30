import numpy as np, glob, sys
HT = ("logged", .45, .6, .7, .8, .9, 1., 1.25, 1.5)
def go(files, lab):
  Zs = [np.load(f) for f in files]; X = [z["X"] for z in Zs if z["X"].ndim == 3]
  if not X: print(lab, "none"); return
  X = np.concatenate(X); w = Zs[0]["w"]; print("\n## %s: %d pieces, %d drives" % (lab, len(X), len(files)))
  for m, h in enumerate(HT):
    ok = np.isfinite(X[:, 5+m].real).all(1)
    if ok.sum() < 5: continue
    best = None
    for L in np.arange(0, .31, .05):
      e = np.exp(-w*L); A = np.stack([X[ok, 0].ravel(), X[ok, 1].ravel()] + [(X[ok, q]*e).ravel() for q in (2, 3, 4)], 1); b = X[ok, 5+m].ravel(); A2, b2 = np.r_[A.real, A.imag], np.r_[b.real, b.imag]; c = np.linalg.lstsq(A2, b2, rcond=None)[0]; R = 1 - np.sum((b2 - A2@c)**2)/np.sum(b2**2)
      if best is None or R > best[0]: best = (R, L, c)
    print("T %-6s road %.2f road' %.2f | lane accel %+.2f  sideways speed %+.2f  offset %+.2f | lag %.2f s, R2 %.2f, n %d" % (h, *best[2], best[1], best[0], ok.sum()))
for m, lo in (("ram", 45), ("ram", 62), ("hand", 40), ("hand", 62)): go(sorted(glob.glob("law_*_%s_%d.npz" % (m, lo))), "%s from %d mph" % (m, lo))
