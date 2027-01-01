import glob, sys, numpy as np
N = ("weave", "own turning", "quick", "jitter", "wheel"); TU = ("458", "472", "474", "47a"); pct = lambda x: 100*(np.exp(np.mean(x)) - 1)
def load(kind, sel): return [np.load(f) for f in sorted(glob.glob("fa_%s_*.npz" % kind)) if sel(f.split("_")[-1][:-4])]
for lab, sel in (("TUNING", lambda r: r in TU), ("HELD-BACK", lambda r: r not in TU and r != "488")):
  for kind in sys.argv[1:]:
    L = load(kind, sel)
    if not L: continue
    print("%s, truck %s, drives %d" % (lab, kind, len(L)))
    for ms in (0, 100, 200, 300):
      a = np.concatenate([z["base_%d" % ms] for z in L], 1)
      if ms == 0: print("   2346cfd level        weave %.2f quick %.2f jitter %.2f  n %d" % (a[0].mean(), a[2].mean(), a[3].mean(), a.shape[1]))
      for k in ("P", "S", "PS"):
        b = np.concatenate([z["%s_%d" % (k, ms)] for z in L], 1); q = np.log(b[:5]/a[:5]); print("   +%3d ms %-2s " % (ms, k) + " ".join("%s %+4.0f%%(%d/%d)" % (N[i], pct(q[i]), np.sum(q[i] < 0), q.shape[1]) for i in (0, 1, 2, 3)) + " | peak %+.1f cm, worst +%.0f | growing %d (now %d) | full torque %d (now %d)" % (np.mean(b[6] - a[6]), np.max(b[6] - a[6]), np.sum(b[7] > 2.5), np.sum(a[7] > 2.5), np.sum(b[8] > .98), np.sum(a[8] > .98)))
