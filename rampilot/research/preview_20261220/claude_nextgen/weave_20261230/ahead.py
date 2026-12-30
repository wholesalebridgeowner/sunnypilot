"""How much of the camera's extra reaction must be there for the branch to help (1 = as fitted on clear lines, 0 = none). Weave by lane reading and by the truck's own turning; quick; jitter."""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:2]
from wv2 import *
from real import real
nm = sys.argv[1]; LH = laws(only=HELD) if nm == "held" else None; W = get(nm); a = run2(W, pose(ctl2()), LAW=LH); A = met(W, a); g0 = brms(a["ay"], .06, .24); q = lambda x, y: 100*(np.exp(np.mean(np.log(y/x))) - 1)
for ah in (float(x) for x in ARG[1].split("_")):
  b = run2(W, pose(real()), T=.9, LAW=LH, ahead=ah); B = met(W, b); g1 = brms(b["ay"], .06, .24)
  print("%-6s reaction x%.2f | lane reading %+4.0f%% better %d/%d | own turning %+4.0f%% better %d | quick %+4.0f%% jitter %+3.0f%% worst %+3.0f%%" % (nm, ah, q(A["slow"], B["slow"]), np.sum(B["slow"] < A["slow"]), len(g0), q(g0, g1), np.sum(g1 < g0), q(A["quick"], B["quick"]), q(A["jit"], B["jit"]), q(A["worst"], B["worst"])), flush=True)
