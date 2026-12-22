"""Stiffness reset check (PR #65, 12/22): the steering's wheel-angle turn estimate (vehicle model) scaled by kv against the truck's real
turning; the motion-sensor part stays true. kv < 1 = the model under-reads the turn (learned stiffness reset below the truck's).
Controller = the truck now (59f3892: K0 0.7, pose feedback, bend extra). Tuning sets only."""
import sys, numpy as np
import nextgen6 as N6, nextgen5 as NG5, loop
import nextgen10 as N10, nextgen11 as N11
from nextgen import *
def scaled(kv):
  c = N11.fade_ctrl(old, .7, .7, .2, .5)
  def w(st, des, act, g, rg, v, I, frz, k): return c(st, des, kv*act, g, rg, v, I, frz, k)
  return w
KV = (1.00, 0.97, 0.95, 0.93, 0.90, 1.05)
if __name__ == "__main__":
  key = sys.argv[1]; routes, lo, hi, pf, bends = {"t62": (("0000045d", "0000045f", "0000046b"), 62, 86, "plant_62_now.npz", False),
    "t45": (("00000458", "0000045d", "0000045f"), 45, 62, "plant_45_now.npz", False), "tb": (("0000045d", "0000045f", "0000046b"), 55, 86, "plant_62_now.npz", True)}[key]
  z = np.load(pf); W = N6.prep_laf(routes, lo, hi, (z["p"], float(z["w"])), bends=bends); N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None)))
  n = np.asarray(W["res"]).shape[1]; print("\n## %s: %d windows" % (key, n), flush=True); base = None
  for kv in KV:
    O = loop.run(W, pose(scaled(kv))); r = score_all(W, O); s = N10.per_slow(W, O); j = N10.per_jit(O); x = N10.per_exit(W, O) if bends else None
    if base is None: base = (s, j, x)
    line = "model/true %.2f  slow %5.2f (worse %2d/%d) | quick %.2f fast %.2f | jitter %5.2f (higher %2d/%d)" % (kv, r["slow"], int(np.sum(s > base[0] + 1e-9)), n, r["quick"], r["fast"], float(np.median(j)), int(np.sum(j > base[1] + 1e-9)), n)
    if bends:
      b = NG5.bend_score(W, O); line += " | entry %+5.1f exit %+5.1f | exit peak %5.1f" % (b["entry"], b["exit"], np.nanmedian(x))
    print(line, flush=True)
