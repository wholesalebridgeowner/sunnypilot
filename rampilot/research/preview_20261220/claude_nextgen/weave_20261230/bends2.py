"""Bends of the TUNING drives, incl. mild ones: how far inside or outside each setting moves the truck."""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
from wv2 import *
sys.argv = ["x", ARG[0]]
import held_side as HS
nm = ARG[0]; W = get(nm); b = run2(W, pose(ctl2())); B = met(W, b); i0, o0 = HS.side(W, b)
for lab, T, cap, k0 in (("branch", .9, .05, .5), ("B 1.25/.10/.4", 1.25, .10, .4), ("C 1.25/.05/.4", 1.25, .05, .4)):
  O = run2(W, pose(ctl2(cap=cap, k0=k0, fade=(.15, .35, 1.))), T=T); M = met(W, O); i1, o1 = HS.side(W, O); q = lambda a: 100*(np.exp(np.mean(np.log(M[a]/B[a]))) - 1)
  print("%-6s %-14s inside median %+5.1f most %+5.1f | outside median %+5.1f most %+5.1f | slow %+.0f%% quick %+.0f%% jitter %+.0f%% | n %d" % (nm, lab, np.nanmedian(i1-i0), np.nanmax(i1-i0), np.nanmedian(o1-o0), np.nanmax(o1-o0), q("slow"), q("quick"), q("jit"), W["res"].shape[1]))
