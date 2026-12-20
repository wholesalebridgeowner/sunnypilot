"""Score CGWM camera preview and an earlier-drive road prior against later measured turning (gyro yaw x speed),
at 0.5..10 s, split by what the road is doing at the target time. LEFT positive throughout, m/s^2.
Usage: qx_preview_eval.py CUR[:plandir] PRIOR [dev_end_HHMM]   CUR/PRIOR as dir/route8 (see qx_common.load).
Prints counts, RMSE and correlations only (no positions)."""
import sys, numpy as np
from scipy.ndimage import uniform_filter1d
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from qx_common import *
import preview_adapter as PA
from shadow_preview import compare_preview
H = PA.HORIZONS
FIXED = {0.5: 0.55, 1.0: 0.3, 2.0: 0.25, 3.0: 0.4, 5.0: 0.5, 10.0: 0.85}   # 46b development fit (poly source), used where no development split
cur, prior = sys.argv[1], sys.argv[2]
plandir = None
if ":" in cur: cur, plandir = cur.split(":")
dc, dp = load(cur), load(prior)
ref = (np.median(dc["G"][:, 1]), np.median(dc["G"][:, 2]))

def grid(d):
  PO, CS, G = d["PO"], d["CS"], d["G"]; t = PO[:, 0]; v = at(CS, 1, t)
  P = xy(G, ref); x = at(np.c_[G[:, 0], P[:, 0]], 1, t, 1.6); y = at(np.c_[G[:, 0], P[:, 1]], 1, t, 1.6)
  b = np.rad2deg(np.unwrap(np.deg2rad(G[:, 3]))); bb = at(np.c_[G[:, 0], b], 1, t, 1.6) % 360
  return t, v, -PO[:, 1], np.c_[x, y], bb
tp, vp, wp, xyp, bp = grid(dp)
idx = PA.RoadIndex.build(xyp, bp, wp, vp)
tc, vc, wc, xyc, bc = grid(dc)
truth = wc * vc                                                    # LEFT positive lateral accel, 5 Hz
CS = dc["CS"]; act = hold(CS, 7, tc); pr = hold(CS, 3, tc); bl = hold(CS, 5, tc) + hold(CS, 6, tc)
bad = ~((act > .5) & (pr < .5) & (bl < .5)) | ~np.isfinite(truth); badw = uniform_filter1d(bad.astype(float), 31) > 0
sm = uniform_filter1d(np.nan_to_num(truth), 5); dabs = np.gradient(uniform_filter1d(np.abs(sm), 5), tc)
phase = np.where(np.abs(sm) < .25, 0, np.where(dabs > .2, 1, np.where(dabs < -.2, 3, 2)))   # 0 straight 1 entry 2 sustained 3 exit
PH = ["straight", "entry", "sustained", "exit"]

# camera source
D = dc["D"]; samples = []
if plandir:
  pl = np.load(QD.parent / plandir / ("plan_%s.npz" % cur.split("/")[-1]))["plan"]
  for r in pl: samples.append(("plan", PA.from_model_plan(r[0], r[2:35], r[101:134]), r))
step = 10 if len(D) > 3 * (D[-1, 0] - D[0, 0]) else 1          # rlog drivingModelData is 20 Hz: keep 2 Hz
for r in D[::step]:
  if np.all(np.isfinite(r[8:13])) and np.all(np.isfinite(r[14:19])):
    samples.append(("poly", PA.from_path_poly(r[0], r[8:13], r[14:19]), r))
conf = at(np.c_[D[:, 0], np.minimum(D[:, 4], D[:, 5])], 1, np.array([s[1].stamp for s in samples]))

# causal GPS association (1 Hz fixes), latest accepted match carried <= 1.25 s
G = dc["G"]; Pc = xy(G, ref); M = PA.Matcher(idx); matches = []
for g, p in zip(G, Pc):
  matches.append(M.match(g[0], p, g[3], g[4]))
mt = G[:, 0]
dev_end = None
if len(sys.argv) > 3 and sys.argv[3] == "blocks": dev_end = "blocks"      # alternate 2-minute blocks: even = development
elif len(sys.argv) > 3:
  hh, mm = int(sys.argv[3][:2]), int(sys.argv[3][2:]); dev_end = hh * 60 + mm

