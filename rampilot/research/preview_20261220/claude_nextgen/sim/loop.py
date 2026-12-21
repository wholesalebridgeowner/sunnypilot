"""Closed loop: truck model of plant2.py, the real controller's arithmetic, the camera's law (measured while the driver steered), and everything the truck model does not explain added back from the recording."""
import sys, numpy as np, base
from base import D, windows, mm, legs
import plant2 as P2
DT = .01; PRE = 60; G = 9.81
def prep(rs, lo, hi, plant, N=3000, straight=1.2):
  U, RG, AY, ACT, DES, V, I0, TX, OFF = [[] for _ in range(9)]
  for r in rs:
    d = D(r); s = np.sign(np.corrcoef(np.nan_to_num(d.ay)[d.v > 20], d.g("act")[d.v > 20])[0, 1]); cr = np.zeros(len(d.v)); yr = d.g("yaw")*d.v; cs = np.sign(np.corrcoef(np.nan_to_num(yr)[d.v > 20], d.g("act")[d.v > 20])[0, 1])
    for i in windows(d, "ram", 0, 86400, lo/2.237, hi/2.237, N + PRE, N, straight):
      k = slice(i, i+N+PRE)
      for L, x in ((U, -d.g("sent")), (RG, d.g("roll")*G), (AY, cs*yr), (ACT, d.g("act")), (DES, d.g("des")), (V, d.v), (OFF, d.o)): L.append(x[k])
      I0.append(d.g("i")[i+PRE])
  W = dict(u=np.array(U).T, rg=np.array(RG).T, ay=np.array(AY).T, act=np.array(ACT).T, des=np.array(DES).T, v=np.array(V).T, off=np.array(OFF).T, i0=np.array(I0)); p, w = plant; n = N
  AYs = np.apply_along_axis(lambda q: mm(q, 15), 0, W["ay"]); W["ays"] = AYs; c = (p[0]*W["u"][PRE:] - (AYs[PRE:] - W["rg"][PRE:])).mean(0)
  for _ in range(3): X = P2.sim(p, W["u"], W["rg"], AYs[PRE], c, n); c = c + (X - AYs[PRE:]).mean(0)*(1 + p[2]*.0)
  X = P2.sim(p, W["u"], W["rg"], AYs[PRE], c, n); W["res"] = AYs[PRE:] - X; W["noise"] = (W["ay"] - AYs)[PRE:]; W["c"] = c; W["p"] = p; W["w"] = w; W["playrec"] = P2.play(AYs[PRE:], w, W["act"][PRE]); W["bias"] = (AYs[PRE:] - W["act"][PRE:]).mean(0); return W
def run(W, ctrl, kh=1.1, ky=.5, lag=6, kick=None):
  p, n, N = W["p"], len(W["res"]), W["res"].shape[1]; K, dd, s, Fm, B = p; dd = int(round(dd)); u, rg = W["u"], W["rg"]
  x = W["ays"][PRE] - W["res"][0]; z = np.clip(K*u[PRE-dd] - (x - rg[PRE]) - W["c"], -Fm, Fm)/s; sent = u[PRE-1].copy(); H = [u[PRE-dd-1+j] for j in range(dd+1)]; pl = W["act"][PRE].copy(); I = W["i0"].copy(); frz = np.zeros(N, bool); st = {}
  dh = np.zeros(N); dy = np.zeros(N); buf = [(dh, dy)]*lag; gy = [W["ays"][PRE]]*5; O = {k: np.empty((n, N)) for k in ("ay", "u", "des", "dy", "act")}; ay = W["ays"][PRE].copy()
  for k in range(n):
    t = PRE + k; h, y = buf.pop(0); v = W["v"][t]; des = W["des"][t] + kh*h + ky*y; pl = np.clip(pl, ay - W["w"], ay + W["w"]); act = W["act"][t] + pl - W["playrec"][k]
    gy.append(ay + W["noise"][k]); g = gy.pop(0)
    req, I = ctrl(st, des, act, g, rg[t], v, I, frz, k); req = np.clip(req, -1, 1)
    if k % 2 == 0: new = np.round(req*350); last = np.round(sent*350); sent = np.clip(new, last-6, last+6)/350
    frz = np.abs(req - sent) > 1e-2; H.append(sent); H.pop(0)
    e = K*H[0] - (x - rg[t]) - W["c"] - s*z; dx = e/B
    if kick is not None: dx = dx + kick(k)
    z = z + dx*(1 - np.clip(z*np.sign(dx)*s/Fm, -1, 1))*DT; x = x + dx*DT; ay = x + W["res"][k]
    da = ay - W["ays"][t]; dh = dh - da*DT; dy = dy + dh*DT; buf.append((dh, dy))
    for q, val in (("ay", ay), ("u", req), ("des", des), ("dy", dy), ("act", act)): O[q][k] = val
  return O
