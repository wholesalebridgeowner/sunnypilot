"""Delay envelope for smaller options (Codex review 7959743320 item 6, channel #155/#156).
Imposed extra pure command delay on top of the fitted truck model (fitted 404 ms at 45-62 mph). Validity: the simulated
lateral acceleration (yaw x speed) leaving the recorded one by more than 0.75 m/s^2, as in Codex's model.
Arms are defined by the small-error P reduction r(v) (P factor = 1 - r for small errors) and the push share s(v)."""
import os, sys, numpy as np
import nextgen11 as N11, nextgen6 as N6, loop, nextgen10 as N10, base
from nextgen import *
def ramp(v, a, b): return np.clip((np.asarray(v, float) - a)/(b - a), 0, 1)
MPH = 1/2.23694
L1, L2 = 18.0, 20.0; M1, M2 = 24.6, 29.0
def mk(r_lo, r_hi, s_lo, s_hi):
  """r_lo: P reduction reached by 45 mph; r_hi: reached by 65 mph (0.3 = K0 0.7). s_lo/s_hi likewise for the share."""
  R = lambda v: r_lo*ramp(v, L1, L2) + (r_hi - r_lo)*ramp(v, M1, M2)
  S_ = lambda v: 1 - (s_lo*ramp(v, L1, L2) + (s_hi - s_lo)*ramp(v, M1, M2))
  return R, S_
ARMS = {"A_59f3892": mk(.3, .3, .22, .22), "B_K0only": mk(0, .3, .22, .22), "C_shareonly": mk(.3, .3, 0, .22),
        "D_0846846": mk(0, .3, 0, .22), "E_K0half": mk(.15, .3, .22, .22), "F_K0half_sharehalf": mk(.15, .3, .11, .22), "K75_mid": mk(.25, .3, .22, .22), "K80_2346cfd": mk(.2, .3, .22, .22)}
def run(W, arm, extra):
  R, Sh = ARMS[arm]; S = N11.S
  def pscale(e, v, k0):
    sz = np.clip((np.abs(e) - S.E0)/(S.E1 - S.E0), 0, 1); return 1 - R(v)*(1 - sz)
  saved = (N11.pscale, old.push_share, old.BLEND_V)
  N11.pscale = pscale; old.push_share = lambda v: float(Sh(v)); old.BLEND_V = (L1, L2)
  p = W["p"].copy(); W2 = dict(W); p[1] = p[1] + extra; W2["p"] = p
  try: return loop.run(W2, N11.pose(N11.fade_ctrl(old, .7, .7, .2, .5)))
  finally: N11.pscale, old.push_share, old.BLEND_V = saved
def validity(W, O):
  dev = np.abs(O["ay"] - W["ays"][loop.PRE:]); bad = dev > .75
  first = np.array([np.argmax(bad[:, j])*loop.DT if bad[:, j].any() else np.nan for j in range(bad.shape[1])])
  return first, dev.max(0)
def peak_jerk(O):
  a = O["ay"]; return np.nanmax(np.abs(np.diff(a, axis=0))/loop.DT, 0)
if __name__ == "__main__":
  key, arm = os.environ["KEY"], os.environ["ARM"]; extras = [0, 5, 10, 15, 20, 25]
  z = np.load("plant_45_now.npz"); plant = (z["p"], float(z["w"]))
  if key == "x462":
    real = base.windows
    def forced(d, *a, **k):
      i = int(np.argmin(np.abs(d.t - float(os.environ.get("T0", "15626"))))); return [i - loop.PRE]
    base.windows = forced; loop.windows = forced
    try: W = N6.prep_laf((os.environ.get("RT", "00000462"),), 45, 62, plant)
    finally: base.windows = real; loop.windows = real
  else:
    W = N6.prep_laf({"t45": ("00000458", "0000045d", "0000045f"), "h462_45": ("00000462",)}[key], 45, 62, plant)
  N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None)))
  n = np.asarray(W["res"]).shape[1]
  for ex in extras:
    O = run(W, arm, ex); r = score_all(W, O); s = N10.per_slow(W, O); j = N10.per_jit(O); f, mx = validity(W, O); pj = peak_jerk(O)
    print("%s %-20s delay %3d ms | slow %5.2f quick %.2f jitter %5.2f | invalid %d/%d first %s | max dev %.2f | peak jerk %.1f" % (key, arm, int(round((W["p"][1] + ex)*10)), r["slow"], r["quick"], float(np.median(j)), int(np.isfinite(f).sum()), n, ",".join("%.1f" % x for x in f[np.isfinite(f)]) or "-", float(mx.max()), float(pj.max())), flush=True)
