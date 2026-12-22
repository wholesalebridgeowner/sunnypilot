"""Speed range of the soft push-back and the motion-sensor module: 99fe323-like (neither), 59f3892 (both from 40-45 mph),
candidate (both from 55-65 mph). Same controller model as nextgen11.fade_ctrl(old, .7, .7, .2, .5) = 59f3892."""
import sys, numpy as np
import nextgen11 as N11, nextgen6 as N6, nextgen5 as NG5, loop, nextgen10 as N10
from nextgen import *
S = N11.S
ARMS = [("59f3892 (now, 40-45 mph)", (18.0, 20.0)), ("99fe323-like (neither)", (1000.0, 1001.0)), ("candidate (55-65 mph)", (24.6, 29.0))]
def run_arm(W, blend):
  saved = (old.BLEND_V, S.BLEND_V); old.BLEND_V = blend; S.BLEND_V = blend
  try: return loop.run(W, N11.pose(N11.fade_ctrl(old, .7, .7, .2, .5)))
  finally: old.BLEND_V, S.BLEND_V = saved
if __name__ == "__main__":
  key = sys.argv[1]; routes, lo, hi, pf, bends = {"t62": (("0000045d", "0000045f", "0000046b"), 62, 86, "plant_62_now.npz", False),
    "t45": (("00000458", "0000045d", "0000045f"), 45, 62, "plant_45_now.npz", False), "tb45": (("00000458", "0000045d", "0000045f"), 40, 62, "plant_45_now.npz", True),
    "h46d": (("0000046d",), 62, 86, "plant_62_now.npz", False), "h462_45": (("00000462",), 45, 62, "plant_45_now.npz", False),
    "tb": (("0000045d", "0000045f", "0000046b"), 55, 86, "plant_62_now.npz", True)}[key]
  z = np.load(pf); W = N6.prep_laf(routes, lo, hi, (z["p"], float(z["w"])), bends=bends); N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None)))
  n = np.asarray(W["res"]).shape[1]; print("\n## %s: %d windows" % (key, n), flush=True); base = None
  for nm, blend in ARMS:
    O = run_arm(W, blend); r = score_all(W, O); s = N10.per_slow(W, O); j = N10.per_jit(O); x = N10.per_exit(W, O) if bends else None
    if base is None: base = (s, j, x)
    line = "%-26s slow %5.2f (better than now %2d/%d) | quick %.2f fast %.2f | jitter %5.2f (higher %2d/%d) | lane %.2f" % (nm, r["slow"], int(np.sum(s < base[0] - 1e-9)), n, r["quick"], r["fast"], float(np.median(j)), int(np.sum(j > base[1] + 1e-9)), n, r.get("lane", np.nan))
    if bends:
      b = NG5.bend_score(W, O); ok = np.isfinite(x) & np.isfinite(base[2])
      line += " | bends %s | exit peak %.1f (larger %d/%d)" % (" ".join("%s %.1f" % (k, v) for k, v in b.items() if isinstance(v, (float, np.floating)))[:90], np.nanmedian(x), int(np.sum(x[ok] > base[2][ok] + 1e-9)), int(ok.sum()))
    print(line, flush=True)
