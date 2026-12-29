"""Per drive and speed: gyro-only slow path weave (camera independent, cm) and quick motion, 20 s hands-off straights, from qx arrays."""
import sys, numpy as np
from qx_common import load, at, central, MPH
import qx_sameroad2 as S
r = sys.argv[1]; d = load(r); CS, D, PO = d["CS"], d["D"], d["PO"]; out = []
com = sorted(set(str(x)[:7] for x in np.ravel(d["commits"]) if len(str(x)) > 6)) if "commits" in d else "?"
for a in np.arange(CS[0, 0], CS[-1, 0] - 20, 20):
  kc = (CS[:, 0] >= a) & (CS[:, 0] <= a + 20); kd = (D[:, 0] >= a) & (D[:, 0] <= a + 20)
  if kc.sum() < 30 or kd.sum() < 30 or CS[kc, 3].any() or CS[kc, 5].any() or CS[kc, 6].any() or (D[kd, 7] != 0).any() or not (CS[kc, 7] > .5).all(): continue
  tf = np.arange(a, a + 20, .2); v = at(CS, 1, tf, .6); y = at(PO, 1, tf, .6)
  if np.isnan(v).any() or np.isnan(y).any() or v.mean() * MPH < 40: continue
  yv = y * v
  if np.max(np.abs(np.convolve(yv, np.ones(15) / 15, "valid"))) > .25: continue
  X = np.cumsum(np.cumsum(yv - yv.mean()) * .2) * .2; n = np.arange(len(X)); X = X - np.polyval(np.polyfit(n, X, 2), n)
  out.append((v.mean() * MPH, 100 * S.band(X, 5), 100 * S.band(yv, 5, .25, .7)))
R = np.array(out).reshape(-1, 3); s = "%s %s %s" % (r[-3:], central(d, CS[0, 0], "%m-%d %H:%M"), ",".join(com))
for lo, hi in ((40, 62), (62, 90)):
  k = (R[:, 0] >= lo) & (R[:, 0] < hi); s += " | %d-%d n%3d weave %5.2f quick %4.2f" % ((lo, hi, k.sum()) + (tuple(np.median(R[k, 1:], axis=0)) if k.sum() >= 3 else (np.nan, np.nan)))
print(s)
