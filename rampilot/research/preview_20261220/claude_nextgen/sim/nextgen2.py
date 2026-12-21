"""Frequency-split push-back and ablations of 4fd26a0's three softenings (gyro quick part, 0.78 share, soft P)."""
import sys, numpy as np
from nextgen import *
def split_ctrl(mod, fc=.2, kp_slow=1., ki=.3, share_fast=True, soft_fast=True, gyro=True, fc_order=1):
  """4fd26a0 measurement (gyro quick part) with the error split at fc: the slow part gets the full Dec 7 push back
  (kp_slow, integral ki on the whole error), only the quick part gets the 0.78 share and the soft scaling."""
  def c(st, des, act, g, rg, v, I, frz, k):
    n = len(v)
    if "pf" not in st: st["pf"] = [mod.PoseFeedback() for _ in range(n)]
    P = st["pf"]
    if gyro:
      shift = np.array([P[j].update(True, float(v[j]), float(act[j]/v[j]**2), float(g[j]/v[j]), True, False) for j in range(n)]); m = act + shift*v**2
    else: m = act
    share = np.array([mod.push_share(float(x)) for x in v]); lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2
    e = des - m; a = DT/(1/(2*np.pi*fc) + DT)
    s1 = st.get("s1", e.copy()); s1 = s1 + a*(e - s1); st["s1"] = s1; es = s1
    if fc_order == 2: s2 = st.get("s2", e.copy()); s2 = s2 + a*(s1 - s2); st["s2"] = s2; es = s2
    ef = e - es
    q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q; bd = ss(ss(q, des), des - rg); spd = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1)
    ff = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - K["BEND_START"], 0)*GAIN*spd, K["EXTRA_MAX"])
    L = 1 + lsf/v**2; kf = (share if share_fast else 1.)*(PS(e, v) if soft_fast else 1.)
    I = np.where(frz, I, I + e*L*ki*DT)
    return (kp_slow*es*L + kf*ef*L + I + des - rg + ff)/2. + np.clip(e/.3, -1, 1)*.05, I
  return c
VAR2 = [
  ("Dec 7 (8c0f838)", lambda: dec7_ctrl()),
  ("4fd26a0 (truck now)", lambda: pose(pose_ctrl(old))),
  ("4fd26a0, soft P off", lambda: pose(pose_ctrl(old, soft_on=False))),
  ("4fd26a0, share 1.0 (P and I)", lambda: pose(pose_ctrl(old, p_share=1.0, i_share=1.0))),
  ("4fd26a0, soft off + share 1.0 (gyro only)", lambda: pose(pose_ctrl(old, soft_on=False, p_share=1.0, i_share=1.0))),
  ("split 0.10 Hz", lambda: pose(split_ctrl(old, fc=.10))),
  ("split 0.15 Hz", lambda: pose(split_ctrl(old, fc=.15))),
  ("split 0.20 Hz", lambda: pose(split_ctrl(old, fc=.20))),
  ("split 0.25 Hz", lambda: pose(split_ctrl(old, fc=.25))),
  ("split 0.15 Hz 2nd order", lambda: pose(split_ctrl(old, fc=.15, fc_order=2))),
  ("split 0.15 Hz, ki 0.5", lambda: pose(split_ctrl(old, fc=.15, ki=.5))),
  ("split 0.15 Hz, slow x1.3", lambda: pose(split_ctrl(old, fc=.15, kp_slow=1.3))),
  ("4fd26a0, ki 0.6", lambda: pose(pose_ctrl(old, i_share=2.0))),
  ("4fd26a0, ki 0.9", lambda: pose(pose_ctrl(old, i_share=3.0))),
]
if __name__ == "__main__":
  bands = {"dec7": ("Dec 7 truck, Dec 7 roads, 62-86 mph", ("00000433",), 62, 86, "plant_62_dec7.npz"),
           "now": ("winter truck, 12/17-12/18 roads, 62-86 mph", ("0000045d", "0000045f", "00000462"), 62, 86, "plant_62_now.npz"),
           "mid": ("winter truck, 45-62 mph", ("00000458", "0000045d", "0000045f", "00000462"), 45, 62, "plant_45_now.npz")}
  for key in sys.argv[1:] or list(bands):
    nm, routes, lo, hi, pf = bands[key]; z = np.load(pf)
    W = CT.prep(routes, lo, hi, (z["p"], float(z["w"])), N=3000, straight=.6)
    print("\n## %s: %d windows of 30 s" % (nm, W["res"].shape[1]), flush=True)
    for vn, mk in VAR2: show(vn, score_all(W, loop.run(W, mk())))
