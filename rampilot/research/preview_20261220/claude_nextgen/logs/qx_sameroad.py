"""Same-road straight comparison. Reference road = Dec 7 drive (433). Every other drive is matched to it by GPS
position and direction; straight 1 km stretches of the reference are scored on each drive that passes them.
Prints metres and Central times only, never positions."""
import sys, numpy as np
from scipy.spatial import cKDTree
from qx_common import load, central, at, hold, lane_cm, xy, MPH

BAND = (0.06, 0.24)
def band(y, fs, lo=BAND[0], hi=BAND[1]):
  y = y - np.polyval(np.polyfit(np.arange(len(y)), y, 1), np.arange(len(y)))
  f = np.fft.rfftfreq(len(y), 1 / fs); s = np.abs(np.fft.rfft(y)) ** 2 / len(y) ** 2
  return float(np.sqrt(2 * s[(f >= lo) & (f < hi)].sum()))

def track(d, ref0):
  G = d["G"]; k = np.isfinite(G[:, 1]) & (G[:, 5] < 10) & (G[:, 4] > 15)
  return G[k, 0], xy(G[k], ref0), G[k, 3], G[k, 4]

def build_ref(d, ref0):
  t, p, brg, v = track(d, ref0)
  s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
  keep = np.r_[True, np.diff(s) > 0.5]
  return dict(t=t[keep], p=p[keep], brg=brg[keep], s=s[keep], tree=cKDTree(p[keep]))

def station(R, d, ref0, maxd=15.0):
  """Continuous s on the reference (projection onto the nearest reference segment) for each of d's GPS fixes,
  NaN unless same direction and within maxd metres."""
  t, p, brg, v = track(d, ref0)
  dist, j = R["tree"].query(p)
  j = np.clip(j, 0, len(R["s"]) - 2)
  a, b = R["p"][j], R["p"][j + 1]; ab = b - a
  u = np.clip(np.einsum("ij,ij->i", p - a, ab) / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-6), -1, 2)
  sc = R["s"][j] + u * (R["s"][j + 1] - R["s"][j])
  dh = np.abs((brg - R["brg"][j] + 180) % 360 - 180)
  s = np.where((dist < maxd) & (dh < 20), sc, np.nan)
  return t, s

def windows(R, d, L=1000.0, step=500.0):
  """Straight stretches on the reference: GPS bearing range <= 2.5 deg and |1 s mean yaw*v| <= 0.3 over L metres."""
  out = []; PO = d["PO"]
  for s0 in np.arange(0, R["s"][-1] - L, step):
    k = (R["s"] >= s0) & (R["s"] <= s0 + L)
    if k.sum() < 15: continue
    b = np.unwrap(np.deg2rad(R["brg"][k]))
    if np.ptp(np.rad2deg(b)) > 2.5: continue
    t0, t1 = R["t"][k][0], R["t"][k][-1]
    kk = (PO[:, 0] >= t0) & (PO[:, 0] <= t1)
    v = at(d["CS"], 1, PO[kk, 0])
    a = np.convolve(PO[kk, 1] * v, np.ones(5) / 5, "valid")
    if len(a) == 0 or np.nanmax(np.abs(a)) > 0.3: continue
    out.append(s0)
  return out

