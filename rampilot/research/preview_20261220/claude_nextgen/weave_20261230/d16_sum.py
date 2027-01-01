"""PS = the build (Dec 16-18 steering below 55, 2346cfd from 65). New drive 488 alone; weak-line stretches; 56-62 mph; and the recorded quick motion the trucks must reproduce."""
import glob, sys, numpy as np
N = ("weave", "turning", "quick", "jitter"); pct = lambda x: 100*(np.exp(np.mean(x)) - 1); HELD = ("462", "46f", "475", "476", "480", "483", "485", "486", "488")
for k in ("quick22", "quick45-w03", "lin-w03", "now-w03"):
  Z = {r: np.load("fa_%s_%s.npz" % (k, r)) for r in HELD}
  for lab, rs, sel in (("488 alone (never used before)", ("488",), lambda z: z["v"] > 0), ("weak lane lines", HELD, lambda z: z["info"][:, 0] > .1), ("56-62 mph", HELD, lambda z: z["v"]*2.23694 > 56), ("45-55 mph", HELD, lambda z: z["v"]*2.23694 < 55.5)):
    for ms in (0, 200):
      a = np.concatenate([Z[r]["base_%d" % ms][:, sel(Z[r])] for r in rs], 1); s = "%-12s %-30s +%3d n %2d" % (k, lab, ms, a.shape[1])
      for v in ("P", "PS"):
        b = np.concatenate([Z[r]["%s_%d" % (v, ms)][:, sel(Z[r])] for r in rs], 1); q = np.log(b[:4]/a[:4]); s += " | %-2s " % v + " ".join("%s %+3.0f%%(%d)" % (N[i], pct(q[i]), np.sum(q[i] < 0)) for i in range(4)) + " peak worst %+.0f" % np.max(b[6] - a[6])
      print(s)
