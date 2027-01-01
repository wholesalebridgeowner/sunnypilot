import glob, numpy as np
pct = lambda x: 100*(np.exp(np.mean(x)) - 1); N = ("weave", "turning", "quick", "jitter")
for k in ("quick22", "quick45-w03", "lin-w03", "now-w03"):
  for lab, skip in (("held back", ("458", "472", "474", "47a")),):
    Z = [np.load(f) for f in sorted(glob.glob("hf_%s_*.npz" % k)) if f[-7:-4] not in skip]; v = np.concatenate([z["v"] for z in Z])*2.23694; s = v < 55.5
    for w in ("0.03", "0.10"):
      for ms in (0, 200):
        g = {q: np.concatenate([z["%s_%s_%d" % (q, w, ms)] for z in Z], 1)[:, s] for q in ("now", "new", "half")}
        print("%-12s play %s +%3d ms n %d | " % (k, w, ms, s.sum()) + " | ".join("%s: " % nm + " ".join("%s %+.0f%%" % (N[i], pct(np.log(g[q][i]/g["now"][i]))) for i in range(4)) + " worst %+.0f cm grown %d" % ((g[q][6] - g["now"][6]).max(), (g[q][7] > 2.5).sum()) for q, nm in (("new", "Dec 16-18"), ("half", "Dec 18"))) + " | today grown %d" % (g["now"][7] > 2.5).sum())
