"""The actual 12/22 candidate code (research/claude-midspeed-65 working tree) against 59f3892 in the same closed-loop model."""
import sys, importlib.util, numpy as np
import nextgen11 as N11, nextgen6 as N6, nextgen5 as NG5, loop, nextgen10 as N10, repo_mods
from nextgen import *
MID = "C:/Users/MarkWerner/Projects/rampilot-midspeed/selfdrive/controls/lib/"
def load(alias, name):
  spec = importlib.util.spec_from_file_location(alias, MID + name + ".py"); m = importlib.util.module_from_spec(spec); sys.modules[alias] = m; spec.loader.exec_module(m); return m
pf_mid = load("pf_mid", "rampilot_pose_feedback"); soft_mid = load("soft_mid", "rampilot_soft_pushback")
assert pf_mid.BLEND_V == (18.0, 20.0) and pf_mid.PUSH_BLEND_V == soft_mid.BLEND_V == (24.6, 29.0) and soft_mid.K0 == 0.7
SOFT_NOW = N11.S
def run(W, mod, soft):
  N11.S = soft
  try: return loop.run(W, N11.pose(N11.fade_ctrl(mod, .7, .7, .2, .5)))
  finally: N11.S = SOFT_NOW
if __name__ == "__main__":
  key = sys.argv[1]; routes, lo, hi, pf, bends = {"t62": (("0000045d", "0000045f", "0000046b"), 62, 86, "plant_62_now.npz", False),
    "t45": (("00000458", "0000045d", "0000045f"), 45, 62, "plant_45_now.npz", False), "tb45": (("00000458", "0000045d", "0000045f"), 40, 62, "plant_45_now.npz", True),
    "h46d": (("0000046d",), 62, 86, "plant_62_now.npz", False), "h462_45": (("00000462",), 45, 62, "plant_45_now.npz", False),
    "tb": (("0000045d", "0000045f", "0000046b"), 55, 86, "plant_62_now.npz", True), "hb": (("0000046d", "00000462"), 55, 86, "plant_62_now.npz", True)}[key]
  z = np.load(pf); W = N6.prep_laf(routes, lo, hi, (z["p"], float(z["w"])), bends=bends); N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None)))
  n = np.asarray(W["res"]).shape[1]; print("\n## %s: %d windows" % (key, n), flush=True); base = None
  for nm, mod, soft in (("59f3892 (now)", old, SOFT_NOW), ("candidate code", pf_mid, soft_mid)):
    O = run(W, mod, soft); r = score_all(W, O); s = N10.per_slow(W, O); j = N10.per_jit(O); x = N10.per_exit(W, O) if bends else None
    if base is None: base = (s, j, x)
    line = "%-16s slow %5.2f (better %2d/%d) | quick %.2f fast %.2f | jitter %5.2f (higher %2d/%d) | lane %.2f" % (nm, r["slow"], int(np.sum(s < base[0] - 1e-9)), n, r["quick"], r["fast"], float(np.median(j)), int(np.sum(j > base[1] + 1e-9)), n, r.get("lane", np.nan))
    if bends:
      b = NG5.bend_score(W, O); ok = np.isfinite(x) & np.isfinite(base[2])
      line += " | entry %.1f sustain %.1f exit %.1f | exit peak %.1f (larger %d/%d)" % (b["entry"], b["sustain"], b["exit"], np.nanmedian(x), int(np.sum(x[ok] > base[2][ok] + 1e-9)), int(ok.sum()))
    print(line, flush=True)
