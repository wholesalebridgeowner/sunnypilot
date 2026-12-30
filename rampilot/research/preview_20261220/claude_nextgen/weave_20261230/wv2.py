"""Closed loop with the camera's measured reaction per look-ahead time (law.py), 2346cfd arithmetic + options.
TUNE / HELD drives fixed 12/30 before any score. des' = des + clip(des_T - des_.45, +-cap) below 62 mph (fading out by 65)."""
import glob, pickle
from wv import *
from base import D, windows
TUNE, HELD = ("458", "472", "474", "47a"), ("462", "46f", "475", "476", "480", "483", "485", "486")
HT = (.45, .6, .7, .8, .9, 1., 1.25, 1.5)
def laws(lag=.05, lo=45, only=None):
  Z = [np.load(f) for f in sorted(glob.glob("../weave/law_*_ram_%d.npz" % lo)) if only is None or os.path.basename(f).split("_")[1] in only]; X = np.concatenate([z["X"] for z in Z if z["X"].ndim == 3]); w = Z[0]["w"]; L = {}
  for m, h in enumerate((0,) + HT):
    ok = np.isfinite(X[:, 5+m].real).all(1); e = np.exp(-w*lag); A = np.stack([X[ok, 0].ravel(), X[ok, 1].ravel()] + [(X[ok, q]*e).ravel() for q in (2, 3, 4)], 1); b = X[ok, 5+m].ravel(); c = np.linalg.lstsq(np.r_[A.real, A.imag], np.r_[b.real, b.imag], rcond=None)[0]; L[h] = np.array([c[2], -c[3], -c[4]])
  return L     # (+lane accel, +sideways speed back, +offset back) in the loop's own signs
def plan_T(r, d):
  Z = [np.load(f) for f in sorted(glob.glob("../q/plans/%s_*.npz" % r))]; Z = [q for q in Z if len(q["t"])]; T = np.concatenate([q["t"] for q in Z]); Kp = np.concatenate([q["k"] for q in Z]); o = np.argsort(T); T, Kp = T[o], Kp[o]; TI = (10*(np.arange(33)/32)**2)[:Kp.shape[1]]
  psi = np.concatenate([np.zeros((len(Kp), 1)), np.cumsum((Kp[:, 1:] + Kp[:, :-1])/2*np.diff(TI), 1)], 1); DK = np.array([[2*np.interp(h, TI, q)/h for h in HT] for q in psi]) - Kp[:, :1]; j = np.clip(np.searchsorted(T, d.t, "right") - 1, 0, len(T) - 1); X = DK[j]*np.nan_to_num(d.v)[:, None]**2
  X = X*(np.sign(np.nansum(X[:, 0]*np.nan_to_num(d.g("des")))) or 1); X[(d.t - T[j]) > .3] = np.nan; return X
def prep2(routes, lo=45, hi=62, N=2500, bends=False, straight=.6, plant="plant_45_now.npz"):
  idx = []; w0 = loop.windows; w1 = NG5.bend_windows
  def cap(fn):
    def g(d, *a, **k):
      out = fn(d, *a, **k); X = plan_T(cap.r[0], d); cap.r.pop(0); ok = [i for i in out if np.isfinite(X[i:i+N+PRE]).all() and (FILT is None or FILT(d, i, N+PRE))]; idx.extend(X[i:i+N+PRE] for i in ok); return ok
    return g
  cap.r = list(routes); loop.windows = cap(w0); NG5.bend_windows = cap(w1)
  try: z = np.load(plant); W = N6.prep_laf(tuple("00000" + r for r in routes), lo, hi, (z["p"].copy(), float(z["w"])), N=N, straight=straight, bends=bends)
  finally: loop.windows = w0; NG5.bend_windows = w1
  X = np.array(idx); W["dT"] = np.moveaxis(X - X[:, :, :1], 0, 2)      # time x horizon x piece
  if len(W["laf"]) != X.shape[0]: raise SystemExit("windows out of step %s %s" % (len(W["laf"]), X.shape))
  W["gain"] = float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None)); N6.set_gain(W["gain"]); return W
import nextgen5 as NG5
FILT = None
def faint_mode():
  """Pieces the other sets throw away: a lane line below 50 % confidence for more than a tenth of the time."""
  import base; global FILT; i0 = base.D.__init__
  def init(s, r):
    i0(s, r); weak = np.minimum(s.g("pl"), s.g("pr")) < .5; bl = (s.g("lblink") > .5) | (s.g("rblink") > .5) | (s.g("lc") > .5); b = np.zeros(len(bl), bool); on = np.flatnonzero(np.diff(np.r_[0, bl.astype(int)]) == 1); of = np.flatnonzero(np.diff(np.r_[bl.astype(int), 0]) == -1)
    for a, c in zip(on, of): b[max(a-300, 0):c+900] = True
    s.o = np.interp(np.arange(len(s.o)), np.flatnonzero(np.isfinite(s.o)), s.o[np.isfinite(s.o)]); s.weak = weak
    s.bad = b | (np.diff(s.t, prepend=s.t[0]) > .1) | ~np.isfinite(s.ay) | (s.g("brake") > .5)
  base.D.__init__ = init; FILT = lambda d, i, n: d.weak[i:i+n].mean() > .1
