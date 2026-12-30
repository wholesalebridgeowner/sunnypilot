import glob, os, numpy as np
e = lambda x: 100*(np.exp(np.mean(x)) - 1)
for k in ("now-w03", "quick22", "lin-w03"):
  L = [np.load(f) for f in sorted(glob.glob("uh_%s_*_psw.npz" % k))]; q = np.concatenate([z["q"] for z in L], 1); I = np.concatenate([z["info"] for z in L]); fa = I[:, 0] > .1
  print("Dec16-18 law, held-back drives, truck %-8s drives %d n %d | weave %+.0f%% (%d better) faint %+.0f%% turning %+.0f%% | quick %+.0f%% jitter %+.0f%% wheel %+.0f%%" % (k, len(L), q.shape[1], e(q[0]), np.sum(q[0] < 0), e(q[0][fa]), e(q[1]), e(q[2]), e(q[3]), e(q[4])))
