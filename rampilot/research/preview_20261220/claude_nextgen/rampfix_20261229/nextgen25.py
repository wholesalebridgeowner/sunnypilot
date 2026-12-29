"""Dec 23 morning (474, 59f3892) reported severe meandering after the exit. Replay its 45-68 mph straights, and last
night's (473, 2346cfd), through the fitted mid-speed truck model with each mid-speed setting. Same arms as nextgen18
plus two that hold the stronger push-back up to 62 mph (owner drives the faint-line road at 55-60 mph) and reach
59f3892's highway setting by 70 mph, so 70+ mph is unchanged. Recorded-vs-model check on the 59f3892/2346cfd arm."""
import os, numpy as np
import nextgen6 as N6, nextgen10 as N10, nextgen17 as N17, nextgen18 as N18, loop
from nextgen import *
from gfx import quick
import nextgen21 as N21
old = N21.old; SPEED0 = old._speed_share
def ramp(v, a, b): return np.clip((np.asarray(v, float) - a)/(b - a), 0, 1)
def mk2(r_lo, r_hi, s_lo, s_hi, m1, m2, l1=18.0, l2=20.0):
  R = lambda v: r_lo*ramp(v, l1, l2) + (r_hi - r_lo)*ramp(v, m1, m2)
  S_ = lambda v: 1 - (s_lo*ramp(v, l1, l2) + (s_hi - s_lo)*ramp(v, m1, m2))
  return R, S_
H1, H2 = 62/2.23694, 70/2.23694
N17.ARMS["K1/.78 to 62-70"] = mk2(0, .3, .22, .22, H1, H2)
N17.ARMS["K.85/.78 to 62-70"] = mk2(.15, .3, .22, .22, H1, H2)
ARMS = [a[0] for a in N18.ARMS] + ["K.85/.78 to 62-70", "K1/.78 to 62-70"]
N17.ARMS["K.5/1"] = mk2(.5, .5, 0, 0, H1, H2)
def small_large(small, large, ish):
  """small/large = total push share for errors under 0.3 / over 0.8 m/s2 at 45-55 mph, fading to today's highway setting by 65 mph; ish = integral share"""
  return ("SL", small, large, ish)
SL = {"S1/L.78": (1., .78, .78), "S1/L.78 I1": (1., .78, 1.), "S.9/L.78": (.9, .78, .78), "S1.15/L.78": (1.15, .78, .78), "S1 fade60-65": (1., .78, .78, 26.8, 29.), "S1 fade60-70": (1., .78, .78, 26.8, 31.3), "S.9 fade60-65": (.9, .78, .78, 26.8, 29.)}
_run0 = N17.run
def run_sl(W, nm, ex):
  if nm not in SL: return _run0(W, nm, ex)
  sm, lg, ish = SL[nm][:3]; m1, m2 = SL[nm][3:] or (24.6, 29.0); N11 = N17.N11; S = N11.S
  def pscale(e, v, k0):
    lo = ramp(v, 18., 20.); hi = ramp(v, m1, m2); ks = 1 + lo*(sm/ish - 1) + hi*(.7 - sm/ish); kl = 1 + lo*(lg/ish - 1) + hi*(1. - lg/ish)
    sz = np.clip((np.abs(e) - S.E0)/(S.E1 - S.E0), 0, 1); return ks + (kl - ks)*sz
  sv = (N11.pscale, N17.old.push_share, N17.old.BLEND_V); N11.pscale = pscale; N17.old.push_share = lambda v: float(1 - (1 - ish)*ramp(v, 18., 20.) - (ish - .78)*ramp(v, m1, m2)); N17.old.BLEND_V = (18., 20.)
  p = W["p"].copy(); W2 = dict(W); p[1] = p[1] + ex; W2["p"] = p
  try: return loop.run(W2, N11.pose(N11.fade_ctrl(N17.old, .7, .7, .2, .5)))
  finally: N11.pscale, N17.old.push_share, N17.old.BLEND_V = sv
N17.run = run_sl
N17.ARMS["K1/1 all"] = mk2(0, 0, 0, 0, H1, H2)
SETS = {"m474": ("00000474",), "m473": ("00000473",), "m472": ("00000472",), "m46f": ("0000046f",)}
if __name__ == "__main__":
  key = os.environ["KEY"]; SETS[key] = (key,); ARMS = os.environ["ARMS"].split(","); lo, hi = float(os.environ.get("LO", 45)), float(os.environ.get("HI", 62)); routes = SETS[key]
  z = np.load("plant_45_now.npz"); W = N6.prep_laf(routes, lo, hi, (z["p"], float(z["w"])), N=2500)
  N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None))); n = np.asarray(W["res"]).shape[1]; V = np.asarray(W["v"])[PRE:]*2.23694
  print("## %s %g-%g mph: %d clips; mph %s" % (key, lo, hi, n, " ".join("%.0f-%.0f" % (V[:, j].min(), V[:, j].max()) for j in range(n))), flush=True)
  R = recorded(W); sR = N10.per_slow(W, R); qR = np.array([quick(W["ays"][PRE:][:, [j]])[0] for j in range(n)])
  lr = W["off"][PRE:][500:]*100; wR = np.max(np.abs(lr - np.median(lr, 0)), 0)
  print("recorded           | slow %5.2f | quick %.2f | worst lane %5.1f | per clip slow %s" % (np.median(sR), np.median(qR), np.median(wR), " ".join("%.1f" % x for x in sR)), flush=True)
  for ex in [int(x) for x in os.environ["EXTRAS"].split(",")]:
    base = None
    for nm in ARMS:
      off = nm.startswith("NOPOSE "); old._speed_share = (lambda v: 0.0) if off else SPEED0
      O = N17.run(W, nm.replace("NOPOSE ", ""), ex); old._speed_share = SPEED0; s = N10.per_slow(W, O); q = np.array([quick(O["ay"][:, [j]])[0] for j in range(n)]); j_ = N10.per_jit(O)
      rv = N18.reversals(O); wl = N18.worst(W, O); f, mx = N17.validity(W, O)
      if base is None: base = (s, q, j_, rv, wl)
      cnt = lambda a, b: "%d/%d" % (int(np.sum(a > b + 1e-9)), n)
      print("%-19s +%3d ms | slow %5.2f (worse %s) | quick %.2f (higher %s) | jitter %5.2f (higher %s) | rev/min %4.1f | worst %5.1f (worse %s) | invalid %d max dev %.2f" % (
        nm, ex*10, np.median(s), cnt(s, base[0]), np.median(q), cnt(q, base[1]), np.median(j_), cnt(j_, base[2]), np.median(rv), np.median(wl), cnt(wl, base[4]), int(np.isfinite(f).sum()), float(np.max(mx))), flush=True)
      if ex == 0 and nm == "K.80/.78":
        c = lambda x, y: np.corrcoef(x, y)[0, 1] if len(x) > 2 else np.nan
        print("   model vs recorded: slow r %.2f (model/recorded %.2f) | per clip %s" % (c(s, sR), np.median(s)/np.median(sR), " ".join("%.1f" % x for x in s)), flush=True)
