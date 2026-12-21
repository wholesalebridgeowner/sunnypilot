"""Candidate A on top of v4's speed fade, and with the motion-sensor quick part fading out in bends."""
import sys, numpy as np
import nextgen6 as N6, nextgen5 as NG5, loop, ctl as CT
from nextgen import *
from nextgen4 import ma2
def ma3(mod, v4=False, T=.5, bend_fade=None):
  def c(st, des, act, g, rg, v, I, frz, k):
    n = len(v)
    if "pf" not in st: st["pf"] = [mod.PoseFeedback() for _ in range(n)]
    P = st["pf"]; shift = np.array([P[j].update(True, float(v[j]), float(act[j]/v[j]**2), float(g[j]/v[j]), True, False) for j in range(n)])
    share = np.array([P[j].push_share for j in range(n)]) if v4 else np.array([mod.push_share(float(x)) for x in v])
    q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q
    wb = np.clip(1 - (np.abs(q) - bend_fade[0])/(bend_fade[1] - bend_fade[0]), 0, 1) if bend_fade else 1.
    m = act + wb*shift*v**2; lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2
    mp = st.get("mp", m); r = st.get("r", np.zeros(n)); r = r + DT/(1/(2*np.pi*2.) + DT)*((m - mp)/DT - r); st["mp"], st["r"] = m, r
    e = des - m; L = 1 + lsf/v**2
    f = np.clip(np.where(np.abs(e) > 1e-3, r*T/np.where(np.abs(e) > 1e-3, e, 1.), 0.), 0., 1.)
    ps = PS(e, v)
    if v4: ps = 1 - (1 - ps)*np.clip(share - 0, 0, 1)*0 + 0*ps if False else ps
    pk = 1 - (1 - ps)*f
    bd = ss(ss(q, des), des - rg); spd = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1)
    ff = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - K["BEND_START"], 0)*CT.GAIN*spd, K["EXTRA_MAX"])
    I = np.where(frz, I, I + e*L*share*.3*DT)
    return (pk*e*L*share + I + des - rg + ff)/2. + np.clip(e/.3, -1, 1)*.05, I
  return c
VAR8 = [("Dec 7 (8c0f838)", lambda: dec7_ctrl()), ("4fd26a0 (truck now)", lambda: pose(pose_ctrl(old))), ("v4 (7aefb8a22)", lambda: pose(pose_ctrl(v4m, v4=True))),
        ("A (re-expressed, check)", lambda: pose(ma3(old))), ("A on v4", lambda: pose(ma3(v4m, v4=True))),
        ("A, sensor part fades in bends 0.3-0.7", lambda: pose(ma3(old, bend_fade=(.3, .7)))), ("A on v4, fades in bends", lambda: pose(ma3(v4m, v4=True, bend_fade=(.3, .7))))]
if __name__ == "__main__":
  key = sys.argv[1]
  sets = {"dec7": (("00000433",), 62, 86, "plant_62_dec7.npz", False), "now": (("0000045d", "0000045f", "00000462"), 62, 86, "plant_62_now.npz", False),
          "mid": (("00000458", "0000045d", "0000045f", "00000462"), 45, 62, "plant_45_now.npz", False), "s46b": (("0000046b",), 62, 86, "plant_62_now.npz", False),
          "b_dec7": (("00000433",), 45, 86, "plant_62_dec7.npz", True), "b_1718": (("0000045d", "0000045f", "00000462"), 55, 86, "plant_62_now.npz", True),
          "b_46b": (("0000046b",), 55, 86, "plant_62_now.npz", True)}
  routes, lo, hi, pf, bends = sets[key]; z = np.load(pf)
  W = N6.prep_laf(routes, lo, hi, (z["p"], float(z["w"])), bends=bends); laf = W["laf"]; N6.set_gain(float(np.clip(2.0/np.median(laf) - 1.0, 0.0, None)))
  print("\n## %s: %d windows, learned factor %.2f, bend extra gain %.3f" % (key, len(laf), np.median(laf), CT.GAIN), flush=True)
  for vn, mk in VAR8:
    O = loop.run(W, mk())
    if bends:
      r = NG5.bend_score(W, O); print("%-40s entry %+6.1f sustain %+6.1f exit %+6.1f cm in | peak out at exit %5.1f | lane rms %5.1f | quick %.2f fast %.2f pushes %4.1f held %.2f" % (vn, r["entry"], r["sustain"], r["exit"], r["peak_out"], r["lane_rms"], r["quick"], r["fast"], r["push"], r["held"]), flush=True)
    else: show(vn, score_all(W, O))
