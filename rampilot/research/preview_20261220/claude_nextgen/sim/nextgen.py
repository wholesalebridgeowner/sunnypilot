"""Next-generation candidates (PR #65, Dec 21): In-Flight Comp and slow-band correction, closed loop on the fitted truck
models with the camera law and recorded disturbances (loop.py). Real 4fd26a0 / v4 pose modules; Dec 7, 48cb508 and the
StarPilot Ram shaping as controller arithmetic. Adds the straight-road slow lane weave (0.06-0.24 Hz, cm)."""
import io, contextlib, sys, importlib.util, numpy as np
with contextlib.redirect_stdout(io.StringIO()): import ctl as CT
import loop, repo_mods
from loop import DT, PRE, mm
from gfx import gen, pose, quick
soft = repo_mods.soft; PS = np.vectorize(soft.p_scale); K, GAIN, ss = CT.K, CT.GAIN, CT.ss
def _mod(name, path):
  spec = importlib.util.spec_from_file_location("openpilot.selfdrive.controls.lib." + name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
old, v4m = _mod("pf_old", "pf_4fd26a0.py"), _mod("pf_v4", "pf_v4.py")

def band_rms(x, fs, lo=.06, hi=.24):
  n = np.arange(len(x)); x = x - np.polyval(np.polyfit(n, x, 1), n); f = np.fft.rfftfreq(len(x), 1/fs); s = np.abs(np.fft.rfft(x))**2/len(x)**2
  return np.sqrt(2*s[(f >= lo) & (f < hi)].sum())

def ifc_state(st, n):
  if "ifc" not in st: st["ifc"] = dict(h=[np.zeros(n)]*200, nd=np.zeros(n), d=np.zeros(n))
  return st["ifc"]

def inflight(st, n, delay, tau, gain):
  """In-Flight Comp: lateral acceleration still to come from torque this controller already sent. A first-order response
  (tau) to the sent torque (x gain, m/s^2 per unit), once without and once with the delay: the difference is what is on
  its way and not yet in the measurement."""
  S = ifc_state(st, n); a = DT/(tau + DT); dn = int(round(delay/DT))
  S["nd"] = S["nd"] + a*(gain*S["h"][-1] - S["nd"]); S["d"] = S["d"] + a*(gain*S["h"][-1 - dn] - S["d"])
  return S["nd"] - S["d"]

def remember(st, u):
  S = st["ifc"]; S["h"].append(u.copy()); S["h"].pop(0)

def pose_ctrl(mod, ifc=None, i_share=None, p_share=None, aligned=None, v4=False, soft_on=True):
  """4fd26a0 (mod=old) or v4 (v4=True) arithmetic around the real pose module; options:
     ifc=(alpha, delay, tau, gain, clip): add alpha x in-flight response to the measurement for P and I
     i_share: integral share (None = the module's push share); p_share: proportional share override
     aligned=(delay, fc): StarPilot-style setpoint, the request as of `delay` ago plus its filtered change"""
  def c(st, des, act, g, rg, v, I, frz, k):
    n = len(v)
    if "pf" not in st: st["pf"] = [mod.PoseFeedback() for _ in range(n)]
    P = st["pf"]
    shift = np.array([P[j].update(True, float(v[j]), float(act[j]/v[j]**2), float(g[j]/v[j]), True, False) for j in range(n)])
    share = np.array([P[j].push_share for j in range(n)]) if v4 else np.array([mod.push_share(float(x)) for x in v])
    m = act + shift*v**2; lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2
    sp = des
    if aligned:
      dl, fc = aligned; B = st.setdefault("buf", [des.copy()]*100); B.append(des.copy()); B.pop(0); exp = B[-1 - int(round(dl/DT))]
      jr = np.clip((des - exp)/dl, -2.5, 2.5); jf = st.get("jf", np.zeros(n)); jf = jf + DT/(1/(2*np.pi*fc) + DT)*(jr - jf); st["jf"] = jf; sp = exp + jf*dl
    mi = m
    if ifc:
      al, dl, tau, gn, cl = ifc; mi = m + np.clip(al*inflight(st, n, dl, tau, gn), -cl, cl)
    e_raw = des - m; e = sp - mi
    q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q; bd = ss(ss(q, des), des - rg); spd = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1)
    ff = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - K["BEND_START"], 0)*GAIN*spd, K["EXTRA_MAX"])
    err = e*(1 + lsf/v**2); ps = share if p_share is None else p_share; is_ = share if i_share is None else i_share
    I = np.where(frz, I, I + err*is_*.3*DT); pk = PS(e, v) if soft_on else 1.
    u = (pk*err*ps + I + des - rg + ff)/2. + np.clip(e_raw/.3, -1, 1)*.05
    if ifc: remember(st, np.clip(u, -1, 1))
    return u, I
  return c

def dec7_ctrl(ifc=None):
  """8c0f838 (Dec 7): stock PID on the wheel reading, no soft push-back, no bend extra; optional In-Flight Comp."""
  def c(st, des, act, g, rg, v, I, frz, k):
    n = len(v); lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; mi = act
    if ifc: al, dl, tau, gn, cl = ifc; mi = act + np.clip(al*inflight(st, n, dl, tau, gn), -cl, cl)
    e = des - mi; err = e*(1 + lsf/v**2); I = np.where(frz, I, I + err*.3*DT)
    u = (err + I + des - rg)/2. + np.clip((des - act)/.3, -1, 1)*.05
    if ifc: remember(st, np.clip(u, -1, 1))
    return u, I
  return c

