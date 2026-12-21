"""Close the gap to Dec 7: closed loop with the truck model fitted on Dec 7 vs after the tire change, then fixes on the new truck. Highway 62-86 mph."""
import io, contextlib, sys, numpy as np
with contextlib.redirect_stdout(io.StringIO()): import ctl as CT
import loop
from loop import DT, PRE, mm
K, GAIN, ss = CT.K, CT.GAIN, CT.ss
def gen(f=2., k0=.5, e0=.3, e1=.8, kfb=1., ki=.3, fric=.05, fthr=.3, meas="angle", btau=3., bend=True):
  def c(st, des, act, g, rg, v, I, frz, k):
    m = act
    if meas == "mix":
      b = st.get("b2"); b = (act - g) if b is None else b + DT/(btau + DT)*((act - g) - b); st["b2"] = b; m = g + b
    lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; e = des - m; ff = 0.
    if bend:
      q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q; bd = ss(ss(q, des), des - rg); sp = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1)
      ff = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - K["BEND_START"], 0)*GAIN*sp, K["EXTRA_MAX"])
    kk = k0 + (1 - k0)*np.clip((np.abs(e) - e0)/max(e1 - e0, 1e-6), 0, 1); kk = 1 - (1 - kk)*np.clip((v - 18.)/2., 0, 1)
    err = e*(1 + lsf/v**2); I = np.where(frz, I, I + err*ki*kfb*DT); return (kfb*kk*err + I + des - rg + ff)/f + np.clip(e/fthr, -1, 1)*fric, I
  return c
def quick(ay, skip=500, N=1500, step=750):
  f = np.fft.rfftfreq(N//10, .1); P = 0; n = 0
  for j in range(ay.shape[1]):
    for i in range(skip, ay.shape[0] - N + 1, step):
      a = mm(ay[i:i+N, j], 10)[::10]; a = a - np.polyval(np.polyfit(np.arange(len(a)), a, 2), np.arange(len(a))); P = P + np.abs(np.fft.rfft(a*np.hanning(len(a))))**2; n += 1
  s = lambda lo, hi: np.sqrt(P[(f >= lo) & (f < hi)].sum()/n)
  return s(.25, .7), s(.05, .15), s(.7, 1.5)
def show(nm, W, O):
  q = quick(O["ay"]); s = CT.score(W, O); print("%-52s quick %.2f | drift %.2f fast %.2f | pushes>=.3 %4.1f | lane %.2f | bend held %.2f miss %.3f" % (nm, q[0], q[1], q[2], s[1], s[4], s[8], s[9]), flush=True)
def swap(W, z): V = dict(W); V["p"] = z["p"]; V["w"] = float(z["w"]); return V
rec = lambda W: dict(ay=W["ays"][PRE:], u=W["u"][PRE:], des=W["des"][PRE:], dy=np.zeros_like(W["res"]), act=W["act"][PRE:])
def pose(c, hold=5, extra=3):
  """feed the controller livePose-like turning: new value every hold ticks, extra ticks late (on top of loop's 5)"""
  def w(st, des, act, g, rg, v, I, frz, k):
    q = st.setdefault("q", [g]*(extra + 1)); q.append(g); q.pop(0)
    if k % hold == 0 or "h" not in st: st["h"] = q[0]
    return c(st, des, act, st["h"], rg, v, I, frz, k)
  return w
def pl(z, K=1., d=0, s=1., F=1.): p = z["p"].copy(); p[0] *= K; p[1] += d; p[2] *= s; p[3] *= F; return dict(p=p, w=z["w"])
def gyro_only(**kw):
  c = gen(**kw)
  def w(st, des, act, g, rg, v, I, frz, k): return c(st, des, g, g, rg, v, I, frz, k)
  return w
