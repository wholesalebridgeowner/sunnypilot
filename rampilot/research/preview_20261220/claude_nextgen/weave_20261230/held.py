"""Frozen 12/30 before this ran: T .9 s, cap .05 m/s2, small-error push .5 (2346cfd: 0/0/.8). Camera reaction fitted on the HELD drives only."""
import sys
from wv2 import *
nm = sys.argv[1]; S_ = os.environ.get("STRESS"); F = eval(os.environ.get("FROZEN", "dict(cap=.05, k0=.5)")); LH = laws(only=HELD); W = get(nm); bends = nm.endswith("b")
def side(W, O):
  o = (W["off"][PRE:] - O["dy"])*100; q = np.apply_along_axis(lambda x: mm(x, 100), 0, W["des"][PRE:]); s = np.sign(np.where(np.abs(q) > .15, q, 0)); o = np.apply_along_axis(lambda x: mm(x, 30), 0, o)
  return np.nanmax(np.where(s != 0, o*s, np.nan), 0), np.nanmax(np.where(s != 0, -o*s, np.nan), 0)
STR = [("fitted truck", {}, 1., 1.)] if not S_ else [("delay +100 ms", dict(delay=.1), 1., 1.), ("delay +150 ms", dict(delay=.15), 1., 1.), ("truck +20%", dict(K=1.2), 1., 1.), ("truck -20%", dict(K=.8), 1., 1.), ("stick x1.5", dict(F=1.5), 1., 1.), ("stick x.5", dict(F=.5), 1., 1.), ("sensor play x2", dict(play=2.), 1., 1.), ("camera -25%", {}, .75, 1.), ("camera +25%", {}, 1.25, 1.), ("look-ahead does nothing", {}, 1., 0.)]
print("## %s: %d pieces" % (nm, W["res"].shape[1]))
for sn, var, lw, ah in STR:
  b = run2(W, pose(ctl2()), var=var, law=lw, LAW=LH); B = met(W, b); O = run2(W, pose(ctl2(**F)), T=.9, var=var, law=lw, LAW=LH, ahead=ah); M = met(W, O)
  if sn == "fitted truck": row("2346cfd", B)
  row("frozen | " + sn, M, B)
  if bends:
    (i0, o0), (i1, o1) = side(W, b), side(W, O); f = lambda a: " ".join("%+.0f" % q for q in a); print("   change toward the inside, cm per bend: %s | toward the outside: %s | widest inside %.0f -> %.0f outside %.0f -> %.0f" % (f(i1 - i0), f(o1 - o0), np.nanmax(i0), np.nanmax(i1), np.nanmax(o0), np.nanmax(o1)))
  if sn == "fitted truck" and not bends:
    for n2, T, kw in (("  look-ahead alone", .9, dict(cap=.05)), ("  softer push alone", None, dict(k0=.5)), ("  12/29 push", None, dict(k0=1.)), ("  59f3892", None, dict(k0=.7))): row(n2, met(W, run2(W, pose(ctl2(**kw)), T=T, LAW=LH)), B)
    print("   weave cm per piece now   :", " ".join("%4.1f" % q for q in B["slow"])); print("   weave cm per piece frozen:", " ".join("%4.1f" % q for q in M["slow"]))
