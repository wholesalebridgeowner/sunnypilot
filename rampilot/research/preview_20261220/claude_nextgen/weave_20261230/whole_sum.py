import glob, sys, numpy as np
for kind in sys.argv[1:]:
  Z = [np.load(f) for f in sorted(glob.glob("wh_%s_*.npz" % kind))]; A, B, I = np.concatenate([z["A"] for z in Z], 1), np.concatenate([z["B"] for z in Z], 1), np.concatenate([z["info"] for z in Z]); n = A.shape[1]; rng = np.random.default_rng(0)
  def line(lab, k):
    q = np.log(B[:, k]/A[:, k]); m = 100*(np.exp(q.mean(1)) - 1); bs = 100*(np.exp(np.array([q[0, rng.integers(0, len(k), len(k))].mean() for _ in range(2000)])) - 1); print("%-6s %-34s n %3d | weave by lane reading %+4.0f%% [%+.0f %+.0f] median %+.0f%% (%d better) %.1f -> %.1f cm | own turning %+4.0f%% (%d) | quick %+4.0f%% jitter %+3.0f%% | peak median %+.1f cm, over +5 cm on %d, most %+.1f" % (kind, lab, len(k), m[0], *np.percentile(bs, [5, 95]), 100*(np.exp(np.median(q[0])) - 1), np.sum(q[0] < 0), np.median(A[0, k]), np.median(B[0, k]), m[1], np.sum(q[1] < 0), m[2], m[3], np.median(B[4, k] - A[4, k]), np.sum(B[4, k] - A[4, k] > 5), np.max(B[4, k] - A[4, k])))
  al = np.arange(n); faint = I[:, 0] > .1; bend = I[:, 1] > .2; line("everything", al); line("clear lines, straight", al[~faint & ~bend]); line("clear lines, some bend", al[~faint & bend])
  if faint.any(): line("faint lines", al[faint])
