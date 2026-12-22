"""Lane weave and quick motion by 5 mph speed bin, drives grouped by build. 30 s assisted pieces, no press, blinker or lane change.
lane = camera lane-position weave, slow band 0.06-0.24 Hz (cm); quick = gyro yaw x speed, 0.25-0.7 Hz (x100 m/s^2).
Pieces with lane-line confidence >= 0.5 throughout ("ok") and all pieces ("all"). No positions."""
import numpy as np
import qx_sameroad2 as S
from qx_common import load, at, MPH
G = {"99fe323/ca30163 (12/16-18 AM)": ["00000456", "00000458", "0000045d", "0000045f"], "48cb508 (12/18 PM)": ["00000462"],
     "4fd26a0 (12/19-21)": ["00000464", "00000466", "0000046b", "0000046d"], "59f3892 (12/21-22)": ["0000046f", "00000472"]}
EDGES = (45, 50, 55, 60, 65, 70, 75, 81)
res = {}
for g, names in G.items():
  P = []
  for name in names:
    d = load(name); D, CS, CT, PO = d["D"], d["CS"], d["CT"], d["PO"]; lt, lane, conf, width = S.lane_cm(d)
    for t0 in np.arange(CS[0, 0] + 5, CS[-1, 0] - 35, 15):
      t1 = t0 + 30; kc = (CS[:, 0] >= t0) & (CS[:, 0] <= t1); kd = (D[:, 0] >= t0) & (D[:, 0] <= t1)
      if kc.sum() < 100 or kd.sum() < 20: continue
      if CS[kc, 3].any() or CS[kc, 5].any() or CS[kc, 6].any() or (D[kd, 7] != 0).any() or not (CS[kc, 7] > .5).all(): continue
      v = CS[kc, 1] * MPH
      if np.ptp(v) > 8: continue
      tg = np.arange(t0, t1, .5); tf = np.arange(t0, t1, .2)
      L = at(np.c_[lt, lane], 1, tg, .85); af = at(PO, 1, tf, .45) * at(CS, 1, tf, .35)
      if np.isnan(L).any() or np.isnan(af).any(): continue
      P.append((np.mean(v), np.nanmin(conf[kd]), S.band(L, 2), 100 * S.band(af, 5, .25, .7)))
  res[g] = np.array(P)
print("%-30s " % "build" + " ".join("%13s" % ("%d-%d" % (a, b)) for a, b in zip(EDGES[:-1], EDGES[1:])))
for what, cmin, col in (("lane weave cm, conf>=0.5", .5, 2), ("lane weave cm, all", -1, 2), ("quick x100, all", -1, 3)):
  print("--- " + what + "   (median, n)")
  for g, P in res.items():
    line = "%-30s " % g
    for a, b in zip(EDGES[:-1], EDGES[1:]):
      k = (P[:, 0] >= a) & (P[:, 0] < b) & (P[:, 1] >= cmin)
      line += " %6.2f (%3d)" % (np.median(P[k, col]), k.sum()) if k.sum() >= 3 else " %13s" % ("n=%d" % k.sum())
    print(line, flush=True)
