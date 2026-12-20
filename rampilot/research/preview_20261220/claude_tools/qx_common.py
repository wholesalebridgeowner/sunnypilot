"""Shared loaders for the bend/preview study. Prints no positions."""
import numpy as np, datetime as dt
from pathlib import Path
QD = Path(__import__("os").environ.get("RAM_QX_DIR", str(Path(__file__).parent / "ql")))
MPH = 2.23694

def load(r, qd=None):
  if "/" in r: q, r = r.split("/"); qd = QD.parent / q
  z = np.load((qd or QD) / ("qx_%s.npz" % r)); d = {k: z[k] for k in z.files}
  G = d["G"]; k = np.isfinite(G[:, 6]) & (G[:, 6] > 1e9)
  d["mono2unix"] = np.polyfit(G[k, 0], G[k, 6], 1) if k.sum() > 10 else None
  return d

def central(d, t, fmt="%H:%M:%S"):
  u = np.polyval(d["mono2unix"], t)
  return (dt.datetime.fromtimestamp(u, dt.timezone.utc) - dt.timedelta(hours=6)).strftime(fmt)

def at(arr, col, t, maxgap=0.6):
  """Value of arr[:, col] at times t: linear interpolation, NaN outside or across gaps > 0.6 s."""
  x = arr[:, 0]; y = arr[:, col]; out = np.interp(t, x, y, left=np.nan, right=np.nan)
  i = np.clip(np.searchsorted(x, t), 1, len(x) - 1); gap = (x[i] - x[i - 1]) > maxgap
  out[gap] = np.nan; return out

def hold(arr, col, t):
  """Last published value at or before t (causal), NaN before the first sample."""
  i = np.searchsorted(arr[:, 0], t, side="right") - 1; out = np.where(i >= 0, arr[np.maximum(i, 0), col], np.nan); return out

def lane_cm(d):
  """Truck offset from lane centre, cm, positive = truck left of centre. leftY < 0 < rightY in the model frame (y right)."""
  D = d["D"]; return D[:, 0], 50.0 * (D[:, 2] + D[:, 3]), np.minimum(D[:, 4], D[:, 5]), D[:, 3] - D[:, 2]

def xy(G, ref):
  lat0, lon0 = ref; R = 6371000.0
  return np.c_[np.deg2rad(G[:, 2] - lon0) * R * np.cos(np.deg2rad(lat0)), np.deg2rad(G[:, 1] - lat0) * R]
