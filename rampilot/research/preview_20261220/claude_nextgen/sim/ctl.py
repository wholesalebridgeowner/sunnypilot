"""Half push-back for small errors, growing to full for large ones, with the installed bend help included. Bumps, pushes, gust, bends, sudden real correction."""
import os, sys; REPO = os.environ.get("RAMPILOT_REPO", "../../../../.."); sys.path.insert(0, REPO)
from loop2 import *
from loop import prep, run
import ast, re
src = open(REPO + "/selfdrive/controls/lib/rampilot_bend_strength.py").read(); K = {m[0]: eval(m[1], {}) for m in re.findall(r"^([A-Z_]+) *= *([\[\(]?[-\d\., ]+[\]\)]?)", src, re.M)}
GAIN = 2./1.5 - 1.   # the learned factor sits near its 1.5 floor on this truck
def ss(a, b): return np.where(a*b <= 0, 0, np.sign(a)*np.minimum(np.abs(a), np.abs(b)))
def ctl(k0=1., e0=.2, e1=.6, f=2., ki=.3, fric=.05, ki0=None):
  def c(st, des, act, g, rg, v, I, frz, k):
    lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; e = des - act; q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q; bend = ss(ss(q, des), des - rg); sp = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1); ff = np.sign(bend)*np.minimum(np.maximum(np.abs(bend) - K["BEND_START"], 0)*GAIN*sp, K["EXTRA_MAX"])
    w = np.clip((np.abs(e) - e0)/max(e1 - e0, 1e-6), 0, 1) if k0 < 1 else 1.; kk = k0 + (1 - k0)*w; err = e*(1 + lsf/v**2); I = np.where(frz, I, I + err*ki*DT); return (kk*err + I + des - rg + ff)/f + np.clip(e/.3, -1, 1)*fric, I
  return c
def episodes(u, th=.25):
  n = big = 0
  for j in range(u.shape[1]):
    r = 0
    for p, q, s in legs(u[:, j], th) + [(0, 10**6, 0)]:
      if q - p < 80: r += 1; big = max(big, r)
      else: n += r >= 4; r = 0
  return n, big
