"""Like nextgen13, plus arm D: motion-sensor reading on from 40-45 mph as now, but stock push back (no 0.78 share,
no soft push-back) below 55 mph, both fading in by 65 mph."""
import sys, numpy as np
import nextgen13 as N13, nextgen11 as N11, nextgen6 as N6, nextgen5 as NG5, loop, nextgen10 as N10
from nextgen import *
S = N11.S
def run_d(W):
  saved = (old.BLEND_V, S.BLEND_V, old.push_share)
  S.BLEND_V = (24.6, 29.0)
  def ps(v):
    sp = min(max((float(v) - 24.6)/(29.0 - 24.6), 0.0), 1.0); return 1.0 - sp*(1.0 - old.PUSH_SHARE)
  old.push_share = ps
  try: return loop.run(W, N11.pose(N11.fade_ctrl(old, .7, .7, .2, .5)))
  finally: old.BLEND_V, S.BLEND_V, old.push_share = saved
if __name__ == "__main__":
  key = sys.argv[1]; routes, lo, hi, pf, bends = {"t45": (("00000458", "0000045d", "0000045f"), 45, 62, "plant_45_now.npz", False),
    "tb45": (("00000458", "0000045d", "0000045f"), 40, 62, "plant_45_now.npz", True), "h462_45": (("00000462",), 45, 62, "plant_45_now.npz", False)}[key]
  z = np.load(pf); W = N6.prep_laf(routes, lo, hi, (z["p"], float(z["w"])), bends=bends); N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None)))
  n = np.asarray(W["res"]).shape[1]; print("\n## %s: %d windows" % (key, n), flush=True)
  base = N13.run_arm(W, (18.0, 20.0)); bs = N10.per_slow(W, base); bj = N10.per_jit(base)
  O = run_d(W); r = score_all(W, O); s = N10.per_slow(W, O); j = N10.per_jit(O)
  line = "%-26s slow %5.2f (better than now %2d/%d) | quick %.2f fast %.2f | jitter %5.2f (higher %2d/%d) | lane %.2f" % ("D: sensor 40-45, push 55-65", r["slow"], int(np.sum(s < bs - 1e-9)), n, r["quick"], r["fast"], float(np.median(j)), int(np.sum(j > bj + 1e-9)), n, r.get("lane", np.nan))
  if bends:
    b = NG5.bend_score(W, O); line += " | bends " + " ".join("%s %.1f" % (k, v) for k, v in b.items() if isinstance(v, (float, np.floating)))[:90]
  print(line, flush=True)
