"""Free-running closed loop of a limit event: fitted truck (hard steering), fitted camera reaction, 2346cfd controller arithmetic, the real 6-per-50Hz step limit and cap.
Nothing from the recording is fed in after the start except speed, bank and the fitted road. + = right."""
import sys, os, io, contextlib, numpy as np
RD = os.path.dirname(os.path.abspath(__file__)) + "/"
import ev, repo_mods
B = repo_mods.bend; DT = .01; KB = dict(tau=B.BEND_TAU, start=B.BEND_START, mx=B.EXTRA_MAX, v=B.BLEND_V)
ss = lambda a, b: np.where(a*b <= 0, 0, np.sign(a)*np.minimum(np.abs(a), np.abs(b)))
HZ = np.array([.25, .5, .8, 1.1, 1.5, 2., 2.5])
class Ctl:
  """k_mid: small-error push share at 45-55 mph (2346cfd .8, 0846846 1.0); share: push share (.78 / 1.0)."""
  def __init__(s, k=.8, share=.78, f=1.97, gain=0., fix=None): s.k, s.share, s.f, s.gain, s.fix, s.st = k, share, f, gain, fix, {}
  def __call__(s, plan, meas, rg, v, I, frz, sent):
    des = plan[1]; e = des - meas; lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; err = e*(1 + lsf/v**2)*s.share
    q = s.st.get("q", des); q = q + DT/(KB["tau"] + DT)*(des - q); s.st["q"] = q; bd = ss(ss(q, des), des - rg); sp = np.clip((v - KB["v"][0])/(KB["v"][1] - KB["v"][0]), 0, 1)
    ff = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - KB["start"], 0)*s.gain*sp, KB["mx"]); I = np.where(frz, I, np.clip(I + err*.3*DT, -2, 2)); k0 = s.k + (1 - s.k)*np.clip((np.abs(e) - .3)/.5, 0, 1)
    fb = k0*err; raw = (fb + I + des - rg + ff)/s.f + np.clip(e/.3, -1, 1)*.05; out = np.clip(raw, -1, 1)
    if s.fix: out = s.fix(s.st, out, raw, fb/s.f, plan, sent, s.f)
    return out, I
def run(name, mk, var=None, t0=-3., t1=12., N=1, law_scale=1., lat=0., tag=""):
  """var: dict of plant multipliers K, delay add (s), law gain arrays of length N."""
  E = ev.load(name); L = np.load(RD + "law_%s%s.npz" % (name, tag)); seed = min((np.load(RD + "p_%s_%d.npz" % (name, s)) for s in (1, 2, 3) if os.path.exists(RD + "p_%s_%d.npz" % (name, s))), key=lambda z: float(z["j"]))["p"]; var = var or {}
  one = np.ones(N); K, d, s, Fm, Bq, c, rs = [q*one for q in seed]; K = K*var.get("K", 1.); d = np.round(d + 100*np.asarray(var.get("delay", 0.))*one).astype(int); Fm = Fm*var.get("Fm", 1.); lg = var.get("law", 1.)*one; rsh = var.get("road", 0.)*one
  t = E["t"]; i0 = np.searchsorted(t, t0); n = np.searchsorted(t, t1) - i0; u, rg = E["u"], E["rg"]; ay = ev.mm(E["ay"], 15); off = ev.mm(E["off"], 25); vyr = np.gradient(ev.mm(off, 25), .01)
  x = ay[i0]*one; z = np.clip(K*u[i0 - d] - (x - rs*rg[i0]) - c, -Fm, Fm)/s; H = np.empty((n + 80, N)); H[:80] = u[i0-80:i0, None]; J = np.arange(N); dm = np.minimum(d, 79); sent = u[i0]*one; vy, y = vyr[i0]*one, off[i0]*one; I = -E["i"][i0]*one if np.corrcoef(E["p"], E["des"] - E["act"])[0, 1] < 0 else E["i"][i0]*one
  ctl = mk(); frz = np.zeros(N, bool); O = {k: np.empty((n, N)) for k in ("ay", "sent", "req", "des", "off")}; buf = [(x, vy, y)]*(1 + int(round((lat + .0)/DT)))
  tt = t[i0:i0+n, None] + rsh[None]; RH = [np.interp(tt + h, L["kn"], L["R"]) for h in HZ]; R0 = np.interp(tt, L["kn"], L["R"]); Cc = L["c"]
  for k in range(n):
    q = i0 + k; v = E["v"][q]; xm, vm, ym = buf[0]
    plan = [RH[i][k] + lg*(Cc[i, 0]*(xm - R0[k]) + Cc[i, 1]*vm + Cc[i, 2]*ym) for i in range(len(HZ))]
    req, I = ctl(plan, x, rg[q], v, I, frz, sent)
    if k % 2 == 0: sent = np.clip(np.round(req*350), np.round(sent*350) - 6, np.round(sent*350) + 6)/350
    frz = np.abs(req - sent) > 1e-2; H[80 + k] = sent; ud = H[80 + k - dm, J]
    e = K*ud - (x - rs*rg[q]) - c - s*z; dx = np.clip(e/Bq, -8, 8); z = z + dx*(1 - np.clip(z*np.sign(dx)*s/Fm, -1, 1))*DT; x = x + dx*DT; vy = vy + (x - R0[k])*DT; y = y + vy*DT; buf.append((x, vy, y)); buf.pop(0)
    for kk, val in (("ay", x), ("sent", sent), ("req", req), ("des", plan[1]), ("off", y)): O[kk][k] = val
  rec = dict(ay=ay[i0:i0+n], sent=u[i0:i0+n], req=E["req"][i0:i0+n], des=E["des"][i0:i0+n], off=off[i0:i0+n]); return t[i0:i0+n], O, rec
def peaks(t, o, a=0.): m = t > a; return 100*o[m].min(0), 100*o[m].max(0)
if __name__ == "__main__":
  name = sys.argv[1]; t, O, R = run(name, lambda: Ctl(), t0=float(sys.argv[2]), t1=float(sys.argv[3]))
  print("   t  | des  rec/sim | sent rec/sim | accel rec/sim | offset cm rec/sim (+right)")
  for x in np.arange(t[0], t[-1], .5): j = np.searchsorted(t, x); print("%5.1f | %5.2f %5.2f | %4.0f %4.0f | %5.2f %5.2f | %4.0f %4.0f" % (t[j], R["des"][j], O["des"][j, 0], 350*R["sent"][j], 350*O["sent"][j, 0], R["ay"][j], O["ay"][j, 0], 100*R["off"][j], 100*O["off"][j, 0]))
