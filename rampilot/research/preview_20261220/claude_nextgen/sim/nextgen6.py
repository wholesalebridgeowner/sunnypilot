"""Re-run with the truck's own learned torque factor: the controller's output is turned into torque with the factor the
drive learned (not the fixed 2.0), and the bend extra follows it (2/factor - 1, never below 0)."""
import sys, numpy as np, importlib
import nextgen as NG, nextgen3 as NG3, nextgen4 as NG4, nextgen5 as NG5, gfx, ctl as CT, loop
from nextgen import *
from nextgen4 import ma2
from base import D
def prep_laf(routes, lo, hi, plant, N=3000, straight=.6, bends=False):
  F = []; w0 = loop.windows
  def capture(d, *a, **k):
    out = (NG5.bend_windows if bends else w0)(d, *a, **k); laf = d.g("laf"); F.extend(np.nanmedian(laf[i:i+a[5] if len(a) > 5 else i+N]) for i in out); return out
  loop.windows = capture
  try: W = CT.prep(routes, lo, hi, plant, N=N, straight=straight)
  finally: loop.windows = w0
  W["laf"] = np.array(F); return W
def scaled(mk, laf):
  c0 = mk(); s = 2.0/laf
  def c(st, des, act, g, rg, v, I, frz, k):
    u, I = c0(st, des, act, g, rg, v, I, frz, k); return u*s, I
  return c
def set_gain(g):
  for m in (CT, NG, NG3, NG4, NG5, gfx):
    if hasattr(m, "GAIN"): m.GAIN = g
VAR6 = [("Dec 7 (8c0f838)", lambda: dec7_ctrl()), ("48cb508 (Dec 18)", lambda: gen()), ("4fd26a0 (truck now)", lambda: pose(pose_ctrl(old))),
        ("v4 (7aefb8a22)", lambda: pose(pose_ctrl(v4m, v4=True))), ("StarPilot Ram shaping", lambda: star_ctrl()),
        ("4fd26a0 with push share 1.0", lambda: pose(pose_ctrl(old, p_share=1.0, i_share=1.0))),
        ("candidate A: closing, rate x 0.5 s", lambda: pose(ma2(old))),
        ("candidate B: closing, rate 0.3 s + in-flight", lambda: pose(ma2(old, T=.3, src="both")))]
if __name__ == "__main__":
  key = sys.argv[1]
  sets = {"dec7": (("00000433",), 62, 86, "plant_62_dec7.npz", False), "now": (("0000045d", "0000045f", "00000462"), 62, 86, "plant_62_now.npz", False),
          "mid": (("00000458", "0000045d", "0000045f", "00000462"), 45, 62, "plant_45_now.npz", False), "s46b": (("0000046b",), 62, 86, "plant_62_now.npz", False),
          "b_now": (("0000045d", "0000045f", "00000462", "0000046b"), 55, 86, "plant_62_now.npz", True)}
  routes, lo, hi, pf, bends = sets[key]; z = np.load(pf)
  W = prep_laf(routes, lo, hi, (z["p"], float(z["w"])), bends=bends); laf = W["laf"]
  set_gain(float(np.clip(2.0/np.median(laf) - 1.0, 0.0, None)))
  print("\n## %s: %d windows of 30 s, learned factor median %.2f (%.2f-%.2f), bend extra gain %.3f" % (key, len(laf), np.median(laf), laf.min(), laf.max(), CT.GAIN), flush=True)
  if not bends: show("recorded", score_all(W, recorded(W)))
  for vn, mk in VAR6:
    O = loop.run(W, scaled(mk, laf))
    if bends:
      r = NG5.bend_score(W, O); print("%-44s entry %+6.1f sustain %+6.1f exit %+6.1f cm in | peak out at exit %5.1f | lane rms %5.1f | quick %.2f fast %.2f pushes %4.1f held %.2f" % (vn, r["entry"], r["sustain"], r["exit"], r["peak_out"], r["lane_rms"], r["quick"], r["fast"], r["push"], r["held"]), flush=True)
    else: show(vn, score_all(W, O))
