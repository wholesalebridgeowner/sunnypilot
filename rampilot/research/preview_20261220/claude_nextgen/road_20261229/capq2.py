"""Low-detail (qlog) check: engaged spells with |torque output| >= .98, then lane range and big reversals of measured accel in the next 12 s."""
import sys, time, numpy as np
from pathlib import Path
sys.path.insert(0, sys.argv[3])  # folder holding observations.py (log reader)
from observations import messages
d, r = sys.argv[1:3]; rows = []; v = lat = mid = pr = np.nan; w = np.nan; com = set()
for p in sorted(Path(d).glob(r + "--*"), key=lambda p: int(p.name.rsplit("--", 1)[1])):
  f = p / "rlog.zst"; f = f if f.exists() else p / "qlog.zst"
  if not f.exists() or f.name == "rlog.zst": continue
  for e in messages(f):
    if e is None: break
    k = e.which(); t = e.logMonoTime / 1e9
    if k == "initData": com.add(e.initData.gitCommit[:7])
    elif k == "clocks": w = e.clocks.wallTimeNanos / 1e9 - t
    elif k == "carState": v = e.carState.vEgo; pr = float(e.carState.steeringPressed)
    elif k == "carControl": lat = float(e.carControl.latActive)
    elif k == "drivingModelData": m = e.drivingModelData.laneLineMeta; mid = 50 * (m.leftY + m.rightY) if min(m.leftProb, m.rightProb) > .5 else np.nan
    elif k == "controlsState" and e.controlsState.lateralControlState.which() == "torqueState":
      s = e.controlsState.lateralControlState.torqueState; rows.append((t, w + t, v, lat, s.output, s.actualLateralAccel, mid, pr))
A = np.array(rows) if rows else np.zeros((0, 8)); t = A[:, 0]; n = len(t); hit = 0; big = []
sat = (np.abs(A[:, 4]) >= .98) & (A[:, 3] > 0) & (A[:, 2] > 11); i = 0
while i < n:
  if not sat[i]: i += 1; continue
  j = i
  while j + 1 < n and sat[j + 1] and t[j + 1] - t[j] < 1.5: j += 1
  hit += 1; k = (t > t[j]) & (t < t[j] + 12); a = A[k, 5]; m = A[(t >= t[i]) & (t < t[j] + 6), 6]; m = m[np.isfinite(m)]
  rv = 9
  if rv >= 2: big.append("%s %.0f mph cap %.1f s mid %+.0f..%+.0f cm" % (time.strftime("%m-%d %H:%M:%S", time.gmtime(A[i, 1] - 21600)), A[i, 2] * 2.23694, t[j] - t[i], m.min() if len(m) else np.nan, m.max() if len(m) else np.nan))
  i = j + 1
print(r[-3:], ",".join(sorted(com)), "qlog samples", n, "engaged min %.0f" % (np.sum(np.diff(t)[(A[1:, 3] > 0) & (np.diff(t) < 2)]) / 60 if n > 1 else 0), "cap spells", hit, "with 2+ big reversals", len(big), big)
