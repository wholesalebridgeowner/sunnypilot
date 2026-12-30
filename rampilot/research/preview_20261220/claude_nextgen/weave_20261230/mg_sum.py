import glob, os, sys, numpy as np
R = {}
for f in sorted(glob.glob("mg_*.npz")): _, k, r, l = os.path.basename(f)[:-4].split("_"); z = np.load(f); R.setdefault(l, {}).setdefault(k, []).append((z["q"], z["info"]))
e = lambda x: 100*(np.exp(np.mean(x)) - 1)
for l, K in R.items():
  if l == "base": continue
  for k, L in K.items(): q = np.concatenate([a for a, _ in L], 1); I = np.concatenate([b for _, b in L]); fa = I[:, 0] > .1; print("%-15s %-11s n %d | weave %+4.0f%% (%d better) faint %+4.0f%% own turning %+4.0f%% | quick %+4.0f%% jitter %+4.0f%% wheel %+4.0f%% worst %+4.0f%%" % (l.replace("+", " "), k, q.shape[1], e(q[0]), np.sum(q[0] < 0), e(q[0][fa]), e(q[1]), e(q[2]), e(q[3]), e(q[4]), e(q[5])))
