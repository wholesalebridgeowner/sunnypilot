"""Third tuning round: how much motion sensor (g), 22 % cut (sh), small-error push (k0), look-ahead. Every eligible stretch of the four TUNING drives, on
trucks that reproduce the two wheel-reading drives. Camera reaction as fitted, and 27 % of it for the look-ahead rows."""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv
from wv2 import *
r, kind = ARG; W, info = pickle.load(open("../weave/W_whole_%s_%s.pkl" % (r, kind), "rb")); N6.set_gain(W["gain"]); PF = wv.old.PoseFeedback
def part(g):
  class P:
    def __init__(s): s.q = PF()
    def update(s, *a, **k): return g*s.q.update(*a, **k)
  return P
F = dict(cap=.05, fade=(.15, .35, 1.)); LW = dict(LAW); LW[.9] = LAW[.45] + .27*(LAW[.9] - LAW[.45])
C = [("base", 1., {}, None), ("g0 k1 s1 L", 0., dict(k0=1., sh=1., shh=1., k0h=1., **F), LAW), ("g0 k.8 s1 L", 0., dict(k0=.8, sh=1., shh=1., k0h=.8, **F), LAW), ("g0 k.5 s1 L", 0., dict(k0=.5, sh=1., shh=1., k0h=.8, **F), LAW), ("g0 k.8 s.78 L", 0., dict(k0=.8, **F), LAW), ("g.5 k1 s1 L", .5, dict(k0=1., sh=1., shh=1., k0h=1., **F), LAW), ("g.5 k.8 s1 L", .5, dict(k0=.8, sh=1., shh=1., k0h=.8, **F), LAW), ("g.5 k1 s1", .5, dict(k0=1., sh=1., shh=1., k0h=1.), None), ("g0 k.8 s1 L27", 0., dict(k0=.8, sh=1., shh=1., k0h=.8, **F), LW), ("g.5 k.8 s1 L27", .5, dict(k0=.8, sh=1., shh=1., k0h=.8, **F), LW)]
a = None
for lab, g, kw, L in C:
  wv.old.PoseFeedback = part(g); O = run2(W, pose(ctl2(**kw)), T=.9 if L else None, LAW=L or LAW); m = met(W, O); q = np.array([m["slow"], brms(O["ay"], .06, .24), m["quick"], m["jit"], m["wheel"], m["worst"]])
  if a is None: a = q
  np.savez("../weave/mg_%s_%s_%s.npz" % (kind, r, lab.replace(" ", "+")), q=np.log(q/a), info=np.array(info))
