"""80 mph shake (0.7-3 Hz) on motion-sensor builds: does fading the sensor out from 70 to 78 mph help, and what does it cost?
Arms on 59f3892: A unchanged; F1 sensor-only fade 70-78 mph (ChatGPT 590f59ec: pose weight target x (1 - fade), push share .78
kept); F2 coupled: same sensor fade and the push share back to 1 over 70-78 (v4-like at the highway, K0 .70 kept).
EP: forced 30 s windows starting 10 s before every recorded 10 s bin with sent 0.7-3 Hz RMS > 25 units (hw_shake.py rule).
HW: ordinary 62-86 mph straight windows on the motion-sensor drives (cost side). Fitted 62-86 mph truck model."""
import os, numpy as np
import nextgen6 as N6, nextgen10 as N10, nextgen17 as N17, loop, base
from nextgen import *
from gfx import quick
def ramp(v, a, b): return np.clip((np.asarray(v, float) - a)/(b - a), 0, 1)
F0, F1v = 31.3, 34.9
orig_ss = old._speed_share
def motion_share(v): return orig_ss(v)*(1.0 - float(ramp(v, F0, F1v)))
R59, S59 = N17.mk(.3, .3, .22, .22)
N17.ARMS["F2"] = (R59, lambda v: 1 - (1 - S59(v))*(1 - float(ramp(v, F0, F1v))))
ARMS = [("A 59f3892", "K.70/.78 59f3892", False), ("F1 sensor fade", "K.70/.78 59f3892", True), ("F2 sensor+share fade", "F2", True)]
N17.ARMS["K.70/.78 59f3892"] = (R59, S59)
def run(W, arm, fade, ex=0):
  old._speed_share = motion_share if fade else orig_ss
  try: return N17.run(W, arm, ex)
  finally: old._speed_share = orig_ss
def band_u(U, lo=.7, hi=3.):
  U = U - U.mean(0); f = np.fft.rfftfreq(U.shape[0], loop.DT); F = np.fft.rfft(U, axis=0); F[(f < lo) | (f > hi)] = 0
  return np.std(np.fft.irfft(F, U.shape[0], axis=0), 0)
def episodes(r):
  z = np.load("../q/inc_%s.npz" % r); C = list(z["cols"]); X = z["data"]; g = lambda k: X[:, C.index(k)]
  t, v, lat, pr, sent, yaw, lc = g("t"), g("v"), g("lat"), g("pressed"), g("sent"), g("yaw"), g("lc")
  ok = np.isfinite(sent) & np.isfinite(yaw) & np.isfinite(v); n = len(t); brk = np.where((np.diff(t) > .05) | ~ok[1:] | ~ok[:-1])[0]
  out = []
  for a, b in zip(np.r_[0, brk + 1], np.r_[brk + 1, n]):
    if b - a < 1500: continue
    s = sent[a:b] - sent[a:b].mean(); f = np.fft.rfftfreq(b - a, .01); F = np.fft.rfft(s); F[(f < .7) | (f > 3)] = 0; s = 350*np.fft.irfft(F, b - a)
    for k in range(a, b - 1000, 1000):
      sl = slice(k, k + 1000)
      if (v[sl] > 70/2.23694).all() and (lat[sl] > .5).all() and (pr[sl] < .5).all() and (lc[sl] == 0).all() and np.sqrt(np.mean(s[k-a:k-a+1000]**2)) > 25: out.append(t[k] - 10)
  return out
def forced_W(r, T, plant):
  real = (base.windows, loop.windows)
  def forced(d, *a, **k): return [int(np.argmin(np.abs(d.t - x))) - loop.PRE for x in T]
  base.windows = forced; loop.windows = forced
  try: return N6.prep_laf((r,), 60, 90, plant, N=3000)
  finally: base.windows, loop.windows = real
def report(tag, W):
  N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None))); n = np.asarray(W["res"]).shape[1]
  R = recorded(W); shR = band_u(np.asarray(R["u"])[500:])*350; ayR = band_u(np.asarray(R["ay"])[500:], .7, 2.45)*100
  print("## %s: %d windows | recorded shake (sent 0.7-3 Hz) median %.1f units, yaw x speed 0.7-2.45 Hz median %.1f cm/s2" % (tag, n, np.median(shR), np.median(ayR)), flush=True)
  base_ = None
  for nm, arm, fade in ARMS:
    for ex in tuple(int(x) for x in os.environ.get("EXTRAS", "0,15").split(",")):
      O = run(W, arm, fade, ex); sh = band_u(np.asarray(O["u"])[500:])*350; ay = band_u(np.asarray(O["ay"])[500:], .7, 2.45)*100
      s = N10.per_slow(W, O); q = np.array([quick(O["ay"][:, [j]])[0] for j in range(n)]); f, mx = N17.validity(W, O)
      if ex == 0 and base_ is None: base_ = (sh, ay, s, q)
      lower = lambda a, b: "%d/%d" % (int(np.sum(a < b - 1e-9)), n)
      extra = (" | lower shake %s, lower yaw %s, slow worse %s, quick worse %s" % (lower(sh, base_[0]), lower(ay, base_[1]), lower(-s, -base_[2]), lower(-q, -base_[3]))) if ex == 0 else ""
      print("%-22s +%3d ms | shake %5.1f | yaw x speed %5.1f | slow %5.2f | quick %.2f | invalid %d max dev %.2f%s" % (
        nm, ex*10, np.median(sh), np.median(ay), np.median(s), np.median(q), int(np.isfinite(f).sum()), float(np.max(mx)), extra), flush=True)
    if nm.startswith("A"): print("   model vs recorded (A): shake r %.2f ratio %.2f" % (np.corrcoef(base_[0], shR)[0, 1] if n > 2 else np.nan, np.median(base_[0])/np.median(shR)), flush=True)
if __name__ == "__main__":
  key = os.environ["KEY"]; z = np.load("plant_62_now.npz"); plant = (z["p"], float(z["w"]))
  if key.startswith("ep"):
    r = {"ep474": "00000474", "ep473": "00000473i", "ep472": "00000472", "ep46b": "0000046bi"}[key]; T = episodes(r)
    report("%s shake episodes" % r[-3:], forced_W(r, T, plant))
  else:
    routes = tuple(os.environ.get("ROUTES", "0000046b,0000046d,0000046f,00000472,00000473,00000474").split(","))
    report("62-86 mph highway straights on %s" % ",".join(r[-3:] for r in routes), N6.prep_laf(routes, 62, 86, plant, N=3000))
