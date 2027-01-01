"""The shipped files in the closed loop on every eligible 25 s stretch at 45-62 mph: 2346cfd, the build, and the 12/16-12/18 steering. r kind delays(ms).
Also: how well 'old' reproduces a drive that was steered by it (458), and the peak command step per 20 ms."""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv, wv2
from wv2 import *
from shipmid import Law
r, kind = ARG[:2]; DL = [int(x) for x in ARG[2].split(",")]; W, info = pickle.load(open("../weave/W_whole_%s_%s.pkl" % (r, kind), "rb")); N6.set_gain(W["gain"]); LH = dict(LAW) if r in TUNE else laws(only=HELD); N = W["res"].shape[1]
class Half(Law):
  """48cb508's steering (half push on small errors, full on large, wheel reading, no .78) where the share is 0; 2346cfd where it is 1."""
  def __call__(s, v, des, wheel, ya, lc=False, pose=True):
    m, push, kp = super().__call__(v, des, wheel, ya, lc, pose); e = des - m; z = np.clip((np.abs(e) - .3)/.5, 0, 1); return m, push, kp - (1 - s.sh)*.5*(1 - z)
def law(mode):
  def c(st, des, act, g, rg, v, I, frz, k):
    L = st.setdefault("L", Half(len(v), "new") if mode == "half" else Law(len(v), mode)); m, push, kp = L(v, des, act, g); lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; e = des - m; q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q
    bd = ss(ss(q, des), des - rg); spd = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1); f = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - K["BEND_START"], 0)*NGM.GAIN*spd, K["EXTRA_MAX"])
    err = e*(1 + lsf/v**2)*push; I = np.where(frz, I, I + err*.3*DT); SH.append(L.sh.copy()); return (kp*err + I + des - rg + f)/2. + np.clip(e/.3, -1, 1)*.05, I
  return c
def score(O):
  m = met(W, O); q = O["ay"]; a, b = brms(q[:1000], .25, .9, 0), brms(q[-1000:], .25, .9, 0)
  return np.array([m["slow"], brms(q, .06, .24), m["quick"], m["jit"], m["wheel"], m["worst"], np.nanmax(np.abs(W["off"][PRE:] - O["dy"]), 0)*100, b/a, np.max(np.abs(O["u"]), 0), np.max(np.abs(np.diff(O["u"][::2], axis=0)), 0)*350])
out = {}
for w in (.03, .10):
  for ms in (0, 200):
    for k in ("now", "new", "half"): SH = []; out["%s_%.2f_%d" % (k, w, ms)] = score(run2(W, pose(law(k)), LAW=LH, var={"delay": ms/1000, "play": w/W["w"]}))
np.savez("../weave/hf_%s_%s.npz" % (kind, r), v=W["v"][PRE:].mean(0), **out); print(r, kind, N)