rows = []
for (src, smp, raw), cf in zip(samples, conf):
  t0 = smp.stamp; i = np.searchsorted(tc, t0)
  if i <= 0 or i >= len(tc) or tc[i] - t0 > .3: continue
  v0 = vc[i]
  if not (v0 * MPH > 45) or badw[i] or not np.isfinite(cf): continue
  obs = PA.observation(smp, min(max(cf, 0), 1))
  if obs is None: continue
  j = np.searchsorted(mt, t0, side="right") - 1
  m = matches[j] if j >= 0 else None
  pri = (m, idx.s, idx.path_heading) if m is not None else None
  try:
    res = compare_preview(t0, v0, obs, pri, H)
  except ValueError:
    continue
  hm = int(central(dc, t0, "%H")) * 60 + int(central(dc, t0, "%M"))
  for h, rr in zip(H, res):
    k = np.searchsorted(tc, t0 + h)
    if k >= len(tc) or badw[k] or abs(tc[k] - (t0 + h)) > .3: continue
    cam = rr["camera_curvature"]; pk = rr["prior_curvature"]
    rows.append((src, h, phase[k], truth[k], truth[i], np.nan if cam is None else cam * v0 ** 2, np.nan if pk is None else pk * v0 ** 2,
                 m is not None and not m.ambiguous, (dev_end is None) or (hm // 2) % 2 == 1 if dev_end == "blocks" else ((dev_end is None) or hm >= dev_end)))
R = np.array([(0 if r[0] == "plan" else 1,) + r[1:] for r in rows], float)
print("current %s (%s) prior %s; origins with camera: %d; GPS fixes matched %d/%d (ambiguous %d)" % (
  cur, ",".join(dc["commits"]), prior, len(set((r[0], round(r[1] * 0, 1)) for r in rows)) and int((R[:, 1] == .5).sum()),
  sum(m is not None for m in matches), len(matches), sum(m is not None and m.ambiguous for m in matches)))
rm = lambda a, b: np.sqrt(np.mean((a - b) ** 2))
W = {}
for s_, name in [(0, "plan"), (1, "poly")]:
  for test in ([1] if dev_end is None else [0, 1]):
    Q = R[(R[:, 0] == s_) & (R[:, 8] == test)]
    if not len(Q): continue
    print("source %s %s | per horizon: camera RMSE all origins (n) || on origins with a matched prior: camera / prior / blend / hold-now RMSE, m/s2" % (name, "" if dev_end is None else ("HOLDOUT" if test else "development")))
    for ph in [None, 0, 1, 2, 3]:
      line = "  %-9s" % ("all" if ph is None else PH[ph])
      for h in H:
        q = Q[(Q[:, 1] == h) & (True if ph is None else (Q[:, 2] == ph))]
        cam = np.isfinite(q[:, 5]); pm = cam & np.isfinite(q[:, 6]) & (q[:, 7] > 0)
        if cam.sum() < 15: line += " | %4.1fs n<15" % h; continue
        if ph is None and test == 0:
          ws = np.linspace(0, 1, 21); W[(s_, h)] = ws[np.argmin([rm((1 - w) * q[pm, 5] + w * q[pm, 6], q[pm, 3]) for w in ws])] if pm.sum() >= 15 else FIXED[h]
        w = W.get((s_, h), FIXED.get(h, 0.0))
        line += " | %4.1fs %.2f(%4d)" % (h, rm(q[cam, 5], q[cam, 3]), cam.sum())
        if pm.sum() >= 15:
          line += " %.2f/%.2f/%.2f/%.2f" % (rm(q[pm, 5], q[pm, 3]), rm(q[pm, 6], q[pm, 3]), rm((1 - w) * q[pm, 5] + w * q[pm, 6], q[pm, 3]), rm(q[pm, 4], q[pm, 3]))
      print(line)
    if test == 0 and dev_end is not None: print("  blend weight on the prior, fitted on development:", {h: round(W.get((s_, h), 0), 2) for h in H})
np.save(str(QD.parent) + "/pe_%s.npy" % cur.split("/")[-1], R)
