import glob, os, sys, numpy as np
R = {}
for f in sorted(q for k in sys.argv[1:] for q in glob.glob("un_%s_*.npz" % k)): _, k, r, l = os.path.basename(f)[:-4].split("_"); z = np.load(f); R.setdefault((k, l), []).append((z["q"], z["info"]))
N = {"p": "full push on small errors", "s": "no 22 % cut", "ps": "both", "w": "no motion sensor", "psw": "all three = Dec16-18", "4fd": "half push = 4fd26a0", "48c": "48cb508 law", "psL": "both + look-ahead", "sLA": "no 22 % cut + look-ahead"}
for (k, l), L in R.items():
  if l == "2346cfd": continue
  q = np.concatenate([a for a, _ in L], 1); I = np.concatenate([b for _, b in L]); fa = I[:, 0] > .1; e = lambda x: 100*(np.exp(np.mean(x)) - 1)
  print("truck %-7s %-26s n %d | weave %+4.0f%% (faint %+4.0f%%) own turning %+4.0f%% | quick %+4.0f%% jitter %+4.0f%% wheel %+4.0f%%" % (k, N[l], q.shape[1], e(q[0]), e(q[0][fa]), e(q[1]), e(q[2]), e(q[3]), e(q[4])))
