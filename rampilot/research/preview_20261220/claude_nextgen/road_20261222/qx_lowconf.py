"""Per drive: weave in 30 s assisted pieces (no press, blinker or lane change), split by speed and lane-line confidence.
lane = camera lane-position weave (slow band, cm); inert = gyro-only path weave (slow band, cm); req = camera's request (slow, x100).
No positions."""
import sys, numpy as np
import qx_sameroad2 as S
from qx_common import load, central, at, hold, MPH
from qx_where import path_band
BINS = (("45-62 low", 45, 62, 0, .5), ("45-62 good", 45, 62, .7, 2), ("62-86 good", 62, 86, .7, 2), ("62-86 low", 62, 86, 0, .5))
print("drive start        build     | " + " | ".join("%s: n lane inert req" % b[0] for b in BINS))
for name in sys.argv[1:]:
  d = load(name); D, CS, CT, PO = d["D"], d["CS"], d["CT"], d["PO"]
  lt, lane, conf, width = S.lane_cm(d)
  out = {b[0]: [] for b in BINS}
  for t0 in np.arange(CS[0, 0] + 5, CS[-1, 0] - 35, 15):
    t1 = t0 + 30; kc = (CS[:, 0] >= t0) & (CS[:, 0] <= t1); kd = (D[:, 0] >= t0) & (D[:, 0] <= t1)
    if kc.sum() < 100 or kd.sum() < 20: continue
    if CS[kc, 3].any() or CS[kc, 5].any() or CS[kc, 6].any() or (D[kd, 7] != 0).any() or not (CS[kc, 7] > .5).all(): continue
    mph = np.mean(CS[kc, 1]) * MPH; cmin = np.nanmin(conf[kd])
    tg = np.arange(t0, t1, .5); tf = np.arange(t0, t1, .2)
    L = at(np.c_[lt, lane], 1, tg, .85); af = at(PO, 1, tf, .45) * at(CS, 1, tf, .35); des = at(CT, 4, tg, .35)
    if np.isnan(L).any() or np.isnan(af).any() or np.isnan(des).any(): continue
    for b in BINS:
      if b[1] <= mph < b[2] and b[3] <= cmin < b[4]: out[b[0]].append((S.band(L, 2), path_band(af, 5, .06, .24), 100 * S.band(des, 2)))
  com = ",".join(str(c)[:7] for c in d.get("commits", [])) if "commits" in d else "?"
  line = "%-4s %s %-9s |" % (name[-3:], central(d, CS[0, 0], "%m/%d %H:%M"), com)
  for b in BINS:
    a = np.array(out[b[0]])
    line += " %3d %5.2f %5.2f %5.2f |" % ((len(a), *np.median(a, 0)) if len(a) else (0, np.nan, np.nan, np.nan))
  print(line, flush=True)
