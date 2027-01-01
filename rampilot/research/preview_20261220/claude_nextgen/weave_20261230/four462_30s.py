"""Codex #243: the four moments of drive 462 (case = log clock, s; start 2 s earlier) for up to 40 s, and the like-for-like replay of 462 with the steering that drove it (48cb508: half push on small errors, wheel reading). arg: plant"""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import numpy as np
_load = np.load
def load(f, *a, **k):
  """The 60-80 ms without samples at a file boundary (gaps up to 100 ms) bridged by a straight line."""
  z = _load(f, *a, **k)
  if "inc_00000462" not in str(f): return z
  D = {q: z[q] for q in z.files}; X = D["data"].copy()
  for j in range(X.shape[1]):
    b = ~np.isfinite(X[:, j]); e = np.flatnonzero(np.diff(np.r_[0, b.astype(int), 0])); 
    for p, q in zip(e[::2], e[1::2]):
      if 0 < p and q < len(X) and q - p <= 10: X[p:q, j] = np.linspace(X[p-1, j], X[q, j], q - p + 2)[1:-1]
  D["data"] = X; return D
np.load = load
import wv2
from wv2 import *
from shipmid import Law, SP
kind = ARG[0]; CASES = (17226, 17408); NN = 3000; wv2.faint_mode(); wv2.FILT = None; got = []
def pick(d, *a, **k):
  t = d.t; ok = np.isfinite(d.ay) & np.isfinite(np.nan_to_num(d.g("des"), nan=np.nan)); out = []
  for c in CASES:
    i = int(np.searchsorted(t, c - 2)) - PRE; L = NN + PRE; m = d.v[i+PRE:i+PRE+3000].mean()*2.23694; hands = ((d.g("pressed") > .5) | ~d.lat)[i:i+L]; out.append(i); got.append((c, round(float(m), 2), float(np.argmax(hands)/100 - PRE/100) if hands.any() else 99., bool(ok[i:i+L].all())))
  return out
class Half(Law):
  def __call__(s, v, des, wheel, ya, lc=False, pose=True):
    e = des - wheel; z = np.clip((np.abs(e) - .3)/.5, 0, 1); b = np.clip((v - 18.)/2., 0, 1); s.sh = np.zeros(s.n); k = .5 + .5*z; return wheel, np.ones(s.n), 1 - b*(1 - k)
def law(mode):
  def c(st, des, act, g, rg, v, I, frz, k):
    L = st.setdefault("L", Half(len(v), "old") if mode == "half" else Law(len(v), mode)); m, push, kp = L(v, des, act, g); lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; e = des - m; q = st.get("b", des); q = q + DT/(K["BEND_TAU"] + DT)*(des - q); st["b"] = q
    bd = ss(ss(q, des), des - rg); spd = np.clip((v - K["BLEND_V"][0])/(K["BLEND_V"][1] - K["BLEND_V"][0]), 0, 1); f = np.sign(bd)*np.minimum(np.maximum(np.abs(bd) - K["BEND_START"], 0)*NGM.GAIN*spd, K["EXTRA_MAX"])
    err = e*(1 + lsf/v**2)*push; I = np.where(frz, I, I + err*.3*DT); return (kp*err + I + des - rg + f)/2. + np.clip(e/.3, -1, 1)*.05, I
  return c
# 1. like-for-like replay
W0, _ = pickle.load(open("../weave/W_whole_462_%s.pkl" % kind, "rb")); N6.set_gain(W0["gain"]); LH = laws(only=HELD); rec = 100*brms(W0["ays"][PRE:], .25, .7)
print("%s replay 462 with 48cb508's steering: recorded %.1f | " % (kind, rec.mean()) + " ".join("play %.2f %.1f" % (w, met(W0, run2(W0, pose(law("half")), LAW=LH, var={"play": w/W0["w"]}))["quick"].mean()) for w in (.03, .06, .10)))
# 2. the four moments
loop.windows = pick; W = prep2(("462",), lo=45, plant="../weave/P_%s.npz" % kind, N=NN); N6.set_gain(W["gain"]); print("windows (case, mph over 30 s, first hands-on/off at s, complete)", got)
for w in (.03, .06, .10):
  for m in ("now", "new", "half"):
    O = run2(W, pose(law(m)), LAW=LH, var={"play": w/W["w"]}); q = O["ay"]; d = np.abs(q - W["ays"][PRE:PRE+len(q)]); b = lambda a, c: np.round(brms(q[a:c], .25, .9, 0)*100, 1)
    print("play %.2f %-4s largest change m/s2 in 30 s %s, in 40 s %s | 0.25-0.9 Hz cm/s2: 0-10 s %s, 20-30 s %s, 30-40 s %s" % (w, m, np.round(d[:3000].max(0), 2), np.round(d.max(0), 2), b(0, 1000), b(2000, 3000), "-"))
r = W["ays"][PRE:]; b = lambda a, c: np.round(brms(r[a:c], .25, .9, 0)*100, 1); print("recorded           0.25-0.9 Hz: 0-10 s %s, 20-30 s %s, 30-40 s %s" % (b(0, 1000), b(2000, 3000), "-"))
