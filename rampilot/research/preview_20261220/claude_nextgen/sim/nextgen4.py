"""Refine 'soft push-back only while the truck is already closing the error', then stress it on changed truck models."""
import sys, numpy as np
from nextgen import *
from nextgen3 import ma_ctrl
def ma2(mod, T=.5, rate_fc=2., gate_tau=0., src="rate", fth=.3, kd=0., ifc=(.36, .20, 1.8)):
  """As ma_ctrl (src rate/ifc/both), with the measured rate filtered at rate_fc and the closing share smoothed over gate_tau."""
  def c(st, des, act, g, rg, v, I, frz, k):
    n = len(v)
    if "pf" not in st: st["pf"] = [mod.PoseFeedback() for _ in range(n)]
    P = st["pf"]; shift = np.array([P[j].update(True, float(v[j]), float(act[j]/v[j]**2), float(g[j]/v[j]), True, False) for j in range(n)])
    share = np.array([mod.push_share(float(x)) for x in v]); m = act + shift*v**2; lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2
    mp = st.get("mp", m); r = st.get("r", np.zeros(n)); r = r + DT/(1/(2*np.pi*rate_fc) + DT)*((m - mp)/DT - r); st["mp"], st["r"] = m, r
    e = des - m; L = 1 + lsf/v**2
    fl = inflight(st, n, *ifc) if src in ("ifc", "both") else 0.
    coming = (r*T if src in ("rate", "both") else 0.) + fl
    f = np.clip(np.where(np.abs(e) > 1e-4, coming/np.where(np.abs(e) > 1e-4, e, 1.), 0.), 0., 1.)
    if gate_tau > 0: fs = st.get("fs", f); fs = fs + DT/(gate_tau + DT)*(f - fs); st["fs"] = fs; f = fs
    pk = 1 - (1 - PS(e, v))*f
    q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q; bd = ss(ss(q, des), des - rg); spd = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1)
    ff = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - K["BEND_START"], 0)*GAIN*spd, K["EXTRA_MAX"])
    I = np.where(frz, I, I + e*L*share*.3*DT)
    u = (pk*e*L*share + I + des - rg + ff - kd*r)/2. + np.clip(e/fth, -1, 1)*.05
    if src in ("ifc", "both"): remember(st, np.clip(u, -1, 1))
    return u, I
  return c
REF = [("Dec 7 (8c0f838)", lambda: dec7_ctrl()), ("48cb508", lambda: gen()), ("4fd26a0 (truck now)", lambda: pose(pose_ctrl(old))), ("v4 (7aefb8a22)", lambda: pose(pose_ctrl(v4m, v4=True)))]
VAR4 = REF + [
  ("closing: rate 0.5 s (A)", lambda: pose(ma2(old))),
  ("A, gate smoothed 0.3 s", lambda: pose(ma2(old, gate_tau=.3))),
  ("A, rate filter 1 Hz", lambda: pose(ma2(old, rate_fc=1.))),
  ("A, rate filter 1 Hz, gate 0.3 s", lambda: pose(ma2(old, rate_fc=1., gate_tau=.3))),
  ("closing: rate 0.3 s + in-flight", lambda: pose(ma2(old, T=.3, src="both"))),
  ("closing: rate 0.3 s + in-flight, gate 0.3 s", lambda: pose(ma2(old, T=.3, src="both", gate_tau=.3))),
  ("A + friction over 0.2", lambda: pose(ma2(old, fth=.2))),
  ("A, gate 0.3 s + damping 0.05", lambda: pose(ma2(old, gate_tau=.3, kd=.05))),
]
def pl(z, K_=1., d=0, s=1., F=1., B_=1.): p = z["p"].copy(); p[0] *= K_; p[1] += d; p[2] *= s; p[3] *= F; p[4] *= B_; return p, float(z["w"])
if __name__ == "__main__":
  bands = {"dec7": ("Dec 7 truck, Dec 7 roads, 62-86 mph", ("00000433",), 62, 86, "plant_62_dec7.npz"),
           "now": ("winter truck, 12/17-12/18 roads, 62-86 mph", ("0000045d", "0000045f", "00000462"), 62, 86, "plant_62_now.npz"),
           "mid": ("winter truck, 45-62 mph", ("00000458", "0000045d", "0000045f", "00000462"), 45, 62, "plant_45_now.npz")}
  if sys.argv[1] == "robust":
    pick = [VAR4[0], VAR4[2], VAR4[3], VAR4[int(sys.argv[2])], VAR4[int(sys.argv[3])]]
    for nm, a in (("stickier 40%", dict(F=1.4)), ("looser 40%", dict(F=.6)), ("0.1 s slower", dict(d=10)), ("20% stronger", dict(K_=1.2)), ("20% weaker", dict(K_=.8)), ("wheel play x2", "w")):
      for key in ("now", "mid"):
        bn, routes, lo, hi, pf = bands[key]; z = np.load(pf)
        pp = (z["p"].copy(), float(z["w"])*2) if a == "w" else pl(z, **a)
        W = CT.prep(routes, lo, hi, pp, N=3000, straight=.6); print("\n## %s, %s" % (nm, bn), flush=True)
        for vn, mk in pick: show(vn, score_all(W, loop.run(W, mk())))
  else:
    for key in sys.argv[1:]:
      nm, routes, lo, hi, pf = bands[key]; z = np.load(pf)
      W = CT.prep(routes, lo, hi, (z["p"], float(z["w"])), N=3000, straight=.6)
      print("\n## %s: %d windows of 30 s" % (nm, W["res"].shape[1]), flush=True)
      for vn, mk in VAR4: show(vn, score_all(W, loop.run(W, mk())))
