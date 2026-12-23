"""Linearly fill NaN runs of <= 20 samples (0.2 s) in every column, for forced replay windows. Writes inc_<r>i.npz."""
import sys, numpy as np
for r in sys.argv[1:]:
  z = np.load("inc_%s.npz" % r); X = z["data"].copy(); n = len(X); idx = np.arange(n); filled = 0
  for c in range(X.shape[1]):
    x = X[:, c]; bad = ~np.isfinite(x)
    if not bad.any() or bad.all(): continue
    d = np.diff(np.r_[0, bad.astype(int), 0]); s, e = np.where(d == 1)[0], np.where(d == -1)[0]
    for a, b in zip(s, e):
      if b - a <= 20 and a > 0 and b < n: x[a:b] = np.interp(idx[a:b], [a - 1, b], [x[a - 1], x[b]]); filled += b - a
  np.savez_compressed("inc_%si.npz" % r, data=X, cols=z["cols"]); print(r, "filled samples", filled)
