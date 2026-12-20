"""Find bends on drive A (measured yaw x speed), match each to drive B by GPS position + heading (same direction),
require similar speed and clean assisted driving on both, and measure lane movement relative to the approach.
Prints Central clock time, distances in metres and lane values in cm. Never prints a position.
Usage: qx_bends.py A B [A_label B_label]"""
import sys, numpy as np
from scipy.ndimage import uniform_filter1d
from qx_common import *
A, B = sys.argv[1], sys.argv[2]
dA, dB = load(A), load(B)
ref = (np.median(dA["G"][:, 1]), np.median(dA["G"][:, 2]))
for d in (dA, dB):
  d["P"] = xy(d["G"], ref)

def series(d, t):
  CS, CT, PO = d["CS"], d["CT"], d["PO"]
  return dict(v=at(CS, 1, t), act=hold(CS, 7, t), press=hold(CS, 3, t), lb=hold(CS, 5, t), rb=hold(CS, 6, t),
              yaw=at(PO, 1, t), des=at(CT, 2, t), out=at(CT, 5, t), cur=at(CT, 1, t))

def clean(d, t0, t1):
  t = np.arange(t0, t1, 0.1); s = series(d, t)
  ok = np.isfinite(s["v"]).all() and (s["act"] > .5).all() and (s["press"] < .5).all() and (s["lb"] + s["rb"] < .5).all()
  return ok, s

def bends(d, minacc=0.5, mindur=3.0):
  t = np.arange(d["PO"][0, 0], d["PO"][-1, 0], 0.1); s = series(d, t); a = uniform_filter1d(np.nan_to_num(s["yaw"] * s["v"]), 15)
  out = []; on = np.abs(a) > minacc; i = 0
  while i < len(t):
    if on[i]:
      j = i
      while j < len(t) and on[j] and np.sign(a[j]) == np.sign(a[i]): j += 1
      if t[j - 1] - t[i] >= mindur and np.nanmean(s["v"][i:j]) * MPH > 40: out.append((t[i], t[j - 1], np.sign(a[i]), np.max(np.abs(a[i:j]))))
      i = j
    else: i += 1
  return out

def gps_time(dA, dB, tA, maxd=25.0, maxh=25.0):
  """Time drive B passed the point drive A was at time tA, same heading. None if not found."""
  GA, PA = dA["G"], dA["P"]; i = np.argmin(np.abs(GA[:, 0] - tA))
  if abs(GA[i, 0] - tA) > 1.5: return None
  dist = np.hypot(*(dB["P"] - PA[i]).T); dh = np.abs((dB["G"][:, 3] - GA[i, 3] + 180) % 360 - 180)
  c = np.where((dist < maxd) & (dh < maxh))[0]
  if not len(c): return None
  j = c[np.argmin(dist[c])]
  # refine along B's track: interpolate the B time at closest approach between neighbours
  return dB["G"][j, 0] + (tA - GA[i, 0]), dist[j]

def lane_metrics(d, t0, t1, sign):
  tl, lane, prob, width = lane_cm(d)
  app = (tl >= t0 - 6) & (tl < t0 - 1) & (prob > .5); inb = (tl >= t0) & (tl <= t1) & (prob > .5); ex = (tl > t1) & (tl <= t1 + 10) & (prob > .5)
  if app.sum() < 6 or inb.sum() < 4 or ex.sum() < 10: return None
  base = np.median(lane[app]); rel = -sign * (lane - base)           # sign + = right bend (curvature/yaw + = right); lane + = left; rel + = inside
  inward = np.max(rel[inb]); outward_in = -np.min(rel[inb]); exit_out = -np.min(rel[ex]); exit_in = np.max(rel[ex])
  travel = np.max(rel[inb | ex]) - np.min(rel[inb | ex])
  return dict(base=base, inward=inward, outward_in=outward_in, exit_out=exit_out, travel=travel, n=(inb | ex).sum(), absmax=np.max(np.abs(lane[inb | ex])))

rows = []
for t0, t1, sg, pk in bends(dA):
  m0, m1 = gps_time(dA, dB, t0), gps_time(dA, dB, t1)
  if m0 is None or m1 is None: continue
  u0, u1 = m0[0], m1[0]
  if not (0.5 * (t1 - t0) < u1 - u0 < 2.0 * (t1 - t0)): continue
  okA, sA = clean(dA, t0 - 6, t1 + 10); okB, sB = clean(dB, u0 - 6, u1 + 10)
  vA = np.nanmean(series(dA, np.arange(t0, t1, .1))["v"]) * MPH; vB = np.nanmean(series(dB, np.arange(u0, u1, .1))["v"]) * MPH
  LA, LB = lane_metrics(dA, t0, t1, sg), lane_metrics(dB, u0, u1, sg)
  def cmd(d, a, b):
    s = series(d, np.arange(a, b, .1)); o = s["out"]; so = np.sign(np.nanmedian(o))
    return np.nanmax(so * o), np.nanmax(sg * s["des"] * s["v"] ** 2), np.nanmax(sg * s["yaw"] * s["v"])
  rows.append((t0, t1, sg, pk, u0, u1, m0[1], m1[1], vA, vB, okA, okB, LA, LB, cmd(dA, t0, t1), cmd(dB, u0, u1)))

print("A=%s B=%s | %d bends on A over 40 mph lasting >= 3 s at >= 0.6 m/s2; %d found on B same direction" % (A, B, len(bends(dA)), len(rows)))
print("time A   dir  dur  mph A/B   gpsd m  clean A/B | travel A/B  inside A/B  exit-outside A/B | peak cmd A/B  peak des A/B  peak meas A/B")
for r in rows:
  t0, t1, sg, pk, u0, u1, g0, g1, vA, vB, okA, okB, LA, LB, cA, cB = r
  f = lambda L, k: "%5.1f" % L[k] if L else "  nan"
  print("%s %s %4.1f %4.1f/%4.1f %4.0f/%-4.0f %d/%d | %s/%s  %s/%s  %s/%s | %.2f/%.2f  %.2f/%.2f  %.2f/%.2f" % (
    central(dA, t0), "R" if sg > 0 else "L", t1 - t0, vA, vB, g0, g1, okA, okB, f(LA, "travel"), f(LB, "travel"), f(LA, "inward"), f(LB, "inward"),
    f(LA, "exit_out"), f(LB, "exit_out"), *cA[:1], *cB[:1], cA[1], cB[1], cA[2], cB[2]) + "  base %s/%s" % (f(LA, "base"), f(LB, "base")))
sel = [r for r in rows if r[10] and r[11] and abs(r[8] - r[9]) <= 3.5 and r[12] and r[13]]
for k in ("travel", "inward", "exit_out", "base"):
  a = np.array([r[12][k] for r in sel]); b = np.array([r[13][k] for r in sel])
  print("clean on both, speeds within 3.5 mph: n=%d  %s median A %.1f  B %.1f  | A larger in %d" % (len(sel), k, np.median(a), np.median(b), (a > b).sum()) if len(sel) else "none")
np.save(sys.argv[3] if len(sys.argv) > 3 else "bendpairs_%s_%s.npy" % (A, B), np.array([(r[0], r[1], r[2], r[4], r[5]) for r in rows]))
