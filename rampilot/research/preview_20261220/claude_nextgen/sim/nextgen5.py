"""Bends (entry, sustained, exit) and the Dec 20 drive's own straights, for every comparator and the closing candidates."""
import sys, numpy as np
from nextgen import *
from nextgen4 import ma2
from base import D
def bend_windows(d, mode, t0, t1, vlo, vhi, N, step, straight):
  ok = d.lat & ~(d.g("pressed") > .5) & ~d.bad & (d.v > vlo) & (d.v < vhi); c = np.concatenate([[0], np.cumsum(~ok)])
  q = np.abs(mm(np.nan_to_num(d.g("des")), 100)); cb = np.concatenate([[0], np.cumsum(q > .5)]); out = []; i = 0
  while i + N < len(ok):
    if c[i+N] == c[i] and cb[i+N] - cb[i] > N*.2: out.append(i); i += step
    else: i += 50
  return out
def lc_ctrl(strength=.5, base=None):
  """Rough stand-in for the hybrid's lane centring on top of StarPilot: 0.30 x strength x 2e/L^2 x v^2 toward the lane centre
  at L = clip(v, 8, 35) m, e = lane offset (+ heading x L) past an 8 cm dead band, halved from 0.15 to 0.5 m, capped at
  0.0012 1/m, 0.4 s smoothing and 1 m/s^3 step limit. The real one compares the model's planned path to the lane."""
  b = base or star_ctrl()
  def c(st, des, act, g, rg, v, I, frz, k):
    o = st.get("o_sim"); L = np.clip(v, 8, 35)
    if o is None: return b(st, des, act, g, rg, v, I, frz, k)
    e = -o; mag = np.maximum(np.abs(e) - .08, 0); mag = mag*np.interp(mag, [.15, .5], [1., .5]); e = np.sign(e)*mag
    cv = np.clip(.3*strength*2*e/L**2, -.0012, .0012)*v**2; s = st.get("lcs", np.zeros_like(v)); tgt = s + DT/(.4 + DT)*(cv - s); s = s + np.clip(tgt - s, -DT, DT); st["lcs"] = s
    return b(st, des + s, act, g, rg, v, I, frz, k)
  return c
def run_lc(W, mk):
  """loop.run with the simulated lane offset handed to the controller (for the lane-centring stand-in)."""
  ctrl = mk(); off = W["off"]; state = {"k": 0}
  def wrap(st, des, act, g, rg, v, I, frz, k):
    if "dy" in st: st["o_sim"] = off[PRE + k] - st["dy"]
    return ctrl(st, des, act, g, rg, v, I, frz, k)
  return wrap
VAR5 = [("Dec 7 (8c0f838)", lambda: dec7_ctrl()), ("48cb508 (Dec 18)", lambda: gen()), ("4fd26a0 (truck now)", lambda: pose(pose_ctrl(old))),
        ("v4 (7aefb8a22)", lambda: pose(pose_ctrl(v4m, v4=True))), ("StarPilot Ram shaping", lambda: star_ctrl()),
        ("candidate A: closing, rate x 0.5 s", lambda: pose(ma2(old))), ("candidate B: closing, rate 0.3 s + in-flight", lambda: pose(ma2(old, T=.3, src="both")))]
def bend_score(W, O):
  q = np.apply_along_axis(lambda x: mm(x, 100), 0, W["des"][PRE:]); dq = np.gradient(np.abs(q), axis=0)/DT; sg = np.sign(q)
  lane = (W["off"][PRE:] - O["dy"]); inward = sg*lane*100
  ent = (np.abs(q) > .3) & (dq > .08); ext = (np.abs(q) > .15) & (dq < -.08); sus = (np.abs(q) > .6) & ~ent & ~ext
  f = lambda m: np.nanmean(np.where(m, inward, np.nan))
  peak_out = np.nanmedian([np.nanmax(np.where(ext[:, j], -inward[:, j], np.nan)) if ext[:, j].any() else np.nan for j in range(lane.shape[1])])
  s = score_all(W, O); return dict(entry=f(ent), sustain=f(sus), exit=f(ext), peak_out=peak_out, lane_rms=np.sqrt(np.nanmean((lane*100)**2)), quick=s["quick"], fast=s["fast"], push=s["push"], held=s["held"])
if __name__ == "__main__":
  key = sys.argv[1]
  sets = {"b_dec7": (("00000433",), 45, 86, "plant_62_dec7.npz", True), "b_now": (("0000045d", "0000045f", "00000462", "0000046b"), 55, 86, "plant_62_now.npz", True),
          "b_mid": (("00000458", "0000045d", "0000045f", "00000462", "0000046b"), 40, 62, "plant_45_now.npz", True), "s_46b": (("0000046b",), 62, 86, "plant_62_now.npz", False)}
  routes, lo, hi, pf, bends = sets[key]; z = np.load(pf)
  if bends: w0 = loop.windows; loop.windows = bend_windows
  W = CT.prep(routes, lo, hi, (z["p"], float(z["w"])), N=3000, straight=.6)
  if bends: loop.windows = w0
  print("\n## %s: %d windows of 30 s" % (key, W["res"].shape[1]), flush=True)
  vs = VAR5 + [("StarPilot + lane centring 0.5 (stand-in)", "lc")]
  for vn, mk in vs:
    if mk == "lc":
      # hand the simulated offset to the stand-in through the state dict: patch run to store dy each tick
      import types; c0 = lc_ctrl(.5); dyk = {}
      def c(st, des, act, g, rg, v, I, frz, k, _c=c0):
        st["o_sim"] = W["off"][PRE + k] - st.get("_dy", np.zeros_like(v)); return _c(st, des, act, g, rg, v, I, frz, k)
      O = loop.run(W, c)
    else: O = loop.run(W, mk())
    if bends:
      r = bend_score(W, O); print("%-44s entry %+6.1f sustain %+6.1f exit %+6.1f cm in | peak out at exit %5.1f | lane rms %5.1f | quick %.2f fast %.2f pushes %4.1f held %.2f" % (vn, r["entry"], r["sustain"], r["exit"], r["peak_out"], r["lane_rms"], r["quick"], r["fast"], r["push"], r["held"]), flush=True)
    else: show(vn, score_all(W, O))
