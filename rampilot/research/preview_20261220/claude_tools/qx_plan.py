"""Read-only: CGWM's full 33-point plan from rlogs at 2 Hz (every 10th model frame), plus the drivingModelData path
polynomial for the same frame. Usage: qx_plan.py DIR ROUTE8 ... -> DIR/plan_<route>.npz
Columns: t, frameId, then 33 x orientationRate.z, 33 x position.y, 33 x position.x, 33 x velocity.x, then 5 poly x, 5 poly y
(model frame: x forward, y right, yaw + = right)."""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
sys.path.insert(0, __import__("os").environ.get("RAM_LOG_READER", "."))  # folder holding observations.py (the log reader)
from observations import messages  # noqa: E402

def one(p):
  rows, poly = [], {}
  for e in messages(p / "rlog.zst"):
    if e is None: break
    k = e.which()
    if k == "drivingModelData":
      d = e.drivingModelData
      if d.frameId % 10 == 0: poly[d.frameId] = list(d.path.xCoefficients)[:5] + list(d.path.yCoefficients)[:5]
    elif k == "modelV2":
      m = e.modelV2
      if m.frameId % 10 == 0 and len(m.orientationRate.z) == 33:
        rows.append([e.logMonoTime / 1e9, m.frameId] + list(m.orientationRate.z) + list(m.position.y) + list(m.position.x) + list(m.velocity.x))
  out = [r + poly.get(int(r[1]), [np.nan] * 10) for r in rows]
  return np.array(out, float).reshape(-1, 2 + 132 + 10)

if __name__ == "__main__":
  d = Path(sys.argv[1])
  for r in sys.argv[2:]:
    segs = sorted([s for s in d.iterdir() if s.name.startswith(r + "--") and (s / "rlog.zst").exists()], key=lambda s: int(s.name.rsplit("--", 1)[1]))
    with ProcessPoolExecutor(4) as pool: res = list(pool.map(one, segs))
    a = np.concatenate([x for x in res if len(x)]); a = a[np.argsort(a[:, 0])]
    np.savez_compressed(d / ("plan_%s.npz" % r), plan=a); print(r, "segments", len(segs), "plan rows", len(a), flush=True)
