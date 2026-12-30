"""The branch's own rampilot_look_ahead.LookAhead, path_shift and p_scale inside the closed loop, against the formula used for tuning (ctl2)."""
import sys, types, importlib.util
from wv2 import *
R = os.environ["RAMPILOT_TREE"] + "/selfdrive/controls/lib/"   # a checkout of research/claude-lookahead-65
def load(n):
  s = open(R + n + ".py", encoding="utf-8").read().replace("from openpilot.selfdrive.controls.lib.rampilot_bend_strength import applies", "applies = None"); m = types.ModuleType(n); exec(compile(s, n, "exec"), m.__dict__); return m
LA, SP = load("rampilot_look_ahead"), load("rampilot_soft_pushback")
def real(**kw):
  def c(st, des, act, g, rg, v, I, frz, k):
    n = len(v); L = st.setdefault("la", [LA.LookAhead() for _ in range(n)])
    if k == 0:
      for q in L: q.on = 1.
    add = np.array([L[j].update(True, float(v[j]), float(des[j]/v[j]**2), float(st["delta"][j]/v[j]**2), False, False) for j in range(n)]); w = np.array([q.straight for q in L]); st["add"] = add*v**2
    return ctl(k0=.8 - .3*w)(st, des + add*v**2, act, g, rg, v, I, frz, k)
  return c
if __name__ == "__main__":
  nm = sys.argv[1]
  if nm == "path":
    rng = np.random.default_rng(1); w = 0; q = 0
    for f in sorted(glob.glob("../q/plans/*.npz")):
      z = np.load(f); T, Kp = z["t"], z["k"]
      if not len(T): continue
      TI = (10*(np.arange(33)/32)**2)[:Kp.shape[1]]
      for i in rng.integers(0, len(T), 60):
        psi = np.r_[0, np.cumsum((Kp[i, 1:] + Kp[i, :-1])/2*np.diff(TI))]; a = 2*np.interp(.9, TI, psi)/.9 - 2*np.interp(.45, TI, psi)/.45; b = LA.path_shift(list(Kp[i]*25.), [25.]*len(TI)); w = max(w, abs(a - b)); q += 1
    e, v, s = rng.uniform(-1, 1, 20000), rng.uniform(15, 40, 20000), rng.uniform(0, 1, 20000); lo, hi = N17.ramp(v, 18., 20.), N17.ramp(v, 24.6, 29.); k0 = .8 - .3*s; f = 1 - ((1 - k0)*lo + (k0 - .7)*hi)*(1 - np.clip((abs(e) - .3)/.5, 0, 1))
    print("path_shift against the tuning code: %d paths, largest difference %.1e 1/m | p_scale: %.1e" % (q, w, max(abs(SP.p_scale(e[i], v[i], s[i]) - f[i]) for i in range(20000))))
  else:
    LH = laws(only=HELD) if nm in ("held", "heldb", "cross", "faint") else None; W = get(nm); B = met(W, run2(W, pose(ctl2()), LAW=LH)); row("%s 2346cfd" % nm, B)
    row("  tuning formula", met(W, run2(W, pose(ctl2(cap=.05, k0=.5, fade=(.15, .35, 1.))), T=.9, LAW=LH)), B); row("  branch code", met(W, run2(W, pose(real()), T=.9, LAW=LH)), B)
