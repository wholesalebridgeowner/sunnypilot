"""The Dec 16-18 steering at 45-55 mph only, easing to 2346cfd by 65 mph: push and motion sensor undone SEPARATELY, then together.
 P = full push (no 0.78 cut, 100 % on small errors) below 55; S = wheel reading instead of the motion sensor below 55; PS = both. From 65 mph all are 2346cfd.
Every eligible 25 s stretch at 45-62 mph, per drive and truck model, each at 0/100/200/300 ms more delay against 2346cfd at the SAME delay."""
import sys, time; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv, wv2
from wv2 import *
r, kind = ARG[0], ARG[1]; DL = [int(x) for x in ARG[2].split(",")] if len(ARG) > 2 else (0, 100, 200, 300); held = r not in TUNE; f = "../weave/W_whole_%s_%s.pkl" % (r, kind); t0 = time.time()
if not os.path.exists(f):
  src = open("../weave/whole.py").read(); i = src.index("def pick"); j = src.index("loop.windows = pick"); info = []; wv2.faint_mode(); wv2.FILT = None; exec(src[i:j]); loop.windows = pick; W = prep2((r,), lo=45, plant="../weave/P_%s.npz" % kind); pickle.dump((W, info[:W["res"].shape[1]]), open(f, "wb"))
W, info = pickle.load(open(f, "rb")); N6.set_gain(W["gain"]); LH = laws(only=HELD) if held else dict(LAW); PFM = wv.old.PoseFeedback.update.__globals__; B0 = PFM["BLEND_V"]; B1 = (24.6, 29.0)
VAR = {"base": (B0, {}), "P": (B0, dict(k0=1., sh=1.)), "S": (B1, {}), "PS": (B1, dict(k0=1., sh=1.))}
def score(O):
  m = met(W, O); q = O["ay"]; a, b = brms(q[:1000], .25, .9, 0), brms(q[-1000:], .25, .9, 0)
  return np.array([m["slow"], brms(q, .06, .24), m["quick"], m["jit"], m["wheel"], m["worst"], np.nanmax(np.abs(W["off"][PRE:] - O["dy"]), 0)*100, b/a, np.max(np.abs(O["u"]), 0)])
out = {}
for ms in DL:
  for k, (bl, kw) in VAR.items():
    PFM["BLEND_V"] = bl; out["%s_%d" % (k, ms)] = score(run2(W, pose(ctl2(**kw)), LAW=LH, var={"delay": ms/1000} if ms else None))
np.savez("../weave/fa_%s_%s.npz" % (kind, r), info=np.array(info), v=W["v"][PRE:].mean(0), **out); print(r, kind, W["res"].shape[1], "stretches %.0f s" % (time.time() - t0), flush=True)
