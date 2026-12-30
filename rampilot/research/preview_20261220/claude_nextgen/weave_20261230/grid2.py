import sys
from wv2 import *
part, of = int(sys.argv[1]), int(sys.argv[2]); W = get("tune"); B = met(W, run2(W, pose(ctl2()))); r = lambda M, q: 100*(np.exp(np.mean(np.log((M[q] + 1e-6)/(B[q] + 1e-6)))) - 1)
G = [(T, cap, k0) for T in (.6, .7, .8, .9, 1.) for cap in (.05, .1, .15) for k0 in (.4, .5, .6, .7)][part::of]
def worst_case(kw, T):  # share of the camera's extra reaction wrong, or truck wrong: mean slow against 2346cfd on the same truck
  o = []
  for var, lw in ((dict(delay=.1), 1.), (dict(K=1.2), 1.), (dict(), .5)):
    b = met(W, run2(W, pose(ctl2()), var=var, law=lw)); m = met(W, run2(W, pose(ctl2(**kw)), T=T, var=var, law=lw)); o.append([100*(np.exp(np.mean(np.log(m[q]/b[q]))) - 1) for q in ("slow", "quick", "jit")])
  return o
for T, cap, k0 in G:
  kw = dict(cap=cap, k0=k0); M = met(W, run2(W, pose(ctl2(**kw)), T=T)); s = worst_case(kw, T)
  print("%.1f %.2f %.1f" % (T, cap, k0), " ".join("%.1f" % r(M, q) for q in ("slow", "quick", "fast", "jit", "wheel", "worst")), "| delay+100ms %.0f %.0f %.0f | K+20%% %.0f %.0f %.0f | keenness half %.0f %.0f %.0f" % tuple(sum(s, [])), flush=True)
