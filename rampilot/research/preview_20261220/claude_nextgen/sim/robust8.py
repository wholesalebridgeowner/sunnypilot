"""Stress 'A on v4' against Dec 7, 4fd26a0 and v4 on changed truck models (both speed bands)."""
import sys, numpy as np
import nextgen8 as N8, nextgen6 as N6, loop, ctl as CT
from nextgen import *
def pl(z, K_=1., d=0, s=1., F=1., B_=1.): p = z["p"].copy(); p[0] *= K_; p[1] += d; p[2] *= s; p[3] *= F; p[4] *= B_; return p, float(z["w"])
pick = [N8.VAR8[i] for i in (0, 1, 2, 4)]
bands = {"now": (("0000045d", "0000045f", "00000462"), 62, 86, "plant_62_now.npz"), "mid": (("00000458", "0000045d", "0000045f", "00000462"), 45, 62, "plant_45_now.npz"),
         "s46b": (("0000046b",), 62, 86, "plant_62_now.npz")}
key = sys.argv[1]; routes, lo, hi, pf = bands[key]; z = np.load(pf)
for nm, a in (("stickier 40%", dict(F=1.4)), ("looser 40%", dict(F=.6)), ("0.1 s slower", dict(d=10)), ("20% stronger", dict(K_=1.2)), ("20% weaker", dict(K_=.8)), ("wheel play x2", "w"), ("camera 30% stronger", "cam"), ("camera 0.1 s later", "lag")):
  pp = (z["p"].copy(), float(z["w"])*2) if a == "w" else pl(z, **a) if isinstance(a, dict) else (z["p"], float(z["w"]))
  W = N6.prep_laf(routes, lo, hi, pp); N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None)))
  kw = dict(kh=1.43, ky=.65) if a == "cam" else dict(lag=16) if a == "lag" else {}
  print("\n## %s, %s" % (nm, key), flush=True)
  for vn, mk in pick: show(vn, score_all(W, loop.run(W, mk(), **kw)))
