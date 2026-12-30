import sys
from wv2 import *
nm = sys.argv[1]; kw = dict(tune=dict(routes=TUNE), held=dict(routes=HELD), tuneb=dict(routes=TUNE, bends=True, lo=40, hi=62), heldb=dict(routes=HELD, bends=True, lo=40, hi=62), tunem=dict(routes=TUNE, lo=40, hi=66, straight=1.5), faint=dict(routes=TUNE + HELD, lo=42), cross=dict(routes=TUNE + HELD, lo=57, hi=70, plant="plant_62_now.npz"))[nm]
if nm == "faint": import wv2; wv2.faint_mode()
W = get(nm, **kw); print(nm, W["res"].shape, "laf %.2f" % np.median(W["laf"]))
if nm == "tune": print({k: np.round(v, 2).tolist() for k, v in LAW.items()})
