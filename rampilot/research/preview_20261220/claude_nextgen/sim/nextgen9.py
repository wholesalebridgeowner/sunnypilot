"""Candidate B: the soft push-back acts only on the quicker part of the error. Slow drift (below fc) gets full strength,
quicker swings keep today's soft push. Linear split, no extra push in the fast band. Also prints command jitter
0.75-1.5 Hz (Codex's measure, where candidate A failed) and stress cases."""
import sys, numpy as np
import nextgen6 as N6, nextgen8 as N8, loop, ctl as CT
from nextgen import *
def split_ctrl(mod, fc, v4=False):
  def c(st, des, act, g, rg, v, I, frz, k):
    n = len(v)
    if "pf" not in st: st["pf"] = [mod.PoseFeedback() for _ in range(n)]
    P = st["pf"]; shift = np.array([P[j].update(True, float(v[j]), float(act[j]/v[j]**2), float(g[j]/v[j]), True, False) for j in range(n)])
    share = np.array([P[j].push_share for j in range(n)]) if v4 else np.array([mod.push_share(float(x)) for x in v])
    m = act + shift*v**2; lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; e = des - m
    q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q; bd = ss(ss(q, des), des - rg); spd = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1)
    ff = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - K["BEND_START"], 0)*GAIN*spd, K["EXTRA_MAX"])
    err = e*(1 + lsf/v**2); lp = st.get("lp", err); lp = lp + DT/(1/(2*np.pi*fc) + DT)*(err - lp); st["lp"] = lp
    I = np.where(frz, I, I + err*share*.3*DT); pk = PS(e, v)
    u = ((lp + pk*(err - lp))*share + I + des - rg + ff)/2. + np.clip(e/.3, -1, 1)*.05
    st.setdefault("U", []).append(u.copy()); return u, I
  return c
def cjit(st_u):
  U = np.array(st_u)[500:]; f = np.fft.rfftfreq(len(U), DT); F = np.fft.rfft(U - U.mean(0), axis=0); F[(f < .75) | (f >= 1.5)] = 0
  return float(np.median(np.std(np.fft.irfft(F, len(U), axis=0), 0)))*350
def wrap(mk):
  box = {}
  def make():
    c = mk(); 
    def cc(st, *a):
      u, I = c(st, *a); box.setdefault("U", []).append(np.asarray(u).copy()) if "U" not in st else None; return u, I
    return cc
  return make
VAR9 = [("Dec 7 (8c0f838)", lambda: dec7_ctrl()), ("4fd26a0 (truck now)", lambda: pose(pose_ctrl(old))), ("4fd26a0 without soft push", lambda: pose(pose_ctrl(old, soft_on=False))),
        ("v4 (7aefb8a22)", lambda: pose(pose_ctrl(v4m, v4=True))), ("A on v4 (withdrawn)", N8.VAR8[4][1]),
        ("B fc 0.08 Hz", lambda: pose(split_ctrl(old, .08))), ("B fc 0.12 Hz", lambda: pose(split_ctrl(old, .12))), ("B fc 0.12 on v4", lambda: pose(split_ctrl(v4m, .12, v4=True)))]
if __name__ == "__main__":
  key = sys.argv[1]; stress = sys.argv[2] if len(sys.argv) > 2 else "nominal"
  sets = {"now": (("0000045d", "0000045f", "00000462"), 62, 86, "plant_62_now.npz"), "mid": (("00000458", "0000045d", "0000045f", "00000462"), 45, 62, "plant_45_now.npz"),
          "s46d": (("0000046d",), 62, 86, "plant_62_now.npz"), "dec7": (("00000433",), 62, 86, "plant_62_dec7.npz")}
  routes, lo, hi, pf = sets[key]; z = np.load(pf); p = z["p"].copy(); w = float(z["w"])
  if stress == "slower": p[1] += 10
  elif stress == "slower2": p[1] += 23
  elif stress == "play2": w *= 2
  elif stress == "sticky": p[3] *= 1.4
  elif stress == "stronger": p[0] *= 1.2
  W = N6.prep_laf(routes, lo, hi, (p, w)); N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None)))
  print("\n## %s / %s: %d windows" % (key, stress, W["laf"].shape[0] if hasattr(W["laf"], "shape") else len(W["laf"])), flush=True)
  for vn, mk in VAR9:
    O = loop.run(W, mk()); r = score_all(W, O)
    uj = np.nan
    if "u" in O:
      U = np.asarray(O["u"])[500:]; f = np.fft.rfftfreq(U.shape[0], DT); F = np.fft.rfft(U - U.mean(0), axis=0); F[(f < .75) | (f >= 1.5)] = 0; uj = float(np.median(np.std(np.fft.irfft(F, U.shape[0], axis=0), 0)))*350
    print("%-30s slow %5.2f | quick %.2f fast %.2f | pushes %4.1f | lane %.2f | cmd jitter %5.2f" % (vn, r["slow"], r["quick"], r["fast"], r["push"], r["lane"], uj), flush=True)
