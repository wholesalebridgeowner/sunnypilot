import glob, os, numpy as np
R = {}
for f in sorted(glob.glob("s2_*.npz")): _, r, kind, law, c = os.path.basename(f)[:-4].split("_"); z = np.load(f); R.setdefault((kind, law, c), []).append((z["q"], z["dp"], z["info"]))
e = lambda x: 100*(np.exp(np.mean(x)) - 1) if len(x) else np.nan; N = {"n": "branch", "B": "B 1.25/.10/.4", "C": "C 1.25/.05/.4"}
for k in sorted(R):
  L = R[k]; q = np.concatenate([a for a, _, _ in L], 1); dp = np.concatenate([b for _, b, _ in L]); I = np.concatenate([c for _, _, c in L]); fa = I[:, 0] > .1
  print("truck %-7s reaction %-4s %-14s drives %d n %d | weave all %+4.0f%% (%d better) clear %+4.0f%% faint %+4.0f%% own turning %+4.0f%% | quick %+3.0f%% jitter %+3.0f%% | peak median %+.1f, >5 cm %d, most %+.1f" % (k[0], k[1], N[k[2]], len(L), q.shape[1], e(q[0]), np.sum(q[0] < 0), e(q[0][~fa]), e(q[0][fa]), e(q[1]), e(q[2]), e(q[3]), np.median(dp), np.sum(dp > 5), dp.max()))
