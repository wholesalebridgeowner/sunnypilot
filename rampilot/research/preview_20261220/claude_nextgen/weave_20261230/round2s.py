"""Stress of three settings on every eligible stretch of the four TUNING drives: truck model x camera reaction. Held-back drives not touched."""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv2
from wv2 import *
r, kind = ARG; f = "../weave/W_whole_%s_%s.pkl" % (r, kind)
if not os.path.exists(f):
  src = open("../weave/whole.py").read(); i = src.index("def pick"); j = src.index("loop.windows = pick"); info = []; wv2.faint_mode(); wv2.FILT = None; exec(src[i:j]); loop.windows = pick; W = prep2((r,), lo=45, plant="plant_45_now.npz" if kind == "now" else "../weave/P_%s.npz" % kind); pickle.dump((W, info[:W["res"].shape[1]]), open(f, "wb"))
W, info = pickle.load(open(f, "rb")); N6.set_gain(W["gain"])
def weak(s, T): L = dict(LAW); L[T] = LAW[.45] + s*(LAW[T] - LAW[.45]); return L
C = {"now on the branch .9/.05/.5": (.9, .05, .5), "B 1.25/.10/.4": (1.25, .10, .4), "C 1.25/.05/.4": (1.25, .05, .4)}; a0 = None
for law, s in (("fit", 1.), ("27%", .27), ("none", 0.)):
  for lab, (T, cap, k0) in C.items():
    if a0 is None: O = run2(W, pose(ctl2())); a0 = met(W, O); g0 = brms(O["ay"], .06, .24); p0 = np.nanmax(np.abs(W["off"][PRE:] - O["dy"]), 0)*100
    O = run2(W, pose(ctl2(cap=cap, k0=k0, fade=(.15, .35, 1.))), T=T, LAW=weak(s, T)); m = met(W, O); g = brms(O["ay"], .06, .24); p = np.nanmax(np.abs(W["off"][PRE:] - O["dy"]), 0)*100
    np.savez("../weave/s2_%s_%s_%s_%s.npz" % (r, kind, law.strip("%"), lab[0]), q=np.array([np.log(m["slow"]/a0["slow"]), np.log(g/g0), np.log(m["quick"]/a0["quick"]), np.log(m["jit"]/a0["jit"])]), dp=p - p0, info=np.array(info))
