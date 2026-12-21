"""The driver's own steering against RamPilot on the same road. 20 s windows, straight, no lane change or blinker near, 63-85 mph."""
import sys, numpy as np, time, math
def mm(x, n):
  x = np.asarray(x, float); c = np.cumsum(np.concatenate([[0], np.pad(x, (n//2, n-1-n//2), "edge")])); return (c[n:] - c[:-n])/n
def band(x, lo, hi, fs):
  F = np.fft.rfft((x - np.linspace(x[:20].mean(), x[-20:].mean(), len(x)))); f = np.fft.rfftfreq(len(x), 1/fs); F[(f < lo) | (f >= hi)] = 0; return np.fft.irfft(F, len(x))
def legs(x, d):
  piv = []; hi = lo = (0, x[0]); dirn = 0
  for i, v in enumerate(x):
    if v > hi[1]: hi = (i, v)
    if v < lo[1]: lo = (i, v)
    if dirn >= 0 and hi[1] - v >= d: piv.append(hi); dirn = -1; lo = hi = (i, v)
    elif dirn <= 0 and v - lo[1] >= d: piv.append(lo); dirn = 1; hi = lo = (i, v)
  piv.append(hi if dirn > 0 else lo); return [(p[0], q[0], abs(q[1]-p[1])) for p, q in zip(piv, piv[1:]) if abs(q[1]-p[1]) >= d]
class D:
  def __init__(s, r):
    z = np.load(f"../q/inc_{r}.npz"); a = z["data"]; C = {c: i for i, c in enumerate(z["cols"])}; s.g = lambda n: a[:, C[n]]; s.t = s.g("t"); s.off = np.nanmedian(s.g("wall") - s.t) - 21600
    s.sod = (s.t + s.off) % 86400; s.v = s.g("v"); s.lat = s.g("lat") > .5; s.o = -(s.g("yl") + s.g("yr"))/2   # truck right of the lane's centre, m
    s.ay = s.g("yaw")*s.v; s.ang = s.g("angle"); k = np.isfinite(s.ay) & np.isfinite(s.ang) & (s.v > 20); s.ay = s.ay*np.sign(np.corrcoef(s.ay[k], s.ang[k])[0, 1])
    bl = (s.g("lblink") > .5) | (s.g("rblink") > .5) | (s.g("lc") > .5); near = np.zeros(len(a) + 1); on = np.flatnonzero(np.diff(np.concatenate([[0], bl.astype(int)])) == 1); offi = np.flatnonzero(np.diff(np.concatenate([bl.astype(int), [0]])) == -1)
    b = np.zeros(len(a), bool)
    for i, j in zip(on, offi): b[max(i-300, 0):j+900] = True
    jump = np.abs(np.diff(s.o, prepend=s.o[0])) > 1.0
    for i in np.flatnonzero(jump): b[max(i-300, 0):i+500] = True
    s.bad = b | (np.diff(s.t, prepend=s.t[0]) > .1) | (np.minimum(s.g("pl"), s.g("pr")) < .5) | ~np.isfinite(s.o) | ~np.isfinite(s.ay) | (s.g("brake") > .5)
hms = lambda x: time.strftime("%H:%M:%S", time.gmtime(x))
def windows(d, mode, t0, t1, vlo=28., vhi=38., N=2000, step=1000, straight=.25):
  want = ~d.lat if mode == "hand" else d.lat & ~(d.g("pressed") > .5); ok = want & ~d.bad & (d.v > vlo) & (d.v < vhi) & (d.sod >= t0) & (d.sod < t1); c = np.concatenate([[0], np.cumsum(~ok)]); slow = mm(np.nan_to_num(d.ay), 800); cs = np.concatenate([[0], np.cumsum(np.abs(slow) > straight)]); out = []; i = 0
  while i + N < len(ok):
    if c[i+N] == c[i] and cs[i+N] - cs[i] < N*.1: out.append(i); i += step
    else: i += 50
  return out
def stats(d, W, N=2000):
  R = []
  for i in W:
    k = slice(i, i+N); o = mm(d.o[k], 30)[::10]; ay = d.ay[k][::5]; ang = d.ang[k]; a10 = ang[::10]; hp = o - np.polyval(np.polyfit(np.arange(len(o)), o, 1), np.arange(len(o)))
    vel = np.gradient(mm(o, 5), .1); ls = legs(o, .05); wl = legs(a10, .3); jerk = np.gradient(band(ay, .05, 2., 20), .05); tq = d.g("eps")[k]
    R.append((o.mean(), np.std(hp), np.ptp(o), np.std(vel), len(ls)*3, np.median([x[2] for x in ls]) if ls else 0, len(wl)*3, np.median([x[2] for x in wl]) if wl else 0, 100*np.mean(np.abs(np.diff(ang[::20])) < .05), np.std(band(ay, .1, .5, 20)), np.std(band(ay, .5, 2., 20)), np.std(jerk), np.std(d.g("drv")[k]), d.v[k].mean()*2.237, np.std(band(d.g("eps")[k][::10], .1, 2., 10))))
  return np.array(R)
L = ["sits right of centre m", "lane wander (std) m", "lane range in 20 s m", "drift speed m/s", "lane swings >=5cm /min", "swing size m", "wheel moves >=.3deg /min", "move size deg", "wheel still % of time", "side accel slow .1-.5Hz", "side accel fast .5-2Hz", "side jerk m/s3", "hand torque (std)", "mph", "motor torque swing"]
if __name__ == "__main__":
  H = lambda s: sum(int(x)*m for x, m in zip(s.split(":"), (3600, 60, 1)))
  rows = [("YOU   12/17 8:35-8:48", "00000459", "hand", "8:34:56", "8:48:04"), ("RAM   12/16 same road", "00000456", "ram", "8:03:51", "8:16:08"), ("RAM   44d   same road", "0000044d", "ram", "8:01:59", "8:15:27"), ("RAM   12/16 evening", "00000458", "ram", "17:35:00", "18:18:46"), ("YOU   other drives 456", "00000456", "hand", "7:00:00", "9:30:00"), ("YOU   other 458", "00000458", "hand", "17:30:00", "18:19:00")]
  T = []
  for lab, r, mode, a, b in rows:
    d = D(r); W = windows(d, mode, H(a), H(b)); S = stats(d, W) if W else np.zeros((0, len(L))); T.append((lab, S)); print(lab, "windows", len(W))
  print("%-28s" % "median over windows", "".join("%12s" % t[0][:11] for t in T))
  for j, l in enumerate(L): print("%-28s" % l, "".join("%12.3f" % (np.median(t[1][:, j]) if len(t[1]) else np.nan) for t in T))
