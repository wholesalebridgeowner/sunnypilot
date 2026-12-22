"""Intermediate 45-55 mph settings (ChatGPT 7959835567): K0 .75/.80/.85 at share .78 with the sensor reading kept, the
.85/.89 midpoint, against 59f3892 (.70/.78) and the full ends (1/.78, 1/1). Every arm ramps to 59f3892 (.70/.78) between
about 55 and 65 mph. Per clip: slow lane drift, quick motion, request jitter, request reversals, worst lane excursion.
Clip groups are scored separately: 45-55 mph straights (tuning drives / held-out drives), 52-68 mph straights
(crossing the ramp), bends. Each at the fitted delay and with 150 ms imposed on top."""
import os, sys, numpy as np
import nextgen11 as N11, nextgen6 as N6, nextgen5 as NG5, loop, nextgen10 as N10
from nextgen import *
from gfx import quick
import nextgen17 as N17
ARMS = [("K.70/.78 59f3892", .30, .22), ("K.75/.78", .25, .22), ("K.80/.78", .20, .22), ("K.85/.78", .15, .22),
        ("K.85/.89", .15, .11), ("K1/.78", 0, .22), ("K1/1 0846846", 0, 0)]
for nm, r, s in ARMS: N17.ARMS[nm] = N17.mk(r, .3, s, .22)
SETS = {"tune4555": (("00000458", "0000045d", "0000045f"), 45, 55, "plant_45_now.npz", False),
        "hold4555": (("00000462", "0000046d", "00000472", "0000046f"), 45, 55, "plant_45_now.npz", False),
        "x5268": (("00000458", "0000045d", "0000045f", "00000462", "0000046d", "00000472", "0000046f"), 52, 68, "plant_45_now.npz", False),
        "tb45": (("00000458", "0000045d", "0000045f"), 40, 62, "plant_45_now.npz", True),
        "hb": (("0000046d", "00000462", "00000472", "0000046f"), 55, 86, "plant_62_now.npz", True)}
def reversals(O, skip=500):
  U = np.round(np.asarray(O["u"])[skip:]*350); out = []
  for j in range(U.shape[1]):
    s = np.sign(U[:, j])*(np.abs(U[:, j]) > 10); s = s[s != 0]; out.append(np.sum(s[1:] != s[:-1])/(U.shape[0]*loop.DT/60))
  return np.array(out)
def worst(W, O, skip=500):
  off = (W["off"][PRE:] - O["dy"])[skip:]*100; return np.max(np.abs(off - np.median(off, 0)), 0)
if __name__ == "__main__":
  key = os.environ["KEY"]; routes, lo, hi, pf, bends = SETS[key]
  have = tuple(r for r in routes if os.path.exists("../q/inc_%s.npz" % r)); z = np.load(pf)
  W = N6.prep_laf(have, lo, hi, (z["p"], float(z["w"])), N=2500, bends=bends); N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None)))
  n = np.asarray(W["res"]).shape[1]; V = np.asarray(W["v"])[PRE:]*2.23694
  print("## %s: %d clips from %s; mph per clip %s" % (key, n, ",".join(r[-3:] for r in have), " ".join("%.0f-%.0f" % (V[:, j].min(), V[:, j].max()) for j in range(n))), flush=True)
  for ex in (0, 15):
    base = None
    for nm, _, _ in ARMS:
      O = N17.run(W, nm, ex); s = N10.per_slow(W, O); q = np.array([quick(O["ay"][:, [j]])[0] for j in range(n)]); j_ = N10.per_jit(O); rv = reversals(O); wl = worst(W, O)
      f, _ = N17.validity(W, O); x = N10.per_exit(W, O) if bends else None
      if base is None: base = (s, q, j_, rv, wl)
      cnt = lambda a, b: "%d/%d" % (int(np.sum(a > b + 1e-9)), n)
      line = "%-17s +%3d ms | slow %5.2f (worse %s) | quick %.2f (higher %s) | jitter %5.2f (higher %s) | rev/min %4.1f | worst lane %5.1f cm (worse %s) | invalid %d" % (
        nm, ex*10, np.median(s), cnt(s, base[0]), np.median(q), cnt(q, base[1]), np.median(j_), cnt(j_, base[2]), np.median(rv), np.median(wl), cnt(wl, base[4]), int(np.isfinite(f).sum()))
      if bends: line += " | exit peak %.1f" % np.nanmedian(x)
      print(line, flush=True)
      if os.environ.get("DETAIL") == "1" and ex == 0:
        print("   per clip slow " + " ".join("%.1f" % v for v in s) + " | quick " + " ".join("%.2f" % v for v in q))
