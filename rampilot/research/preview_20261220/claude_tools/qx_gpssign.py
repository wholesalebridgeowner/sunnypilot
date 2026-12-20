import sys, numpy as np
from qx_common import *
for r in sys.argv[1:]:
  d = load(r); G = d["G"]; t = G[:, 0]
  brg = np.unwrap(np.deg2rad(G[:, 3])); rate = np.gradient(brg, t)          # compass: + = clockwise = right turn
  v = G[:, 4]; ok = (v > 15) & (np.abs(np.gradient(t)) < 1.5) & np.isfinite(rate)
  yaw = at(d["PO"], 1, t); cur = at(d["CT"], 1, t); des = at(d["CT"], 2, t); ang = at(d["CS"], 2, t)
  ok &= np.isfinite(yaw + cur + des + ang)
  for name, x in [("livePose yaw z", yaw), ("controlsState.curvature", cur), ("desiredCurvature", des), ("steeringAngleDeg", ang)]:
    print(r, "corr(compass bearing rate, %s) = %+.3f" % (name, np.corrcoef(rate[ok], x[ok])[0, 1]))
