"""Which half cuts the bends, and does fading out by the size of the request fix it. Chosen on the tuning drives' bends AND mild bends (request up to 1.5)."""
import sys, os
nm = sys.argv[1]
from wv2 import *
import held_side as HS
W = get(nm); b = run2(W, pose(ctl2())); B = met(W, b); i0, o0 = HS.side(W, b)
for lab, T, kw in (("both, no fade", .9, dict(cap=.05, k0=.5)), ("look-ahead alone", .9, dict(cap=.05)), ("softer push alone", None, dict(k0=.5)), ("both, fade .2-.5", .9, dict(cap=.05, k0=.5, fade=(.2, .5, 1.))), ("both, fade .15-.35", .9, dict(cap=.05, k0=.5, fade=(.15, .35, 1.))), ("both, fade .15-.35 3 s", .9, dict(cap=.05, k0=.5, fade=(.15, .35, 3.)))):
  O = run2(W, pose(ctl2(**kw)), T=T); M = met(W, O); i1, o1 = HS.side(W, O); q = lambda a: 100*(np.exp(np.mean(np.log(M[a]/B[a]))) - 1)
  print("%-7s %-24s inside: median %+5.1f most %+5.1f | outside: median %+5.1f most %+5.1f | over 5 cm %d of %d | slow %+.0f%% quick %+.0f%% jit %+.0f%%" % (nm, lab, np.nanmedian(i1-i0), np.nanmax(i1-i0), np.nanmedian(o1-o0), np.nanmax(o1-o0), np.sum(np.fmax(i1-i0, o1-o0) > 5), len(i0), q("slow"), q("quick"), q("jit")), flush=True)
