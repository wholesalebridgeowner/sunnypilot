"""Undo the changes since the Dec 16-18 builds one at a time (45-62 mph only), every eligible stretch of the four TUNING drives."""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv
from wv2 import *
import wv2
r, kind = ARG; f = "../weave/W_whole_%s_%s.pkl" % (r, kind)
if not os.path.exists(f):
  src = open("../weave/whole.py").read(); i = src.index("def pick"); j = src.index("loop.windows = pick"); info = []; wv2.faint_mode(); wv2.FILT = None; exec(src[i:j]); loop.windows = pick; W = prep2((r,), lo=45, plant="../weave/P_%s.npz" % kind); pickle.dump((W, info[:W["res"].shape[1]]), open(f, "wb"))
W, info = pickle.load(open(f, "rb")); N6.set_gain(W["gain"]); PF = wv.old.PoseFeedback
class Wheel:
  def update(s, *a, **k): return 0.
C = [("2346cfd", PF, {}), ("p", PF, dict(k0=1., k0h=1.)), ("s", PF, dict(sh=1., shh=1.)), ("ps", PF, dict(k0=1., k0h=1., sh=1., shh=1.)), ("w", Wheel, {}), ("psw", Wheel, dict(k0=1., k0h=1., sh=1., shh=1.)), ("psL", PF, dict(k0=1., k0h=1., sh=1., shh=1., cap=.05, fade=(.15, .35, 1.))), ("48c", Wheel, dict(k0=.5, k0h=.5, sh=1., shh=1.))]
a = None
for lab, P, kw in C:
  wv.old.PoseFeedback = P; O = run2(W, pose(ctl2(**kw)), T=.9 if "cap" in kw else None); m = met(W, O); g = brms(O["ay"], .06, .24); q = np.array([m["slow"], g, m["quick"], m["jit"], m["wheel"]])
  if a is None: a = q
  np.savez("../weave/un_%s_%s_%s.npz" % (kind, r, lab), q=np.log(q/a), info=np.array(info))
