"""How much play in the wheel reading makes the simulator reproduce the quick motion that was RECORDED on the two drives that steered by the wheel reading?"""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv, wv2
from wv2 import *
r, kind = ARG; PF = wv.old.PoseFeedback; src = open("../weave/whole.py").read(); i = src.index("def pick"); j = src.index("loop.windows = pick"); info = []; wv2.faint_mode(); wv2.FILT = None; exec(src[i:j]); loop.windows = pick
class Wheel:
  def update(s, *a, **k): return 0.
wv.old.PoseFeedback = Wheel; full = dict(k0=1., k0h=1., sh=1., shh=1.); half = dict(k0=.5, k0h=.5, sh=1., shh=1.); law = {"458": full, "462": half}[r]
W = prep2((r,), lo=45, plant="plant_45_now.npz" if kind == "now" else "../weave/P_%s.npz" % kind); n = W["res"].shape[1]; pickle.dump((W, info[:n]), open("../weave/W_whole_%s_%s.pkl" % (r, kind), "wb")); O = run2(W, pose(ctl2(**law)))
md = lambda x, *b: np.median(brms(x, *b)); rec = (100*md(W["off"][PRE:], .06, .24), 100*md(W["ays"][PRE:], .25, .7), 100*md(W["ays"][PRE:], .75, 1.5), 350*md(W["u"][PRE:], .25, .7), 350*md(W["u"][PRE:], .75, 1.5)); sim = (100*md(W["off"][PRE:] - O["dy"], .06, .24), 100*md(O["ay"], .25, .7), 100*md(O["ay"], .75, 1.5), 350*md(O["sent"], .25, .7), 350*md(O["sent"], .75, 1.5))
print("%s own law, truck %-11s n %d | simulated / recorded: weave %.1f/%.1f, turning quick %.1f/%.1f jitter %.1f/%.1f, torque quick %.1f/%.1f jitter %.1f/%.1f" % ((r, kind, n) + tuple(x for p in zip(sim, rec) for x in p)))