LAW = laws()
def run2(W, ctrl, T=None, var=None, law=1., lag=6, LAW=None, ahead=1.):
  LAW = LAW or globals()["LAW"]
  var = var or {}; p = W["p"].copy(); w = W["w"]*var.get("play", 1.); K_, dd, s, Fm, B_ = p; K0 = K_; K_ = K_*var.get("K", 1.); dd = int(round(dd + 100*var.get("delay", 0.))); Fm = Fm*var.get("F", 1.); n, N = W["res"].shape; u, rg = W["u"], W["rg"]
  h_i = HT.index(T) if T else 0; L0 = LAW[0]*law; dL = (LAW[T] - LAW[.45])*law*ahead if T else np.zeros(3); res = W["res"]
  if var: # same outside pushes, other truck: what the changed truck would have done under the recorded torque is not known; keep the fitted residual
    pass
  x = W["ays"][PRE] - res[0]; z = np.clip(K_*u[PRE-min(dd, PRE-1)] - (x - rg[PRE]) - W["c"], -Fm, Fm)/s; sent = u[PRE-1].copy(); H = [u[max(PRE-dd-1+j, 0)] for j in range(dd+1)]; pl = W["act"][PRE].copy(); I = W["i0"].copy(); frz = np.zeros(N, bool); st = {}; c_ = W["c"] + (K_ - K0)*u[PRE:].mean(0)
  zero = np.zeros(N); dh, dy = zero.copy(), zero.copy(); buf = [(zero, zero, zero)]*lag; gy = [W["ays"][PRE]]*5; O = {k: np.empty((n, N)) for k in ("ay", "u", "sent", "des", "dy", "act")}; ay = W["ays"][PRE].copy(); da = zero
  for k in range(n):
    t = PRE + k; a, h, y = buf.pop(0); v = W["v"][t]; des = W["des"][t] + L0[0]*a + L0[1]*h + L0[2]*y; st["delta"] = W["dT"][t, h_i] + dL[0]*a + dL[1]*h + dL[2]*y; pl = np.clip(pl, ay - w, ay + w); act = W["act"][t] + pl - W["playrec"][k]
    gy.append(ay + W["noise"][k]); g = gy.pop(0); req, I = ctrl(st, des, act, g, rg[t], v, I, frz, k); req = np.clip(req, -1, 1)
    if k % 2 == 0: new = np.round(req*350); last = np.round(sent*350); sent = np.clip(new, last-6, last+6)/350
    frz = np.abs(req - sent) > 1e-2; H.append(sent); H.pop(0); e = K_*H[0] - (x - rg[t]) - c_ - s*z; dx = e/B_; z = z + dx*(1 - np.clip(z*np.sign(dx)*s/Fm, -1, 1))*DT; x = x + dx*DT; ay = x + res[k]
    da = ay - W["ays"][t]; dh = dh - da*DT; dy = dy + dh*DT; buf.append((da, dh, dy))
    for q, val in (("ay", ay), ("u", req), ("sent", sent), ("des", des), ("dy", dy), ("act", act)): O[q][k] = val
  return O
def ctl2(cap=0., ff=None, fade=None, **kw):
  """fade=(lo, hi, tau): straight-road weight, 1 below lo and 0 above hi m/s2 of the request (held for tau s after a bend); scales the look-ahead and brings the small push back to .8."""
  k0 = kw.get("k0", .8)
  def c(st, des, act, g, rg, v, I, frz, k):
    w = 1.
    if fade:
      lo, hi, tau = fade; q = st.get("bq", np.abs(des)); a = np.abs(des); q = np.maximum(a, q + DT/(tau + DT)*(a - q)); st["bq"] = q; w = np.clip((hi - q)/(hi - lo), 0, 1)
    d2 = des + w*np.clip(st["delta"], -cap, cap)*(1 - N17.ramp(v, 27.7, 29.)) if cap else des
    return ctl(ff=ff, **{**kw, "k0": .8 + (k0 - .8)*w})(st, d2, act, g, rg, v, I, frz, k)
  return c
def get(name, **kw):
  f = "../weave/W_%s.pkl" % name
  if not os.path.exists(f): pickle.dump(prep2(**kw), open(f, "wb"))
  W = pickle.load(open(f, "rb")); N6.set_gain(W["gain"]); return W
