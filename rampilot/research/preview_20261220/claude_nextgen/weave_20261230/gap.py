"""Why Codex's model shows less: the branch with less and less stick, with Codex's own camera coefficients, and the biggest growth of the peak on any piece."""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:2]
from wv2 import *
from real import real
nm, part = ARG[0], int(ARG[1]); LH = laws(only=HELD) if nm == "held" else dict(LAW); W = get(nm); q = lambda x, y: 100*(np.exp(np.mean(np.log(y/x))) - 1)
def codex(c):      # extra = +c0*accel, +c1*sideways speed, +c2*offset, in this loop's signs taken from the sign of this fit
  L = dict(LH); d = np.sign(LH[.9] - LH[.45])*np.abs(np.array(c)); d[2] = 0.; L[.9] = LH[.45] + d; return L
C = [("as fitted", {}, LH), ("stick x.5", dict(F=.5), LH), ("stick x.2", dict(F=.2), LH), ("stick x.05", dict(F=.05), LH), ("Codex clear reaction", {}, codex((.365, .404, 0))), ("Codex faint reaction", {}, codex((.341, .110, 0))), ("Codex clear, stick x.05", dict(F=.05), codex((.365, .404, 0))), ("Codex faint, stick x.05", dict(F=.05), codex((.341, .110, 0)))]
for lab, var, L in C[part*2:part*2+2]:
  a = run2(W, pose(ctl2()), var=var, LAW=L); b = run2(W, pose(real()), T=.9, var=var, LAW=L); A, B = met(W, a), met(W, b); g0, g1 = brms(a["ay"], .06, .24), brms(b["ay"], .06, .24); pk = lambda O: np.nanmax(np.abs(W["off"][PRE:] - O["dy"]), 0)*100; dp = pk(b) - pk(a)
  print("%-5s %-24s | lane reading %+4.0f%% median %+4.0f%% (%d/%d) | own turning %+4.0f%% (%d) | quick %+4.0f%% jitter %+3.0f%% | peak: median %+.1f cm, most %+.1f, worse on %d | extra %s" % (nm, lab, q(A["slow"], B["slow"]), 100*np.median(B["slow"]/A["slow"] - 1), np.sum(B["slow"] < A["slow"]), len(g0), q(g0, g1), np.sum(g1 < g0), q(A["quick"], B["quick"]), q(A["jit"], B["jit"]), np.median(dp), dp.max(), np.sum(dp > 0), np.round(L[.9] - L[.45], 2)), flush=True)
