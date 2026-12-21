"""Already-moving-aware push-back, rate damping, friction and the stiffness reset, around 4fd26a0's arithmetic."""
import sys, numpy as np
from nextgen import *
def ma_ctrl(mod, T=.5, src="rate", soft_on=True, kd=0., fric=.05, fth=.3, share_on=True, gainerr=1.0, ifc=(.36, .20, 1.8), full_slow_i=False):
  """4fd26a0 with: soft push-back applied only to the part of the error the truck is already closing (src='rate': measured
  rate x T; 'ifc': torque already sent and not yet felt; 'both'); kd: damping on the measured rate (s); fric: friction
  term size, fth its error scale; gainerr: wheel reading x this (stiffness reset); share_on: 0.78 share."""
  def c(st, des, act, g, rg, v, I, frz, k):
    n = len(v); act = act*gainerr
    if "pf" not in st: st["pf"] = [mod.PoseFeedback() for _ in range(n)]
    P = st["pf"]; shift = np.array([P[j].update(True, float(v[j]), float(act[j]/v[j]**2), float(g[j]/v[j]), True, False) for j in range(n)])
    share = np.array([mod.push_share(float(x)) for x in v]) if share_on else np.ones(n)
    m = act + shift*v**2; lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2
    mp = st.get("mp", m); r = st.get("r", np.zeros(n)); r = r + DT/(1/(2*np.pi*2.) + DT)*((m - mp)/DT - r); st["mp"], st["r"] = m, r
    e = des - m; L = 1 + lsf/v**2
    if src in ("ifc", "both"): fl = inflight(st, n, *ifc)
    coming = (r*T if src in ("rate", "both") else 0.) + (fl if src in ("ifc", "both") else 0.)
    f = np.clip(np.where(np.abs(e) > 1e-4, coming/np.where(np.abs(e) > 1e-4, e, 1.), 0.), 0., 1.)
    ps = PS(e, v) if soft_on else np.ones(n); pk = 1 - (1 - ps)*f if src else ps
    q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q; bd = ss(ss(q, des), des - rg); spd = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1)
    ff = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - K["BEND_START"], 0)*GAIN*spd, K["EXTRA_MAX"])
    I = np.where(frz, I, I + e*L*(1. if full_slow_i else share)*.3*DT)
    u = (pk*e*L*share + I + des - rg + ff - kd*r)/2. + np.clip(e/fth, -1, 1)*fric
    if src in ("ifc", "both"): remember(st, np.clip(u, -1, 1))
    return u, I
  return c
def dec7_gain(gainerr):
  base = dec7_ctrl()
  def c(st, des, act, g, rg, v, I, frz, k): return base(st, des, act*gainerr, g, rg, v, I, frz, k)
  return c
VAR3 = [
  ("Dec 7 (8c0f838)", lambda: dec7_ctrl()),
  ("4fd26a0 (truck now)", lambda: pose(pose_ctrl(old))),
  ("4fd26a0 re-expressed (check)", lambda: pose(ma_ctrl(old, src=None))),
  ("soft only while closing: rate x 0.5 s", lambda: pose(ma_ctrl(old, T=.5))),
  ("soft only while closing: rate x 1.0 s", lambda: pose(ma_ctrl(old, T=1.))),
  ("soft only while closing: in-flight", lambda: pose(ma_ctrl(old, src="ifc"))),
  ("soft only while closing: both, 0.5 s", lambda: pose(ma_ctrl(old, src="both"))),
  ("4fd26a0 + rate damping 0.05 s", lambda: pose(ma_ctrl(old, src=None, kd=.05))),
  ("4fd26a0 + rate damping 0.10 s", lambda: pose(ma_ctrl(old, src=None, kd=.10))),
  ("4fd26a0 + friction 0.08", lambda: pose(ma_ctrl(old, src=None, fric=.08))),
  ("4fd26a0 + friction 0.05 over 0.15", lambda: pose(ma_ctrl(old, src=None, fth=.15))),
  ("closing 0.5 s + damping 0.05", lambda: pose(ma_ctrl(old, T=.5, kd=.05))),
  ("closing 0.5 s, share off", lambda: pose(ma_ctrl(old, T=.5, share_on=False))),
  ("closing 0.5 s + full integral", lambda: pose(ma_ctrl(old, T=.5, full_slow_i=True))),
  ("Dec 7, wheel reading +8% (stiffness reset)", lambda: dec7_gain(1.08)),
  ("4fd26a0, wheel reading +8% (stiffness reset)", lambda: pose(ma_ctrl(old, src=None, gainerr=1.08))),
]
if __name__ == "__main__":
  bands = {"dec7": ("Dec 7 truck, Dec 7 roads, 62-86 mph", ("00000433",), 62, 86, "plant_62_dec7.npz"),
           "now": ("winter truck, 12/17-12/18 roads, 62-86 mph", ("0000045d", "0000045f", "00000462"), 62, 86, "plant_62_now.npz"),
           "mid": ("winter truck, 45-62 mph", ("00000458", "0000045d", "0000045f", "00000462"), 45, 62, "plant_45_now.npz")}
  for key in sys.argv[1:] or list(bands):
    nm, routes, lo, hi, pf = bands[key]; z = np.load(pf)
    W = CT.prep(routes, lo, hi, (z["p"], float(z["w"])), N=3000, straight=.6)
    print("\n## %s: %d windows of 30 s" % (nm, W["res"].shape[1]), flush=True)
    for vn, mk in VAR3: show(vn, score_all(W, loop.run(W, mk())))