def star_ctrl(delay=.36):
  """StarPilot fe2b7d2 generic torque policy for the Ram, re-expressed: delayed request + filtered change as setpoint
  (1 s buffer, 1.2 Hz jerk filter, +-2.5), kp 0.6, ki 0.35, feed-forward on the current request, Ram near-center
  feedback x(1-0.6 w) and friction x(1-0.48 w), w = speed(8-12 m/s) x demand(0.20-0.85) x error(0.25-0.65), friction on
  error + 0.22 x jerk beyond a 0.18 dead zone, integrator frozen while unwinding. Wheel reading as measurement."""
  def c(st, des, act, g, rg, v, I, frz, k):
    n = len(v); B = st.setdefault("buf", [des.copy()]*100); dn = int(np.clip(round(delay/DT), 1, 99)); exp = B[-dn]; B.append(des.copy()); B.pop(0)
    jr = np.clip((des - exp)/delay, -2.5, 2.5); jf = st.get("jf", np.zeros(n)); jf = np.clip(jf + DT/(1/(2*np.pi*1.2) + DT)*(jr - jf), -2.5, 2.5); st["jf"] = jf
    sp = exp + jf*delay; prev = st.get("psp", sp); unwind = ((sp - prev)/DT < -1.0) & (np.abs(sp) < .3); st["psp"] = sp
    lsf = (np.interp(v, [0, 10, 20, 30], [12, 10.5, 8, 5])/v)**2; e = (sp - act)*(1 + lsf/.6)
    dem = np.maximum(np.abs(des), np.abs(sp)); w = np.interp(v, [8, 12], [0, 1])*np.interp(dem, [.2, .85], [1, 0])*np.interp(np.abs(sp - act), [.25, .65], [1, 0])
    fb = 1 - .6*w; fs = 1 - .48*w; ee = e*fb; I = np.where(frz | unwind, I, I + ee*.35*DT)
    jz = np.sign(jf)*np.maximum(np.abs(jf) - .18*np.interp(np.abs(sp), [0, .18, .35], [1, 1, 0]), 0)
    fr = fs*.05*np.clip((e + .22*jz)/.3, -1, 1)
    return (.6*ee + I + des - rg)/2. + fr, I
  return c

def score_all(W, O, skip=500):
  q = quick(O["ay"]); s = CT.score(W, O)
  off = (W["off"][PRE:] - O["dy"])[skip:]; slow = np.median([band_rms(mm(off[:, j], 10)[::50], 2.0) for j in range(off.shape[1])])*100
  return dict(quick=q[0], drift=q[1], fast=q[2], push=s[1], lane=s[4], slow=slow, held=s[8], miss=s[9])

def show(nm, r): print("%-46s slow %5.2f | quick %.2f drift %.2f fast %.2f | pushes %4.1f | lane %.2f | held %.2f miss %.3f" % (
  nm, r["slow"], r["quick"], r["drift"], r["fast"], r["push"], r["lane"], r["held"], r["miss"]), flush=True)

def recorded(W): return dict(ay=W["ays"][PRE:], u=W["u"][PRE:], des=W["des"][PRE:], dy=np.zeros_like(W["res"]), act=W["act"][PRE:])

NOW = dict(d=.36, tau=.20, gain=1.8)
def variants(dly=.36, tau=.20, gain=1.8):
  f = (dly, tau, gain)
  return [
    ("Dec 7 (8c0f838)", lambda: dec7_ctrl()),
    ("48cb508", lambda: gen()),
    ("4fd26a0 (truck now)", lambda: pose(pose_ctrl(old))),
    ("v4 (7aefb8a22)", lambda: pose(pose_ctrl(v4m, v4=True))),
    ("StarPilot Ram shaping (re-expressed)", lambda: star_ctrl(dly)),
    ("4fd26a0 + full integral", lambda: pose(pose_ctrl(old, i_share=1.0))),
    ("4fd26a0 + IFC 0.5", lambda: pose(pose_ctrl(old, ifc=(.5, *f, .3)))),
    ("4fd26a0 + IFC 1.0", lambda: pose(pose_ctrl(old, ifc=(1., *f, .3)))),
    ("4fd26a0 + IFC 0.5 + full integral", lambda: pose(pose_ctrl(old, ifc=(.5, *f, .3), i_share=1.0))),
    ("4fd26a0 + IFC 1.0 + full integral", lambda: pose(pose_ctrl(old, ifc=(1., *f, .3), i_share=1.0))),
    ("4fd26a0 + aligned setpoint", lambda: pose(pose_ctrl(old, aligned=(dly, 1.2)))),
    ("Dec 7 + IFC 0.5", lambda: dec7_ctrl(ifc=(.5, *f, .3))),
    ("Dec 7 + IFC 1.0", lambda: dec7_ctrl(ifc=(1., *f, .3))),
  ]

if __name__ == "__main__":
  bands = {"dec7": ("Dec 7 truck, Dec 7 roads, 62-86 mph", ("00000433",), 62, 86, "plant_62_dec7.npz", .27),
           "now": ("winter truck, 12/17-12/18 roads, 62-86 mph", ("0000045d", "0000045f", "00000462"), 62, 86, "plant_62_now.npz", .36),
           "mid": ("winter truck, 45-62 mph", ("00000458", "0000045d", "0000045f", "00000462"), 45, 62, "plant_45_now.npz", .36)}
  for key in sys.argv[1:] or list(bands):
    nm, routes, lo, hi, pf, dly = bands[key]; z = np.load(pf)
    W = CT.prep(routes, lo, hi, (z["p"], float(z["w"])), N=3000, straight=.6)
    print("\n## %s: %d windows of 30 s, IFC delay %.2f s" % (nm, W["res"].shape[1], dly), flush=True)
    show("recorded", score_all(W, recorded(W)))
    for vn, mk in variants(dly):
      show(vn, score_all(W, loop.run(W, mk())))
