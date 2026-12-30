import numpy as np, glob
Z = [np.load(f) for f in sorted(glob.glob("hz_*.npz"))]; X = np.concatenate([z["X"] for z in Z]); Y = np.concatenate([z["Y"] for z in Z]); de = np.concatenate([z["de"] for z in Z]); print("drives", len(Z), "pieces", sum(int(z["n"]) for z in Z)); HT = (.3, .4, .5, .6, .7, .8, 1., 1.25, 1.5, 2.); ok = np.isfinite(de) & np.isfinite(X).all(1) & np.isfinite(Y).all(1); X, Y, de = X[ok], Y[ok], de[ok]
i0 = 2
for i, h in enumerate(HT):
  c = np.linalg.lstsq(X, Y[:, i], rcond=None)[0]; cd = np.linalg.lstsq(X, Y[:, i] - Y[:, i0], rcond=None)[0]
  print("T %.2f s | matches the logged request: corr %.3f slope %.2f miss %.3f | turn now %+.2f sideways speed %+.2f offset %+.2f | against T .5: %+.2f %+.2f %+.2f (R2 %.2f)" % (h, np.corrcoef(Y[:, i], de)[0, 1], np.polyfit(de, Y[:, i], 1)[0], np.std(Y[:, i] - de), *c, *cd, 1 - np.var(Y[:, i] - Y[:, i0] - X@cd)/max(np.var(Y[:, i] - Y[:, i0]), 1e-9)))
