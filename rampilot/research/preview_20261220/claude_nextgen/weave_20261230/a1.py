"""Attribution: what the weave is made of, and the first options. argv: arm group"""
import sys, numpy as np
from wv import *
T = ("458", "45d", "45f"); grp = sys.argv[1]; now = lambda: pose(ctl())
W = prep(T); B = met(W, loop.run(W, now()))
if grp == "why":
  print("# %d pieces of 25 s, 45-62 mph; %% = mean change against 2346cfd, n worse" % W["res"].shape[1]); row("recorded", met(W, recorded(W))); row("2346cfd", B)
  row("check: N17 arm 2346cfd", met(W, N17.run(W, "K80_2346cfd", 0)), B)
  for nm, ch in (("truck without friction", lambda p, w: (p*np.array([1, 1, 1, .02, 1]), w)), ("truck delay 0.20 s", lambda p, w: (p*np.array([1, .5, 1, 1, 1]), w)), ("no wheel-sensor play", lambda p, w: (p, .005))):
    # same recorded disturbances, other truck: residuals of the fitted truck kept
    W2 = dict(W); p, w = ch(W["p"].copy(), W["w"]); W2["p"], W2["w"] = p, w; row(nm, met(W2, loop.run(W2, now())), B)
  W2 = dict(W); r = W["res"]; f = np.fft.rfftfreq(len(r), DT); F = np.fft.rfft(r, axis=0); F[(f > .04) & (f < .3)] = 0; W2["res"] = np.fft.irfft(F, len(r), axis=0); row("no slow outside pushes", met(W2, loop.run(W2, now())), B)
else:
  A = {"ff1": [("friction from request F.18 s3.8 g1", dict(ff=(.18, 3.8, 0., 1.))), ("  g0.7", dict(ff=(.18, 3.8, 0., .7))), ("  smoothed .2 s", dict(ff=(.18, 3.8, .2, 1.)))],
       "ff2": [("friction from request slope 2", dict(ff=(.18, 2., 0., 1.))), ("  slope 1", dict(ff=(.18, 1., 0., 1.))), ("  slope 2, small push .5", dict(ff=(.18, 2., 0., 1.), k0=.5))],
       "ki": [("integral x2", dict(ki=.6)), ("integral x3", dict(ki=.9)), ("integral x2, small push .6", dict(ki=.6, k0=.6))],
       "dob": [("disturbance observer .5, .5 s", dict(dob=(.5, .5))), ("  .8, .5 s", dict(dob=(.8, .5))), ("  .5, 1 s", dict(dob=(.5, 1.)))],
       "lead": [("request lead .2 s", dict(lead=.2)), ("request lead .4 s", dict(lead=.4)), ("99fe323-like: full push both", dict(k0=1., sh=1.))],
       "ref": [("12/29 push (k0 1)", dict(k0=1.)), ("59f3892 (k0 .7)", dict(k0=.7)), ("error friction off", dict(errf=0.))]}[grp]
  for nm, kw in A: row(nm, met(W, loop.run(W, pose(ctl(**kw)))), B)
