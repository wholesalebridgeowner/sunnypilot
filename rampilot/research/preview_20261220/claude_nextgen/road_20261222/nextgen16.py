"""Ablations on identical inputs (ChatGPT review 7959650746, item 2): which of the three speed-scheduled pieces moves the
45-62 mph result. Each piece is either from 40-45 mph (as 59f3892) or from 55-65 mph. Per-window detail for the sets
where 0846846 is not identical (item 3)."""
import sys, numpy as np
import nextgen11 as N11, nextgen6 as N6, nextgen5 as NG5, loop, nextgen10 as N10
from nextgen import *
S = N11.S
LOW, MID = (18.0, 20.0), (24.6, 29.0)
def run(W, k0_v, share_v, pose_v):
  saved = (old.BLEND_V, S.BLEND_V, old.push_share)
  S.BLEND_V = k0_v; old.BLEND_V = pose_v
  def ps(v):
    sp = min(max((float(v) - share_v[0])/(share_v[1] - share_v[0]), 0.0), 1.0); return 1.0 - sp*(1.0 - old.PUSH_SHARE)
  old.push_share = ps
  try: return loop.run(W, N11.pose(N11.fade_ctrl(old, .7, .7, .2, .5)))
  finally: old.BLEND_V, S.BLEND_V, old.push_share = saved
ARMS = [("59f3892", LOW, LOW, LOW), ("only K0 to 55-65", MID, LOW, LOW), ("only share to 55-65", LOW, MID, LOW), ("only sensor to 55-65", LOW, LOW, MID),
        ("K0+share = 0846846", MID, MID, LOW), ("all three", MID, MID, MID)]
if __name__ == "__main__":
  import os; key = sys.argv[1]; detail = os.environ.get("DETAIL") == "1"
  routes, lo, hi, pf, bends = {"t45": (("00000458", "0000045d", "0000045f"), 45, 62, "plant_45_now.npz", False),
    "h462_45": (("00000462",), 45, 62, "plant_45_now.npz", False), "tb45": (("00000458", "0000045d", "0000045f"), 40, 62, "plant_45_now.npz", True),
    "t62": (("0000045d", "0000045f", "0000046b"), 62, 86, "plant_62_now.npz", False), "hb": (("0000046d", "00000462"), 55, 86, "plant_62_now.npz", True),
    "tb": (("0000045d", "0000045f", "0000046b"), 55, 86, "plant_62_now.npz", True)}[key]
  z = np.load(pf); W = N6.prep_laf(routes, lo, hi, (z["p"], float(z["w"])), bends=bends); N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None)))
  n = np.asarray(W["res"]).shape[1]; print("\n## %s: %d windows" % (key, n), flush=True)
  V = np.asarray(W["v"])[PRE:] * 2.23694 if "v" in W else None
  arms = ARMS if not detail else [ARMS[0], ARMS[4]]
  base = None; keep = {}
  for nm, a, b, c in arms:
    O = run(W, a, b, c); r = score_all(W, O); s = N10.per_slow(W, O); j = N10.per_jit(O); x = N10.per_exit(W, O) if bends else None
    if base is None: base = (s, j, x)
    keep[nm] = (s, j, x)
    line = "%-22s slow %5.2f (better %2d/%d, worse %2d) | quick %.2f fast %.2f | jitter %5.2f (higher %2d/%d)" % (nm, r["slow"], int(np.sum(s < base[0] - 1e-9)), n, int(np.sum(s > base[0] + 1e-9)), r["quick"], r["fast"], float(np.median(j)), int(np.sum(j > base[1] + 1e-9)), n)
    if bends:
      b_ = NG5.bend_score(W, O); ok = np.isfinite(x) & np.isfinite(base[2])
      line += " | entry %.1f exit %.1f | exit peak %.1f (larger %d/%d)" % (b_["entry"], b_["exit"], np.nanmedian(x), int(np.sum(x[ok] > base[2][ok] + 1e-9)), int(ok.sum()))
    print(line, flush=True)
  if detail and V is not None:
    s0, j0, x0 = keep[arms[0][0]]; s1, j1, x1 = keep[arms[1][0]]
    print("window | mph min/median/max | slow 59f->0846 | jitter 59f->0846" + (" | exit peak" if bends else ""))
    for w in range(n):
      vv = V[:, w]; vv = vv[np.isfinite(vv)]
      line = "%3d | %4.1f/%4.1f/%4.1f | %5.2f -> %5.2f | %5.2f -> %5.2f" % (w, vv.min(), np.median(vv), vv.max(), s0[w], s1[w], j0[w], j1[w])
      if bends: line += " | %5.1f -> %5.1f" % (x0[w], x1[w])
      print(line)
