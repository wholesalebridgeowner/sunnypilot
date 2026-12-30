"""Every 25 s stretch at 45-62 mph on a held-back drive with steering on, hands off, no lane change, one after the other: no pick by lane lines, straightness or bends."""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv2
from wv2 import *
from real import real
r, kind = ARG; wv2.faint_mode(); wv2.FILT = None; info = []
def pick(d, *a, **k):
  L = 2500 + PRE; ok = d.lat & ~(d.g("pressed") > .5) & ~d.bad & (d.v > 45/2.23694) & (d.v < 62/2.23694) & np.isfinite(d.ay) & np.isfinite(np.nan_to_num(d.g("des"), nan=np.nan)); c = np.r_[0, np.cumsum(~ok)]; out = []; i = 0
  while i + L < len(ok):
    if c[i+L] == c[i]: out.append(i); info.append((np.mean(np.minimum(d.g("pl"), d.g("pr"))[i:i+L] < .5), np.mean(np.abs(d.g("des")[i:i+L]) > .35))); i += 2500
    else: i += 50
  return out
loop.windows = pick; W = prep2((r,), lo=45, plant="plant_45_now.npz" if kind == "now" else "../weave/P_%s.npz" % kind); LH = laws(only=HELD)
if len(info) != W["res"].shape[1]: print(r, "note: %d picked, %d with a complete camera path" % (len(info), W["res"].shape[1]))
a, b = run2(W, pose(ctl2()), LAW=LH), run2(W, pose(real()), T=.9, LAW=LH); A, B = met(W, a), met(W, b); s = lambda O: brms(O["ay"], .06, .24); pk = lambda O: np.nanmax(np.abs(W["off"][PRE:] - O["dy"]), 0)*100
np.savez("../weave/wh_%s_%s.npz" % (kind, r), A=np.array([A["slow"], s(a), A["quick"], A["jit"], pk(a)]), B=np.array([B["slow"], s(b), B["quick"], B["jit"], pk(b)]), info=np.array(info)[:W["res"].shape[1]] if len(info) else np.zeros((0, 2)))
print(r, kind, W["res"].shape[1], "stretches")
