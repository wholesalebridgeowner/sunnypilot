"""The pick of round 3 as it would be built: on straight road at 45-62 mph (the look-ahead's own weight w) the wheel reading steers instead of the motion
sensor; 80 % push and 22 % cut stay as on the truck; anywhere else 2346cfd. Fit, 27 % and none of the camera reaction; 100 ms and 200 ms slower truck."""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv, wv2
from wv2 import *
r, kind, held = ARG[0], ARG[1], ARG[0] in ("462", "46f", "475", "476", "480", "483", "485", "486"); f = "../weave/W_whole_%s_%s.pkl" % (r, kind)
if not os.path.exists(f):
  src = open("../weave/whole.py").read(); i = src.index("def pick"); j = src.index("loop.windows = pick"); info = []; wv2.faint_mode(); wv2.FILT = None; exec(src[i:j]); loop.windows = pick; W = prep2((r,), lo=45, plant="../weave/P_%s.npz" % kind); pickle.dump((W, info[:W["res"].shape[1]]), open(f, "wb"))
W, info = pickle.load(open(f, "rb")); N6.set_gain(W["gain"]); PF = wv.old.PoseFeedback; LH = laws(only=HELD) if held else dict(LAW); GW = {"w": None, "n": 0}
class P:
  def __init__(s): s.q = PF(); s.j = GW["n"]; GW["n"] += 1
  def update(s, *a, **k): x = s.q.update(*a, **k); return x*(1 - GW["w"][s.j])
def cand(cap=.05, k0=.8, lo=.15, hi=.35, tau=1.):
  GW["n"] = 0
  def c(st, des, act, g, rg, v, I, frz, k):
    q = st.get("bq", np.abs(des)); a = np.abs(des); q = np.maximum(a, q + DT/(tau + DT)*(a - q)); st["bq"] = q; w = np.clip((hi - q)/(hi - lo), 0, 1)*(1 - N17.ramp(v, 27.7, 29.)); GW["w"] = w
    return ctl(k0=.8 + (k0 - .8)*w)(st, des + w*np.clip(st["delta"], -cap, cap), act, g, rg, v, I, frz, k)
  return c
def weak(s): L = dict(LH); L[.9] = LH[.45] + s*(LH[.9] - LH[.45]); return L
def score(O): m = met(W, O); p = np.nanmax(np.abs(W["off"][PRE:] - O["dy"]), 0)*100; return np.array([m["slow"], brms(O["ay"], .06, .24), m["quick"], m["jit"], m["wheel"], m["worst"], p])
def base(**k): wv.old.PoseFeedback = PF; return score(run2(W, pose(ctl2()), LAW=LH, **k))
def new(L, **k): c = cand(); wv.old.PoseFeedback = P; return score(run2(W, pose(c), T=.9, LAW=L, **k))
a = base(); R = {"fit": (new(LH), a), "27": (new(weak(.27)), a), "none": (new(weak(0.)), a)}
for ms in (100, 200): v = {"delay": ms/1000}; R["slow%d" % ms] = (new(LH, var=v), base(var=v))
for k, (x, y) in R.items(): q = np.log(x/y); q[6] = x[6] - y[6]; np.savez("../weave/gt_%s_%s_%s.npz" % (kind, r, k), q=q, raw=np.array([x[2], y[2], x[0], y[0]]), info=np.array(info))
