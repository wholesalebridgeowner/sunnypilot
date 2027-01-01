"""Codex #242: 450 and 650 ms with play .03/.06/.10 (r kind=quick45-w03). lim = largest change of side acceleration against the recorded drive (m/s2), time it passes .75.
The shipped files in the closed loop on every eligible 25 s stretch at 45-62 mph: 2346cfd, the build, and the 12/16-12/18 steering. r kind delays(ms).
Also: how well 'old' reproduces a drive that was steered by it (458), and the peak command step per 20 ms."""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv, wv2
from wv2 import *
from shipmid import Law
r, kind = ARG[:2]; W, info = pickle.load(open("../weave/W_whole_%s_%s.pkl" % (r, kind), "rb")); N6.set_gain(W["gain"]); LH = dict(LAW) if r in TUNE else laws(only=HELD); N = W["res"].shape[1]
def law(mode):
  def c(st, des, act, g, rg, v, I, frz, k):
    L = st.setdefault("L", Law(len(v), mode)); m, push, kp = L(v, des, act, g); lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; e = des - m; q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q
    bd = ss(ss(q, des), des - rg); spd = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1); f = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - K["BEND_START"], 0)*NGM.GAIN*spd, K["EXTRA_MAX"])
    err = e*(1 + lsf/v**2)*push; I = np.where(frz, I, I + err*.3*DT); SH.append(L.sh.copy()); return (kp*err + I + des - rg + f)/2. + np.clip(e/.3, -1, 1)*.05, I
  return c
def score(O):
  m = met(W, O); q = O["ay"]; a, b = brms(q[:1000], .25, .9, 0), brms(q[-1000:], .25, .9, 0)
  return np.array([m["slow"], brms(q, .06, .24), m["quick"], m["jit"], m["wheel"], m["worst"], np.nanmax(np.abs(W["off"][PRE:] - O["dy"]), 0)*100, b/a, np.max(np.abs(O["u"]), 0), np.max(np.abs(np.diff(O["u"][::2], axis=0)), 0)*350])
out = {}
for w in (.03, .06, .10):
  for ms in (0, 200):
    for k in ("now", "new") + (("old",) if r in ("458", "462") else ()):
      SH = []; O = run2(W, pose(law(k)), LAW=LH, var={"delay": ms/1000, "play": w/W["w"]}); m = met(W, O); n_ = len(O["ay"]); d = np.abs(O["ay"] - W["ays"][PRE:PRE + n_]); hit = d > .75
      q = O["ay"]; thirds = [brms(q[j*(n_//3):(j + 1)*(n_//3)], .25, .9, 0) for j in range(3)]
      out["%s_%.2f_%d" % (k, w, ms)] = np.array([m["quick"], m["jit"], d.max(0), np.where(hit.any(0), hit.argmax(0)*DT, np.nan), np.max(np.abs(O["u"]), 0), *thirds, m["slow"]])
np.savez("../weave/lag_%s.npz" % r, v=W["v"][PRE:].mean(0), rec=100*brms(W["ays"][PRE:], .25, .7), dt=DT, **out); print(r, N)