def base_ctrl(f=2., kp=1., ki=.3, fric=.05, meas="angle", tau=0., thr=.3, desf=0.):
  """meas: angle = as on the truck; gyro = the truck's own turning from the motion sensor; mix = angle for the slow part, gyro for the fast part"""
  def c(st, des, act, g, rg, v, I, frz, k):
    lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2
    if meas == "angle": m = act
    else:
      gf = st.get("g", g); gf = gf + DT/(tau + DT)*(g - gf) if tau else g; st["g"] = gf; b = st.get("b"); b = (act - g) if b is None else b + DT/(5. + DT)*((act - g) - b); st["b"] = b; m = gf + b if meas == "mix" else gf
    dd = des
    if desf: q = st.get("d", des); q = q + DT/(desf + DT)*(des - q); st["d"] = q; dd = q
    err = (dd - m)*(1 + lsf/v**2); fr = np.clip((dd - m)/thr, -1, 1)*fric; I = np.where(frz, I, I + err*ki*DT); return (kp*err + I + dd - rg)/f + fr, I
  return c
def score(W, O, skip=500):
  ay = np.apply_along_axis(lambda q: mm(q, 15), 0, O["ay"])[skip::5]; T = (len(ay)*.05/60)*ay.shape[1]; t = np.linspace(-1, 1, len(ay)); pf = lambda x: x - np.polynomial.legendre.legval(t, np.polynomial.legendre.legfit(t, x, 4)).T if x.ndim > 1 else x
  a = pf(ay); cnt = [sum(sum(1 for p, q, s in legs(a[:, j], x) if q - p < 80) for j in range(a.shape[1]))/T for x in (.2, .3, .45)]
  off = W["off"][PRE:] - O["dy"]; off = np.apply_along_axis(lambda q: mm(q, 30), 0, off)[skip::10]; R = np.ptp(off[:200], 0)
  u = pf(O["u"][skip::5]); d = pf(O["des"][skip::5]); tr = np.abs(O["des"]) > .5; tq = sum(sum(1 for p, q, s in legs(u[:, j], .15) if q - p < 40) for j in range(u.shape[1]))/T
  return cnt + [np.median(a.std(0)), np.median(R), np.percentile(R, 90), u.std(), tq, np.median((O["ay"]/O["des"])[tr]) if tr.sum() > 300 else np.nan, np.sqrt(np.mean((O["des"]-O["ay"])[skip:]**2))]
HEAD = "side pushes/min >=.2 >=.3 >=.45 | typical | lane range 20 s med/worst | torque swing, fast torque swings/min | bend held | miss"
def line(n, s): print("%-44s %5.1f %5.1f %5.1f | %.3f | %.2f %.2f | %.3f %5.1f | %.2f | %.3f" % (n, *s), flush=True)
if __name__ == "__main__":
  for lab, f, rs, lo, hi in (("62-86 mph", "plant_62.npz", ("00000456", "00000458", "00000459"), 62, 86), ("45-62 mph", "plant_45.npz", ("00000456", "00000458", "00000459"), 45, 62)):
    z = np.load(f); W = prep(rs, lo, hi, (z["p"], float(z["w"]))); print("\n## %s: %d pieces of 30 s, builds with the current strength\n%-44s %s" % (lab, W["res"].shape[1], "", HEAD)); L = dict(ay=W["ays"][PRE:], u=W["u"][PRE:], des=W["des"][PRE:], dy=np.zeros_like(W["res"]), act=W["act"][PRE:]); line("recorded", score(W, L))
    for n, c in (("simulated, as on the truck now", base_ctrl()), ("motion sensor instead of wheel reading", base_ctrl(meas="gyro")), ("slow part wheel, fast part motion sensor", base_ctrl(meas="mix")), ("mix, push-back x1.5", base_ctrl(meas="mix", kp=1.5)), ("mix, push-back x2", base_ctrl(meas="mix", kp=2.)), ("mix, push-back x3", base_ctrl(meas="mix", kp=3.)), ("mix x2, stick help .10", base_ctrl(meas="mix", kp=2., fric=.10)), ("mix x1, stick help .10", base_ctrl(meas="mix", fric=.10)), ("mix x1, stick help .13 narrow", base_ctrl(meas="mix", fric=.13, thr=.15)), ("wheel reading, push-back x.5", base_ctrl(kp=.5)), ("wheel reading, push-back x2", base_ctrl(kp=2.)), ("wheel reading, request smoothed .3 s", base_ctrl(desf=.3)), ("mix x2, request smoothed .3 s", base_ctrl(meas="mix", kp=2., desf=.3))): line(n, score(W, run(W, c)))
