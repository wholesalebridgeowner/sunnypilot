import sys
from wv2 import *
W = get("tune"); B = met(W, run2(W, pose(ctl2()))); part = int(sys.argv[1])
if part == 0: row("recorded", met(W, recorded(W))); row("2346cfd", B)
A = [("T .7 cap .1", .7, dict(cap=.1)), ("T .8 cap .1", .8, dict(cap=.1)), ("T 1 cap .1", 1., dict(cap=.1)), ("T .8 cap .05", .8, dict(cap=.05)), ("T .8 cap .2", .8, dict(cap=.2)), ("T 1.25 cap .1", 1.25, dict(cap=.1)),
     ("stick s2 g.8 k.6", None, dict(ff=(.18, 2., 0., .8), k0=.6)), ("stick s2 g1 k.6 err.5", None, dict(ff=(.18, 2., 0., 1.), k0=.6, errf=.5)), ("stick s1 g1 k.8", None, dict(ff=(.18, 1., 0., 1.))),
     ("stick s2 g.8 k.6 + T .8 cap .1", .8, dict(cap=.1, ff=(.18, 2., 0., .8), k0=.6)), ("stick s2 g1 k.6 err.5 + T .8 cap .1", .8, dict(cap=.1, ff=(.18, 2., 0., 1.), k0=.6, errf=.5)), ("stick s1 g1 k.8 + T .8 cap .1", .8, dict(cap=.1, ff=(.18, 1., 0., 1.))),
     ("stick s1 g.8 k.6 + T .8 cap .1", .8, dict(cap=.1, ff=(.18, 1., 0., .8), k0=.6)), ("stick s1 g.8 k.6 + T 1 cap .1", 1., dict(cap=.1, ff=(.18, 1., 0., .8), k0=.6)), ("k.5 + T .8 cap .1", .8, dict(cap=.1, k0=.5)), ("12/29 push", None, dict(k0=1.)), ("full push both", None, dict(k0=1., sh=1.)), ("59f3892", None, dict(k0=.7))]
for nm, T, kw in A[part::6]: row(nm, met(W, run2(W, pose(ctl2(**kw)), T=T)), B)
