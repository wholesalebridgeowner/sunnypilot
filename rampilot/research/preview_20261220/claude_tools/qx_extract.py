"""Read-only: per-route arrays for the bend/preview study from qlogs (or rlogs). Positions (G) stay in the scratchpad.
Usage: qx_extract.py DIR LOGNAME ROUTE8 [ROUTE8 ...]   LOGNAME = qlog.zst or rlog.zst. Writes DIR/qx_<route>.npz."""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
sys.path.insert(0, __import__("os").environ.get("RAM_LOG_READER", "."))  # folder holding observations.py (the log reader)
from observations import messages  # noqa: E402
LC = {"off": 0, "preLaneChange": 1, "laneChangeStarting": 2, "laneChangeFinishing": 3}
LOG = "qlog.zst"

def pad(c, n=6):
  c = list(c)[:n]; return c + [np.nan] * (n - len(c))

def one(arg):
  p, LOG = arg
  seg = int(p.name.rsplit("--", 1)[1]); out = {k: [] for k in "D LP CS CT PO G LD".split()}; commit = ""; lat = np.nan
  for e in messages(p / LOG):
    if e is None: break
    k = e.which(); t = e.logMonoTime / 1e9
    if k == "initData": commit = e.initData.gitCommit[:9]
    elif k == "drivingModelData":
      d = e.drivingModelData; m = d.laneLineMeta
      out["D"].append([t, seg, m.leftY, m.rightY, m.leftProb, m.rightProb, d.action.desiredCurvature,
                       LC.get(str(d.meta.laneChangeState), np.nan)] + pad(d.path.xCoefficients) + pad(d.path.yCoefficients))
    elif k == "liveParameters":
      x = e.liveParameters; out["LP"].append([t, x.roll, x.steerRatio, x.stiffnessFactor, x.angleOffsetAverageDeg, float(x.valid)])
    elif k == "carControl": lat = float(e.carControl.latActive)
    elif k == "carState":
      c = e.carState
      out["CS"].append([t, c.vEgo, c.steeringAngleDeg, float(c.steeringPressed), c.steeringTorque, float(c.leftBlinker), float(c.rightBlinker), lat])
    elif k == "controlsState":
      cs = e.controlsState; row = [t, cs.curvature, cs.desiredCurvature] + [np.nan] * 6
      if cs.lateralControlState.which() == "torqueState":
        ts = cs.lateralControlState.torqueState; row[3:] = [ts.actualLateralAccel, ts.desiredLateralAccel, ts.output, ts.p, ts.i, ts.f]
      out["CT"].append(row)
    elif k == "livePose":
      lp = e.livePose; out["PO"].append([t, lp.angularVelocityDevice.z, lp.accelerationDevice.y, lp.accelerationDevice.z])
    elif k == "gpsLocationExternal":
      x = e.gpsLocationExternal
      if x.hasFix: out["G"].append([t, x.latitude, x.longitude, x.bearingDeg, x.speed, x.horizontalAccuracy, x.unixTimestampMillis / 1e3])
    elif k == "liveDelay":
      out["LD"].append([t, e.liveDelay.lateralDelay])
  return seg, commit, {k: np.array(v, float) for k, v in out.items()}

if __name__ == "__main__":
  d = Path(sys.argv[1]); LOG = sys.argv[2]
  for r in sys.argv[3:]:
    segs = sorted([s for s in d.iterdir() if s.name.startswith(r + "--") and (s / LOG).exists()], key=lambda s: int(s.name.rsplit("--", 1)[1]))
    with ProcessPoolExecutor(4) as pool: res = list(pool.map(one, [(s, LOG) for s in segs]))
    res.sort(key=lambda x: x[0]); arr = {}
    for k in "D LP CS CT PO G LD".split():
      parts = [x[2][k] for x in res if len(x[2][k])]
      a = np.concatenate(parts) if parts else np.zeros((0, 1)); arr[k] = a[np.argsort(a[:, 0])] if len(a) else a
    commits = sorted({x[1] for x in res if x[1]})
    np.savez_compressed(d / ("qx_%s.npz" % r), commits=np.array(commits), **arr)
    print(r, LOG, "segments", len(res), {k: len(v) for k, v in arr.items()}, commits, flush=True)
