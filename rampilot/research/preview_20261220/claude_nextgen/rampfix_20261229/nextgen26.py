"""Bends 45-80 mph and road bumps: 2346cfd against the 12/29 push (full for small errors at 45-55 mph), fitted delay and +150 ms."""
import os, sys, numpy as np
import nextgen25 as N25, nextgen6 as N6, nextgen10 as N10, nextgen17 as N17, nextgen18 as N18
routes, lo, hi, ex = sys.argv[1].split(","), float(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4]); z = np.load("plant_45_now.npz" if hi <= 64 else "plant_62_now.npz")
W = N6.prep_laf(tuple("00000" + r for r in routes), lo, hi, (z["p"], float(z["w"])), N=2500, bends=True); N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None))); n = np.asarray(W["res"]).shape[1]; base = None
for nm in ("K.80/.78", "S1/L.78"):
  O = N17.run(W, nm, ex); x = N10.per_exit(W, O); s = N10.per_slow(W, O); w = N18.worst(W, O); base = base or (x, s, w); c = lambda a, b: "%d/%d" % (np.nansum(a > b + .5), n)
  print("bends %-14s %g-%g mph +%3d ms n %2d %-9s | exit peak %5.1f (wider by >0.5 cm: %s, most %+.1f) | slow %.2f | worst %5.1f (worse %s) | invalid %d" % (sys.argv[1], lo, hi, ex*10, n, nm, np.nanmedian(x), c(x, base[0]), np.nanmax(x - base[0]), np.median(s), np.median(w), c(w, base[2]), np.isfinite(N17.validity(W, O)[0]).sum()), flush=True)
