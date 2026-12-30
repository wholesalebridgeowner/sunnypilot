"""Slow weave (0.06-0.24 Hz) by the lane reading and by the truck's own turning (lateral acceleration, no lane lines in it), per piece; faint pieces split by how much the lane reading jumps."""
import sys
from wv2 import *
from real import real
nm = sys.argv[1]; LH = laws(only=HELD) if nm == "held" else None; W = get(nm); a = run2(W, pose(ctl2()), LAW=LH); b = run2(W, pose(real()), T=.9, LAW=LH); q = lambda x, y: 100*(np.exp(np.mean(np.log(y/x))) - 1)
s0, s1 = met(W, a)["slow"], met(W, b)["slow"]; g0, g1 = brms(a["ay"], .06, .24), brms(b["ay"], .06, .24); off = W["off"][PRE:]; st = np.sum(np.abs(off[25:] - off[:-25]) > .25, 0)/len(off)*100
# what the lane reading says the truck did sideways against what the truck's turning says, 0.24-1 Hz: noise of the reading
rd = 100*brms(off - np.apply_along_axis(lambda x: np.convolve(np.pad(x, 100, "edge"), np.ones(201)/201, "valid"), 0, off), .24, 1.)
print("%s n %d | lane reading %+.0f%% (better %d) | truck's own turning %+.0f%% (better %d), median %.1f -> %.1f cm/s2" % (nm, len(s0), q(s0, s1), np.sum(s1 < s0), q(g0, g1), np.sum(g1 < g0), 100*np.median(g0), 100*np.median(g1)))
o = np.argsort(rd); 
for lab, k in (("steadier lane reading, half", o[:len(o)//2]), ("jumpier lane reading, half", o[len(o)//2:])): print("   %-28s reading noise %.1f cm, 0.25 m jumps in 0.25 s %.1f%% of time | lane reading %+.0f%% (%d/%d) %.1f -> %.1f cm | own turning %+.0f%% (%d/%d)" % (lab, np.median(rd[k]), np.mean(st[k]), q(s0[k], s1[k]), np.sum(s1[k] < s0[k]), len(k), np.median(s0[k]), np.median(s1[k]), q(g0[k], g1[k]), np.sum(g1[k] < g0[k]), len(k)))
