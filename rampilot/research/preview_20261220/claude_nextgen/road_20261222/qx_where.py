"""Where did a drive weave? Same-road straight 1 km windows (GPS matched, same direction), lateral control active, no driver
input, lane-line confidence NOT required (recorded instead). Per window and drive:
  lane   camera lane-position weave, slow band 0.06-0.24 Hz, cm
  inert  gyro-only lateral path weave, slow band, cm (camera independent)
  inq    gyro-only lateral path weave, quick band 0.25-0.7 Hz, cm
  req    camera's requested lateral accel, slow band (x100 m/s^2)
  reqq   camera's requested lateral accel, quick band (x100)
  resid  truck lateral accel minus request 0.4 s earlier, slow band (x100)
Station is metres along the reference drive. No positions printed."""
import sys, numpy as np
import qx_sameroad2 as S
from qx_common import load, at, MPH
def path_band(a, fs, lo, hi):
  X = np.cumsum(np.cumsum(np.nan_to_num(a)) / fs) / fs; n = np.arange(len(X)); X = X - np.polyval(np.polyfit(n, X, 2), n)
  return 100 * S.band(X, fs, lo, hi)
def metrics(d, t0, t1):
  if t1 - t0 < 20: return "short"
  D, CS, CT, PO = d["D"], d["CS"], d["CT"], d["PO"]
  kc = (CS[:, 0] >= t0) & (CS[:, 0] <= t1); kd = (D[:, 0] >= t0) & (D[:, 0] <= t1)
  if CS[kc, 3].any() or CS[kc, 5].any() or CS[kc, 6].any() or (D[kd, 7] != 0).any(): return "driver"
  if not (CS[kc, 7] > .5).all(): return "inactive"
  tg = np.arange(t0, t1, .5); tf = np.arange(t0, t1, .2)
  lt, lane, conf, width = S.lane_cm(d)
  L = at(np.c_[lt, lane], 1, tg, .85); v = at(CS, 1, tg, .35); vf = at(CS, 1, tf, .35)
  af = at(PO, 1, tf, .45) * vf; des = at(CT, 4, tg, .35); des4 = at(CT, 4, tg - .4, .35); desf = at(CT, 4, tf, .35)
  yv = at(PO, 1, tg, .45) * v
  if np.isnan(af).any() or np.isnan(desf).any(): return "gap"
  return dict(conf=float(np.nanmin(conf[kd])) if kd.any() else np.nan, mph=np.mean(v) * MPH,
              lane=S.band(L, 2) if not np.isnan(L).any() else np.nan, inert=path_band(af, 5, .06, .24), inq=path_band(af, 5, .25, .7),
              req=100 * S.band(des, 2), reqq=100 * S.band(desf, 5, .25, .7), resid=100 * S.band(yv - des4, 2))
if __name__ == "__main__":
  ref = load(sys.argv[1]); G = ref["G"]; g = G[np.isfinite(G[:, 1])]; ref0 = (g[0, 1], g[0, 2])
  R = S.build_ref(ref, ref0); W = S.windows(R, ref); rows = []
  for name in sys.argv[1:]:
    d = load(name); t, s = S.station(R, d, ref0); ok = np.isfinite(s); idx = np.where(ok)[0]; ss, tt = s[idx], t[idx]
    for s0 in W:
      i0 = np.where((ss[:-1] <= s0) & (ss[1:] > s0) & (np.diff(tt) < 3))[0]
      i0 = i0[np.r_[True, np.diff(tt[i0]) > 30]] if len(i0) else i0
      for a in i0[:1]:
        b = a + np.searchsorted(np.maximum.accumulate(ss[a:a + 1000]), s0 + 1000)
        if b >= len(ss) or ss[b] < s0 + 1000 or np.any(np.diff(ss[a:b + 1]) < -5) or tt[b] - tt[a] > 60: continue
        t0 = np.interp(s0, ss[a:a + 2], tt[a:a + 2]); t1 = np.interp(s0 + 1000, ss[b - 1:b + 1], tt[b - 1:b + 1])
        m = metrics(d, t0, t1)
        rows.append(dict(drive=name[-3:], s0=s0, m=m))
  np.save("where_%s.npy" % sys.argv[1][-3:], np.array(rows, dtype=object), allow_pickle=True)
  drives = [n[-3:] for n in sys.argv[1:]]
  K = ("conf", "mph", "lane", "inert", "inq", "req", "reqq", "resid")
  print("station km | " + " | ".join("%s: %s" % (dv, " ".join(K)) for dv in drives[:1]) + " || others: lane inert inq req reqq (mph)")
  for s0 in W:
    line = "%6.1f |" % (s0 / 1000)
    for dv in drives:
      r = [x["m"] for x in rows if x["drive"] == dv and x["s0"] == s0]
      if not r: line += " %-36s|" % "-"; continue
      m = r[0]
      if isinstance(m, str): line += " %-36s|" % m; continue
      if dv == drives[0]: line += " %.2f %4.1f %5.2f %5.2f %5.2f %5.2f %5.2f %5.2f |" % tuple(m[k] for k in K)
      else: line += " %5.2f %5.2f %5.2f %5.2f %5.2f (%2.0f) c%.2f |" % (m["lane"], m["inert"], m["inq"], m["req"], m["reqq"], m["mph"], m["conf"])
    print(line)
