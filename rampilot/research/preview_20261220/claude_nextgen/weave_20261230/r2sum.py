import glob, numpy as np
R = {}
for f in sorted(glob.glob("r2_*.npz")): z = np.load(f); R.setdefault(tuple(z["g"]), []).append((z["q"], z["info"]))
rows = []
for g, L in R.items():
  q = np.concatenate([a for a, _ in L], 1); I = np.concatenate([b for _, b in L]); fa = I[:, 0] > .1; be = I[:, 1] > .2; e = lambda x: 100*(np.exp(np.mean(x)) - 1) if len(x) else np.nan; rows.append((e(q[0]), g, len(L), q.shape[1], e(q[0][~fa & ~be]), e(q[0][~fa & be]), e(q[0][fa]), e(q[1]), e(q[2]), e(q[3]), e(q[4]), np.sum(q[0] < 0)))
print("tuning drives, every stretch | T cap push fade-from | weave all / clear straight / bends / faint | quick jitter wheel worst")
for r in sorted(rows)[:30]: print("%.2f %.2f %.1f %.2f  drives %d n %d (%d better) | %+4.0f / %+4.0f / %+4.0f / %+4.0f | %+3.0f %+3.0f %+3.0f %+3.0f" % (*r[1], r[2], r[3], r[11], r[0], *r[4:11]))