def metrics(d, t0, t1, mode):
  """mode 'auto' = lateral control active throughout, 'manual' = inactive throughout."""
  if t1 - t0 < 20: return None
  tg = np.arange(t0, t1, 0.5)                       # common 2 Hz grid for every source
  lt, lane, conf, width = lane_cm(d)
  D = d["D"]
  CS, CT, PO = d["CS"], d["CT"], d["PO"]
  def cover(arr, gap):
    x = arr[(arr[:, 0] >= t0 - 1) & (arr[:, 0] <= t1 + 1), 0]
    return len(x) > 2 and x[0] <= t0 and x[-1] >= t1 and np.max(np.diff(x)) <= gap
  if not (cover(D, 0.85) and cover(CS, 0.35) and cover(PO, 0.45) and cover(CT, 0.35)): return "gap"
  kc = (CS[:, 0] >= t0) & (CS[:, 0] <= t1); kd = (D[:, 0] >= t0) & (D[:, 0] <= t1)
  act = CS[kc, 7] > 0.5
  if (mode == "auto" and CS[kc, 3].any()) or CS[kc, 5].any() or CS[kc, 6].any() or (D[kd, 7] != 0).any(): return "driver"
  if mode == "auto" and not act.all(): return "inactive"
  if mode == "manual" and act.any(): return "active"
  if np.nanmin(np.minimum(D[kd, 4], D[kd, 5])) < 0.7: return "conf"
  L = at(np.c_[lt, lane], 1, tg, 0.85)
  v = at(CS, 1, tg, 0.35)
  yv = at(PO, 1, tg, 0.45) * v                     # right-positive lateral acceleration from the gyro
  des = at(CT, 4, tg, 0.35); des4 = at(CT, 4, tg - 0.4, 0.35)
  if np.isnan(L).any() or np.isnan(yv).any(): return "nan"
  r = dict(mph=np.mean(v) * MPH, dur=t1 - t0, lane=band(L, 2), span=np.ptp(L), mean=np.mean(L),
           yaw=band(yv, 2), width=np.median(width[(lt >= t0) & (lt <= t1)]))
  # fast yaw jitter from the native 5 Hz pose stream
  tf = np.arange(t0, t1, 0.2); af = at(PO, 1, tf, 0.45) * at(CS, 1, tf, 0.35); r["jit"] = band(af, 5, 0.75, 1.5)
  # inertial lateral path: double integral of gyro yaw*speed, quadratic trend removed (heading and steady curvature)
  X = np.cumsum(np.cumsum(np.nan_to_num(af)) * 0.2) * 0.2; n = np.arange(len(X))
  X = X - np.polyval(np.polyfit(n, X, 2), n); r["inert"] = 100 * band(X, 5)
  r["rollvar"] = band(at(d["LP"], 1, tf, 1.0) * 57.2958, 5) if not np.isnan(at(d["LP"], 1, tf, 1.0)).any() else np.nan
  if mode == "auto" and not np.isnan(des).any() and not np.isnan(des4).any():
    out, P, I, F = (at(CT, c, tg, 0.35) for c in (5, 6, 7, 8))
    r.update(req=band(des, 2), resid=band(yv - des4, 2), out=350 * band(out, 2), P=350 * band(P, 2), I=350 * band(I, 2), F=350 * band(F, 2),
             Imean=np.mean(np.abs(I)))
  LP = d["LP"]; r["roll"] = np.nanmedian(at(LP, 1, tg, 1.0)) * 57.2958; r["sr"] = np.nanmedian(at(LP, 2, tg, 1.0))
  r["ofs"] = np.nanmedian(at(LP, 4, tg, 1.0))
  return r

if __name__ == "__main__":
  ref = load(sys.argv[1]); drives = sys.argv[2:]
  G = ref["G"]; g = G[np.isfinite(G[:, 1])]; ref0 = (g[0, 1], g[0, 2])
  R = build_ref(ref, ref0); W = windows(R, ref)
  print("reference %s: %.1f km, %d straight 1 km windows (500 m steps, overlapping by half)" % (sys.argv[1], R["s"][-1] / 1000, len(W)))
  rows = []
  for name in [sys.argv[1]] + drives:
    d = load(name); t, s = station(R, d, ref0)
    ok = np.isfinite(s); why = {}
    for s0 in W:
      # passes through the window: times when s crosses s0 and s0+1000 (first monotone pass)
      for mode in ("auto", "manual"):
        pass
      idx = np.where(ok)[0]
      if len(idx) < 10: break
      ss, tt = s[idx], t[idx]
      i0 = np.where((ss[:-1] <= s0) & (ss[1:] > s0) & (np.diff(tt) < 3))[0]
      i0 = i0[np.r_[True, np.diff(tt[i0]) > 30]] if len(i0) else i0
      for a in i0:
        b = a + np.searchsorted(np.maximum.accumulate(ss[a:a + 1000]), s0 + 1000)
        if b >= len(ss) or ss[b] < s0 + 1000 or np.any(np.diff(ss[a:b + 1]) < -5) or tt[b] - tt[a] > 60: continue
        t0 = np.interp(s0, ss[a:a + 2], tt[a:a + 2]); t1 = np.interp(s0 + 1000, ss[b - 1:b + 1], tt[b - 1:b + 1])
        for mode in ("auto", "manual"):
          m = metrics(d, t0, t1, mode)
          if isinstance(m, dict):
            m.update(drive=name.split("/")[-1][-3:], s0=s0, mode=mode, ct=central(d, t0), t0=t0, t1=t1); rows.append(m)
          else: why[m] = why.get(m, 0) + 1
    n = sum(1 for r in rows if r["drive"] == name.split("/")[-1][-3:])
    print("%-14s matched fixes %5d / %5d   scored windows %3d   rejects %s" % (name, ok.sum(), len(s), n, why))
  np.save("sameroad_%s.npy" % sys.argv[1].split("/")[-1][-3:], np.array(rows, dtype=object), allow_pickle=True)
