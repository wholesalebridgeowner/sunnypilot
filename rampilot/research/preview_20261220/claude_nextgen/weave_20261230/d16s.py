"""Blend, lane-change and release checks of the build in the closed loop. r kind test.
cross: the 55-65 mph blend swept up and down again and again (1 and 2.5 m/s2), against the build held at 55 and at 65 mph, same delays.
lc: a 3.7 m lane change in 6 s added to the plan (peak jerk .68); the motion sensor hands back during it as on the truck.  rel: let go 0.5 m off centre."""
import sys, inspect; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv, wv2
from wv2 import *
from shipmid import Law
r, kind, test = ARG; held = r not in TUNE; W, info = pickle.load(open("../weave/W_whole_%s_%s.pkl" % (r, kind), "rb")); N6.set_gain(W["gain"]); LH = laws(only=HELD) if held else dict(LAW); G = wv.old.PoseFeedback.update.__globals__; PF0 = wv.old.PoseFeedback; n, N = W["res"].shape; CUR = {"b": 0., "lc": False}
src = inspect.getsource(run2).replace("def run2(", "def run3(PL, PH, PY, y0, W, ctrl, ").replace("def run3(PL, PH, PY, y0, W, ctrl, W, ctrl,", "def run3(PL, PH, PY, y0, W, ctrl,").replace("t = PRE + k; a, h, y = buf.pop(0);", "t = PRE + k; a, h, y = buf.pop(0); j_ = max(k - lag, 0); a = a - PL[j_]; h = h - PH[j_]; y = y - PY[j_];").replace("des = W[\"des\"][t] +", "des = W[\"des\"][t] + PL[k] +").replace("dh, dy = zero.copy(), zero.copy(); buf = [(zero, zero, zero)]*lag", "dh, dy = zero.copy(), zero.copy() + y0; buf = [(zero, zero, zero + y0)]*lag"); assert "PL[k]" in src and "+ y0" in src and "PL[j_]" in src; exec(src)
SPD = {"v": None}
def law(mode):
  def c(st, des, act, g, rg, v, I, frz, k):
    L = st.setdefault("L", Law(len(v), mode)); vv = v if SPD["v"] is None else np.full_like(v, SPD["v"][k])
    if SPD["v"] is not None and mode == "new":
      sh0 = [L.m[q].update(True, vv[q], des[q], act[q]) for q in range(len(v))]; m0 = L.m; L.m = [types.SimpleNamespace(update=lambda *a, x=x: x) for x in sh0]; m, push, kp = L(v, des, act, g, CUR["lc"]); L.m = m0
    else: m, push, kp = L(v, des, act, g, CUR["lc"])
    lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; e = des - m; q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q
    bd = ss(ss(q, des), des - rg); spd = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1); f = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - K["BEND_START"], 0)*NGM.GAIN*spd, K["EXTRA_MAX"])
    err = e*(1 + lsf/v**2)*push; I = np.where(frz, I, I + err*.3*DT); return (kp*err + I + des - rg + f)/2. + np.clip(e/.3, -1, 1)*.05, I
  return c
import types
def score(O, PY=None):
  q = O["ay"]; d = O["dy"] - (PY[:, None] if PY is not None else 0.); m = met(W, O); return np.array([m["quick"], m["jit"], np.abs(d).max(0)*100, brms(q[-900:], .25, .9, 0), np.max(np.abs(O["u"]), 0), 100*brms(O["u"]*2, .75, 3.)])
R = {}; Z = np.zeros(n)
if test == "cross":
  def prof(acc): up = 4.4/acc; c = np.r_[np.linspace(0, 1, int(up*100)), np.ones(150), np.linspace(1, 0, int(up*100)), np.zeros(150)]; return np.resize(c, n)
  P = {"55": np.full(n, 24.), "65": np.full(n, 29.5), "x1": 24.6 + 4.4*prof(1.), "x2.5": 24.6 + 4.4*prof(2.5)}
  def c(b):
    L_ = law("new")
    def g(st, *a): SPD["v"] = b; return L_(st, *a)
    return g
  for ms in (0, 200, 300):
    for k, b in P.items(): O = run3(Z, Z, Z, 0., W, pose(c(b)), LAW=LH, var={"delay": ms/1000} if ms else None); R["%s_%d" % (k, ms)] = score(O)
else:
  PL = Z.copy(); y0 = 0.
  if test == "lc": T_ = 600; PL[300:900] = 3.7*2*np.pi/36*np.sin(2*np.pi*np.arange(600)/600)
  else: y0 = .5
  PH = -np.cumsum(PL)*DT; PY = np.cumsum(PH)*DT
  for sgn in (1, -1):
    for ms in (0, 200):
      for k, md in (("today", "now"), ("build", "new")):
        base = pose(law(md))
        def g(st, *a): CUR["lc"] = test == "lc" and 300 <= a[-1] < 900; return base(st, *a)
        ref = run3(Z, Z, Z, 0., W, g, LAW=LH, var={"delay": ms/1000} if ms else None) if test == "rel" else None; O = run3(sgn*PL, sgn*PH, sgn*PY, sgn*y0, W, g, LAW=LH, var={"delay": ms/1000} if ms else None)
        if test == "lc": d = (O["dy"] - sgn*PY[:, None])*100; a_ = O["ay"]; J = np.diff(np.apply_along_axis(lambda q: np.convolve(q, np.ones(15)/15, "same"), 0, a_), axis=0)*100; x = np.array([np.abs(d[300:900]).max(0), np.abs(d[900:1400]).max(0), np.abs(J[320:900]).max(0), np.abs(O["u"][300:900]).max(0)])
        else: d = (O["dy"] - ref["dy"])*100*sgn; x = np.array([-np.minimum(d, 0).min(0), np.abs(d[800:1200]).max(0), np.abs(d[1700:]).max(0), np.abs(O["u"][:800]).max(0)])
        R["%s_%d_%d" % (k, ms, sgn)] = x
np.savez("../weave/ds_%s_%s_%s.npz" % (test, kind, r), v=W["v"][PRE:].mean(0), info=np.array(info), **R); print(r, kind, test, N)
