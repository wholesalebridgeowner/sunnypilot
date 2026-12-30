"""Second tuning round, on every eligible stretch of the four TUNING drives (not the clean picks): horizon, cap, push, fade. Held-back drives not touched."""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv2
from wv2 import *
r, part = ARG[0], int(ARG[1]); f = "../weave/W_whole_%s.pkl" % r
if not os.path.exists(f):
  src = open("../weave/whole.py").read(); i = src.index("def pick"); j = src.index("loop.windows = pick"); info = []; wv2.faint_mode(); wv2.FILT = None; exec(src[i:j]); loop.windows = pick; W = prep2((r,), lo=45); pickle.dump((W, info[:W["res"].shape[1]]), open(f, "wb"))
if part < 0: sys.exit()
W, info = pickle.load(open(f, "rb")); N6.set_gain(W["gain"])
G = [(T, cap, k0, fd) for T in (.9, 1.25) for cap in (.05, .1, .2) for k0 in (.4, .5) for fd in ((.15, .35, 1.), (.4, .8, 1.))]
G = [(.9, .05, .5, (.15, .35, 1.))] + [g for g in G if g != (.9, .05, .5, (.15, .35, 1.))]
a = met(W, run2(W, pose(ctl2()))); pk = lambda m: m["worst"]
for i, (T, cap, k0, fd) in enumerate(G):
  if i % 2 != part: continue
  m = met(W, run2(W, pose(ctl2(cap=cap, k0=k0, fade=fd)), T=T)); np.savez("../weave/r2_%s_%02d.npz" % (r, i), g=np.array([T, cap, k0, fd[0]]), q=np.array([np.log(m[k]/a[k]) for k in ("slow", "quick", "jit", "wheel", "worst")]), info=np.array(info))
