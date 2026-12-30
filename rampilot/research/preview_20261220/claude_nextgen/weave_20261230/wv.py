"""40-62 mph weave: 2346cfd's controller arithmetic plus options, in the closed loop on the fitted truck.
 ff=(F, s, tau, g): friction feed-forward driven by the REQUEST: the fitted stick-slip element (slip F m/s2, slope s) moved by the request (low-passed tau),
    its force added x g. Knows nothing of bumps. ki: integral gain (stock .3). dob=(beta, tau): slow disturbance observer. lead: request + lead x its rate (tau .15).
 k0, sh: small-error push and share at 45-55 mph (2346cfd .80/.78). errf: share of the error-driven friction term kept."""
import os, sys, numpy as np
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../man"))
import nextgen11 as N11, nextgen6 as N6, nextgen10 as N10, nextgen17 as N17, nextgen18 as N18, loop
from nextgen import *
import nextgen as NGM
E0, E1 = N11.S.E0, N11.S.E1
def ctl(ff=None, ki=.3, dob=None, lead=0., k0=.8, sh=.78, errf=1., hi=(24.6, 29.), k0h=.7, shh=.78, kp_f=None):
  def c(st, des, act, g, rg, v, I, frz, k):
    n = len(v)
    if "pf" not in st: st["pf"] = [old.PoseFeedback() for _ in range(n)]
    P = st["pf"]; shift = np.array([P[j].update(True, float(v[j]), float(act[j]/v[j]**2), float(g[j]/v[j]), True, False) for j in range(n)])
    lo_, hi_ = N17.ramp(v, 18., 20.), N17.ramp(v, *hi); share = 1 - ((1 - sh)*lo_ + (sh - shh)*hi_); red = (1 - k0)*lo_ + (k0 - k0h)*hi_
    m = act + shift*v**2; lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; dd = des
    if lead: q = st.get("ld", des); q2 = q + DT/(.15 + DT)*(des - q); st["ld"] = q2; dd = des + lead*(des - q2)/.15
    e = dd - m; q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q
    bd = ss(ss(q, des), des - rg); spd = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1)
    f = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - K["BEND_START"], 0)*NGM.GAIN*spd, K["EXTRA_MAX"])
    err = e*(1 + lsf/v**2); I = np.where(frz, I, I + err*share*ki*DT); sz = np.clip((np.abs(e) - E0)/(E1 - E0), 0, 1); x = 0.
    if ff:
      F, s, tau, gg = ff; a = st.get("fa", des); a2 = a + DT/(tau + DT)*(des - a) if tau else des; st["fa"] = a2; z = st.get("fz", np.zeros(n)); dx = a2 - a if tau else des - st.get("fp", des); st["fp"] = des
      z = z + dx*s*(1 - np.clip(z*np.sign(dx)/F, -1, 1)); st["fz"] = z; x = x + gg*z*N17.ramp(v, 15., 18.)*(1 - N17.ramp(v, *hi)) if hi[0] < 40 else x + gg*z
    if dob:
      be, td = dob; H = st.setdefault("uh", [np.zeros(n)]*60); up = st.get("up", np.zeros(n)); d_ = m - rg - 1.41*H[-40]; w = st.get("d1", d_); w = w + DT/(td + DT)*(d_ - w); st["d1"] = w; w0 = st.get("d0", d_); w0 = w0 + DT/(6. + DT)*(d_ - w0); st["d0"] = w0; x = x - be*(w - w0)
    u = ((1 - red*(1 - sz))*err*share + I + dd - rg + f + x)/2. + errf*np.clip(e/.3, -1, 1)*.05
    if dob: H.append(np.clip(u, -1, 1)); H.pop(0)
    return u, I
  return c
def prep(routes, lo=45, hi=62, plant=None, N=2500, bends=False, change=None):
  z = np.load(plant or ("plant_45_now.npz" if hi <= 64 else "plant_62_now.npz")); p, w = z["p"].copy(), float(z["w"])
  if change: p, w = change(p, w)
  W = N6.prep_laf(tuple("00000" + r for r in routes), lo, hi, (p, w), N=N, bends=bends); N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None))); return W
def brms(X, lo, hi, skip=500):
  X = np.asarray(X)[skip:]; f = np.fft.rfftfreq(len(X), DT); t = np.linspace(-1, 1, len(X)); X = X - (np.polynomial.polynomial.polyval(t, np.polynomial.polynomial.polyfit(t, X, 2))).T.reshape(X.shape) if X.ndim > 1 else X; F = np.fft.rfft(X, axis=0); F[(f < lo) | (f >= hi)] = 0; return np.std(np.fft.irfft(F, len(X), axis=0), 0)
def met(W, O): return dict(slow=N10.per_slow(W, O), quick=100*brms(O["ay"], .25, .7), fast=100*brms(O["ay"], .7, 3.), jit=N10.per_jit(O), wheel=100*brms(O["act"], .7, 3.), worst=N18.worst(W, O))
def row(nm, M, B=None):
  s = "%-46s" % nm
  for q in ("slow", "quick", "fast", "jit", "wheel", "worst"):
    s += " | %s %5.2f" % (q, np.median(M[q])) + ("" if B is None else " %+4.0f%% %2d/%d" % (100*(np.exp(np.mean(np.log((M[q] + 1e-6)/(B[q] + 1e-6)))) - 1), np.sum(M[q] > B[q]*1.01), len(M[q])))
  print(s, flush=True)
