"""Is the extra reaction 0.9 s ahead also there on the faint pieces themselves? Same fit as law.py, pieces with a lane line under 50 % for > 10 % of the time."""
from wv2 import *
W = get("faint"); i = HT.index(.9); n = W["dT"].shape[2]; X = []
f = np.fft.rfftfreq(250, .1); B = (f >= .05) & (f < .5); hann = np.hanning(250)[:, None]
def S(x): x = np.apply_along_axis(lambda c: mm(c, 10), 0, x)[::10][:250]; t = np.linspace(-1, 1, len(x)); return x - np.array([np.polyval(np.polyfit(t, c, 2), t) for c in x.T]).T
from base import mm
y = S(W["off"]); a = S(W["ays"]); g = lambda x: np.gradient(x, .1, axis=0); yd = g(np.apply_along_axis(lambda c: mm(c, 3), 0, y)); ydd = g(yd); d = S(W["dT"][:, i]); road = a - ydd; F = lambda x: np.fft.rfft(x*hann, axis=0)[B].ravel(); ri = lambda c: np.concatenate([c.real, c.imag])
A = np.stack([ri(F(q)) for q in (road, g(road), ydd, yd, y)], 1); b = ri(F(d)); c = np.linalg.lstsq(A, b, rcond=None)[0]; e = b - A@c
for sg in (1, -1):
  c2 = np.linalg.lstsq(np.stack([ri(F(q)) for q in (a - sg*ydd, g(a - sg*ydd), sg*ydd, sg*yd, sg*y)], 1), b, rcond=None); r = 1 - np.sum((b - np.stack([ri(F(q)) for q in (a - sg*ydd, g(a - sg*ydd), sg*ydd, sg*yd, sg*y)], 1)@c2[0])**2)/np.sum(b**2); print("faint pieces %d, lane sign %+d: extra on lane accel %+.2f sideways speed %+.2f offset %+.2f | explained %.2f" % (n, sg, *c2[0][2:], r))
