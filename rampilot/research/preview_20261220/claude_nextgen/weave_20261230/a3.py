import sys
from wv2 import *
W = get("tune"); B0 = {}
for k0, cap in (((.5, .05), (.6, .05)) if sys.argv[1] == "0" else ((.8, .05), (.6, .1))):
  for ah in (1., .5, 0., -.5):
    B = met(W, run2(W, pose(ctl2()))); row("T.9 cap %.2f k0 %.1f, extra reaction x%.1f" % (cap, k0, ah), met(W, run2(W, pose(ctl2(cap=cap, k0=k0)), T=.9, ahead=ah)), B)
