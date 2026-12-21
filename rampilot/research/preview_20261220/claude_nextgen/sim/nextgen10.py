"""Shallower soft push-back: K0 (share of the stock push back on small errors) swept from 0.5 (4fd26a0) to 1.0 (none),
everything else as 4fd26a0. Tuning sets leave out 46d and 462 (Codex #128: holdouts untouched until settings frozen).
Per-window counts against 4fd26a0 for slow weave, request jitter 0.75-1.5 Hz and bend exit peaks."""
import sys, numpy as np
import nextgen6 as N6, nextgen5 as NG5, loop, ctl as CT, repo_mods
from nextgen import *
KS = [float(x) for x in (sys.argv[2].split(",") if len(sys.argv) > 2 else "0.5,0.6,0.7,0.8,0.9,1.0".split(","))]
def per_slow(W, O, skip=500):
  off = (W["off"][PRE:] - O["dy"])[skip:]; return np.array([band_rms(mm(off[:, j], 10)[::50], 2.0) for j in range(off.shape[1])])*100
def per_jit(O, skip=500):
  U = np.asarray(O["u"])[skip:]; f = np.fft.rfftfreq(U.shape[0], DT); F = np.fft.rfft(U - U.mean(0), axis=0); F[(f < .75) | (f >= 1.5)] = 0
  return np.std(np.fft.irfft(F, U.shape[0], axis=0), 0)*350
def per_exit(W, O):
  q = np.apply_along_axis(lambda x: mm(x, 100), 0, W["des"][PRE:]); dq = np.gradient(np.abs(q), axis=0)/DT; sg = np.sign(q)
  inward = sg*(W["off"][PRE:] - O["dy"])*100; ext = (np.abs(q) > .15) & (dq < -.08)
  return np.array([np.nanmax(np.where(ext[:, j], -inward[:, j], np.nan)) if ext[:, j].any() else np.nan for j in range(inward.shape[1])])
if __name__ == "__main__":
  key = sys.argv[1]
  sets = {"t62": (("0000045d", "0000045f", "0000046b"), 62, 86, "plant_62_now.npz", False), "t45": (("00000458", "0000045d", "0000045f"), 45, 62, "plant_45_now.npz", False),
          "tb": (("0000045d", "0000045f", "0000046b"), 55, 86, "plant_62_now.npz", True), "tb45": (("00000458", "0000045d", "0000045f"), 40, 62, "plant_45_now.npz", True),
          "h46d": (("0000046d",), 62, 86, "plant_62_now.npz", False), "h462": (("00000462",), 62, 86, "plant_62_now.npz", False),
          "h46d45": (("0000046d",), 45, 62, "plant_45_now.npz", False), "h462_45": (("00000462",), 45, 62, "plant_45_now.npz", False),
          "hb": (("0000046d", "00000462"), 55, 86, "plant_62_now.npz", True)}
  routes, lo, hi, pf, bends = sets[key]; z = np.load(pf); p = z["p"].copy(); w = float(z["w"]); stress = sys.argv[3] if len(sys.argv) > 3 else "nominal"
  if stress == "slower": p[1] += 10
  elif stress == "slower2": p[1] += 23
  elif stress == "play2": w *= 2
  elif stress == "sticky": p[3] *= 1.4
  elif stress == "loose": p[3] *= .6
  elif stress == "stronger": p[0] *= 1.2
  elif stress == "weaker": p[0] *= .8
  W = N6.prep_laf(routes, lo, hi, (p, w), bends=bends); N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None)))
  n = np.asarray(W["res"]).shape[1]; print("\n## %s / %s: %d windows (%s)" % (key, stress, n, ", ".join(r[-3:] for r in routes)), flush=True)
  base = None; K00 = repo_mods.soft.K0
  for k0 in KS:
    repo_mods.soft.K0 = k0
    O = loop.run(W, pose(pose_ctrl(old))); r = score_all(W, O); s = per_slow(W, O); j = per_jit(O)
    x = per_exit(W, O) if bends else None
    if base is None: base = (s, j, x)
    line = "K0 %.2f%s slow %5.2f (better %2d/%d) | quick %.2f fast %.2f | pushes %4.1f | jitter %5.2f (higher %2d/%d)" % (
      k0, " (4fd26a0)" if k0 == .5 else "          ", r["slow"], int(np.sum(s < base[0] - 1e-9)), n, r["quick"], r["fast"], r["push"], float(np.median(j)), int(np.sum(j > base[1] + 1e-9)), n)
    if bends:
      b = NG5.bend_score(W, O); ok = np.isfinite(x) & np.isfinite(base[2])
      line += " | entry %+5.1f sustain %+5.1f exit %+5.1f | exit peak %5.1f (larger %d/%d, worst +%.1f cm)" % (b["entry"], b["sustain"], b["exit"], np.nanmedian(x), int(np.sum(x[ok] > base[2][ok] + .05)), ok.sum(), float(np.nanmax(np.r_[0, (x - base[2])[ok]])))
    print(line, flush=True)
  repo_mods.soft.K0 = K00
