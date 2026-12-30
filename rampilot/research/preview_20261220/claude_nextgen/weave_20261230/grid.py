import sys, itertools, numpy as np
from wv import *
part, of = int(sys.argv[1]), int(sys.argv[2]); W = prep(("458", "45d", "45f")); B = met(W, loop.run(W, pose(ctl())))
G = [(s, g, k0, ef, tau) for s in (1., 2., 3.8) for g in (.5, .8, 1.) for k0 in (.2, .4, .6, .8) for ef in (0., .5, 1.) for tau in (0., .1)][part::of]
r = lambda M, q: 100*(np.exp(np.mean(np.log((M[q] + 1e-6)/(B[q] + 1e-6)))) - 1)
for s, g, k0, ef, tau in G:
  M = met(W, loop.run(W, pose(ctl(ff=(.18, s, tau, g), k0=k0, errf=ef)))); print("%.1f %.1f %.1f %.1f %.1f" % (s, g, k0, ef, tau), " ".join("%.1f" % r(M, q) for q in ("slow", "quick", "fast", "jit", "wheel", "worst")), int(np.sum(M["slow"] > B["slow"])), flush=True)
