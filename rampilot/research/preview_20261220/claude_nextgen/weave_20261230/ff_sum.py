import glob, numpy as np
N = ("weave", "turning", "quick", "jitter"); pct = lambda x: 100*(np.exp(np.mean(x)) - 1); TU = ("458", "472", "474", "47a"); HE = ("462", "46f", "475", "476", "480", "483", "485", "486", "488")
print("Reproduction, 458 (steered by the Dec 16-18 law): recorded quick / turning against simulated 'old'")
for k in ("quick22", "quick45-w03", "lin-w03", "now-w03"):
  z = np.load("ff_%s_458_0.npz" % k); print("  %-12s recorded %.1f / %.1f, simulated %.1f / %.1f" % (k, *z["rec"].mean(1), z["old_0"][2].mean(), 100*z["old_0"][1].mean() if z["old_0"][1].mean() < 1 else z["old_0"][1].mean()))
for ms in (0, 200):
  for k in ("quick22", "quick45-w03", "lin-w03", "now-w03"):
    for lab, rs in (("tuning", TU), ("held back", HE)):
      F = [(r, "ff_%s_%s_%d.npz" % (k, r, ms)) for r in rs]
      try: Z = [np.load(f) for _, f in F]
      except FileNotFoundError: continue
      for sl, sel in (("45-55.5", lambda z: z["v"]*2.23694 < 55.5), ("weak lines", lambda z: z["info"][:, 0] > .1), ("bends", lambda z: z["info"][:, 1] > .2)):
        if lab == "tuning" and sl != "45-55.5": continue
        a, b, o = (np.concatenate([z["%s_%d" % (q, ms)][:, sel(z)] for z in Z], 1) for q in ("now", "new", "old")); sh = np.concatenate([z["sh_new"][sel(z)] for z in Z]); q, w = np.log(b[:4]/a[:4]), np.log(o[:4]/a[:4])
        print("+%3d %-12s %-9s %-10s n %2d share of 2346cfd %.2f | build " % (ms, k, lab, sl, a.shape[1], sh.mean()) + " ".join("%s %+3.0f%%(%d)" % (N[i], pct(q[i]), np.sum(q[i] < 0)) for i in range(4)) + " | peak %+.1f worst %+.0f cm | growing %d vs %d | step/20ms max %.0f vs %.0f | Dec16 law: weave %+.0f%% quick %+.0f%% jitter %+.0f%%" % (np.mean(b[6] - a[6]), np.max(b[6] - a[6]), np.sum(b[7] > 2.5), np.sum(a[7] > 2.5), b[9].max(), a[9].max(), pct(w[0]), pct(w[2]), pct(w[3])))
for t, nm in (("cross", ("quick", "jitter", "peak cm", "late wobble", "torque", "request jitter")), ("lc", ("off plan in it cm", "after it cm", "jerk", "torque")), ("rel", ("overshoot cm", "left at 8-12 s", "left at 17 s+", "torque"))):
  for k in ("quick45-w03", "now-w03"):
    L = [np.load(f) for f in sorted(glob.glob("ds_%s_%s_*.npz" % (t, k)))]
    if not L: continue
    print(t, k, "stretches", sum(len(z["v"]) for z in L))
    for q in [q for q in L[0].files if "_" in q]: x = np.concatenate([z[q] for z in L], 1); print("   %-12s" % q, " ".join("%s %.2f (max %.2f)" % (nm[i], x[i].mean(), x[i].max()) for i in range(len(nm))))
