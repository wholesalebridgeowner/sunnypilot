import glob, numpy as np
F = sorted(glob.glob("lag_*.npz")); Z = [np.load(f) for f in F]; rs = np.concatenate([[f[4:7]]*len(z["v"]) for f, z in zip(F, Z)]); v = np.concatenate([z["v"] for z in Z])*2.237; sel = v < 55.5
print("does the setting replay real drives? quick motion recorded against simulated with the steering that drove it")
for r, k in (("458", "old"), ("462", "old"), ("475", "now"), ("488", "now")):
  z = np.load("lag_%s.npz" % r); print("  %s rec %.1f |" % (r, z["rec"].mean()), " ".join("play %s %.1f" % (w, z["%s_%s_0" % (k, w)][0].mean()) for w in ("0.03", "0.06", "0.10")))
for w in ("0.03", "0.06", "0.10"):
  for ms in (0, 200):
    a, b = (np.concatenate([z["%s_%s_%d" % (k, w, ms)] for z in Z], 1) for k in ("now", "new")); g = lambda x: (x[7] > 1.5*x[6]) & (x[6] > 1.5*x[5])
    print("play %s delay %d ms, %d stretches 45-55.5 | over .75 m/s2: today %d, build %d, only build %d, only today %d | largest %.2f / %.2f | quick %+.0f%% weave %+.0f%% | growing in every third: today %d build %d | torque max %.2f / %.2f" % (w, 450 + ms, sel.sum(), (a[2] > .75)[sel].sum(), (b[2] > .75)[sel].sum(), ((b[2] > .75) & (a[2] <= .75))[sel].sum(), ((a[2] > .75) & (b[2] <= .75))[sel].sum(), a[2][sel].max(), b[2][sel].max(), 100*(np.exp(np.mean(np.log(b[0]/a[0])[sel])) - 1), 100*(np.exp(np.mean(np.log(b[8]/a[8])[sel])) - 1), g(a)[sel].sum(), g(b)[sel].sum(), a[4][sel].max(), b[4][sel].max()))
