import glob, os, sys, numpy as np
S = {"tune": ("458", "472", "474", "47a"), "held": ("462", "46f", "475", "476", "480", "483", "485", "486")}[sys.argv[1]]; R = {}
for f in sorted(glob.glob("gt_*.npz")):
  _, k, r, l = os.path.basename(f)[:-4].split("_"); z = np.load(f)
  if r in S: R.setdefault((l, k), []).append((z["q"], z["raw"], z["info"]))
e = lambda x: 100*(np.exp(np.mean(x)) - 1) if len(x) else np.nan; rng = np.random.default_rng(0)
for (l, k), L in sorted(R.items()):
  q = np.concatenate([a for a, _, _ in L], 1); w = np.concatenate([b for _, b, _ in L], 1); I = np.concatenate([b for _, _, b in L]); fa = I[:, 0] > .1; n = q.shape[1]; bs = [e(q[0, rng.integers(0, n, n)]) for _ in range(1000)]
  print("%-8s %-11s drives %d n %d | weave %+4.0f%% [%+.0f %+.0f] (%d better) median %+.0f%% faint %+4.0f%% turning %+4.0f%% | quick %+4.0f%% (max x%.1f) jitter %+4.0f%% wheel %+4.0f%% | peak med %+.1f, >5 cm %d, most %+.1f" % (l, k, len(L), n, e(q[0]), *np.percentile(bs, [5, 95]), np.sum(q[0] < 0), 100*(np.exp(np.median(q[0])) - 1), e(q[0][fa]), e(q[1]), e(q[2]), np.exp(q[2].max()), e(q[3]), e(q[4]), np.median(q[6]), np.sum(q[6] > 5), q[6].max()))
