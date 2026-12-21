"""Bends with the bend extra sized as on the truck (fixed factor 2.0, extra gain 2/learned - 1), no output rescaling."""
import sys, numpy as np
import nextgen6 as N6, nextgen5 as NG5, loop, ctl as CT
from nextgen import *
if __name__ == "__main__":
  key = sys.argv[1]
  sets = {"b_dec7": (("00000433",), 45, 86, "plant_62_dec7.npz"), "b_1718": (("0000045d", "0000045f", "00000462"), 55, 86, "plant_62_now.npz"),
          "b_46b": (("0000046b",), 55, 86, "plant_62_now.npz"), "b_mid": (("00000458", "0000045d", "0000045f", "00000462", "0000046b"), 40, 62, "plant_45_now.npz")}
  routes, lo, hi, pf = sets[key]; z = np.load(pf)
  W = N6.prep_laf(routes, lo, hi, (z["p"], float(z["w"])), bends=True); laf = W["laf"]
  N6.set_gain(float(np.clip(2.0/np.median(laf) - 1.0, 0.0, None)))
  print("\n## %s: %d bend windows of 30 s, learned factor median %.2f, bend extra gain %.3f" % (key, len(laf), np.median(laf), CT.GAIN), flush=True)
  for vn, mk in N6.VAR6:
    r = NG5.bend_score(W, loop.run(W, mk()))
    print("%-44s entry %+6.1f sustain %+6.1f exit %+6.1f cm in | peak out at exit %5.1f | lane rms %5.1f | quick %.2f fast %.2f pushes %4.1f held %.2f" % (vn, r["entry"], r["sustain"], r["exit"], r["peak_out"], r["lane_rms"], r["quick"], r["fast"], r["push"], r["held"]), flush=True)
