"""Slow-band loop on the same road: lane offset -> camera request (the model's law) and request -> truck's turning
(tracking), gain and phase at 0.067-0.233 Hz, averaged over the same-road windows. Uses sameroad_<ref>.npy rows."""
import sys, numpy as np
from qx_common import load, at, lane_cm
def spec(x, y, fs):
  n = len(x); w = np.hanning(n); X = np.fft.rfft((x - x.mean())*w); Y = np.fft.rfft((y - y.mean())*w); f = np.fft.rfftfreq(n, 1/fs); return f, X, Y
ref = sys.argv[1]; rows = [r for r in np.load("sameroad_%s.npy" % ref, allow_pickle=True) if r["mode"] == "auto"]
base = {r["s0"] for r in rows if r["drive"] == ref}
paths = {r: p for r, p in (a.split("=") for a in sys.argv[2:])}
for dv in dict.fromkeys(r["drive"] for r in rows):
  d = load(paths[dv]); sh = [r for r in rows if r["drive"] == dv and (dv == ref or r["s0"] in base)]
  if dv == ref and len(sys.argv) > 2: pass
  acc = {}
  for r in sh:
    t0, t1 = r["t0"], r["t1"]; tg = np.arange(t0, t0 + 24, 0.5)
    lt, lane, conf, width = lane_cm(d); L = at(np.c_[lt, lane], 1, tg, .85) / 100          # m, left +
    v = at(d["CS"], 1, tg, .35); yv = -at(d["PO"], 1, tg, .45)*v                           # left + lateral accel
    des = -at(d["CT"], 4, tg, .35)                                                         # left + request
    out = at(d["CT"], 5, tg, .35)*350                                                      # logged output is -torque: left + ... sign only for phase
    if np.isnan(L).any() or np.isnan(des).any() or np.isnan(yv).any(): continue
    f, Lf, Df = spec(L, des, 2); _, _, Yf = spec(L, yv, 2); k = (f >= .06) & (f < .24)
    for nm, a, b in (("law", Lf, Df), ("track", Df, Yf), ("lane->yaw", Lf, Yf)):
      S = acc.setdefault(nm, [0, 0, 0]); S[0] = S[0] + np.sum(np.conj(a[k])*b[k]); S[1] = S[1] + np.sum(np.abs(a[k])**2); S[2] = S[2] + np.sum(np.abs(b[k])**2)
  print("%s (%d windows): " % (dv, len(sh)) + " | ".join("%s gain %.3f phase %+4.0f deg coh %.2f" % (
    nm, abs(S[0])/S[1], np.degrees(np.angle(S[0])), abs(S[0])**2/(S[1]*S[2])) for nm, S in acc.items()))
