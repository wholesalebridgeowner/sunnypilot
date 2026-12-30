"""The branch on the truck fitted WITHOUT stick (gain 1.09, delay .30 s, time constant .64 s: slow, not fast), outside pushes re-derived for it.
gap.py only took the stick out of the stick truck, which leaves a quick truck that does not match the drives."""
import sys; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv2
from wv2 import *
from real import real
nm, kind, part = ARG[0], ARG[1], int(ARG[2]); q = lambda x, y: 100*(np.exp(np.mean(np.log(y/x))) - 1)
f = "../weave/W_%s_%s.pkl" % (nm, kind)
if not os.path.exists(f):
  if nm == "faint": wv2.faint_mode()
  W = prep2(HELD if nm == "held" else TUNE + HELD, lo=45 if nm == "held" else 42, plant="../weave/P_%s.npz" % kind); pickle.dump(W, open(f, "wb"))
  if part < 0: print(nm, kind, W["res"].shape[1], "pieces"); sys.exit()
W = pickle.load(open(f, "rb")); N6.set_gain(W["gain"]); LH = laws(only=HELD) if nm == "held" else dict(LAW)
def codex(c): L = dict(LH); d = np.sign(LH[.9] - LH[.45])*np.abs(np.array(c)); d[2] = 0.; L[.9] = LH[.45] + d; return L
C = [("reaction as I fitted it", LH), ("Codex, clear lines", codex((.365, .404, 0))), ("Codex, faint lines", codex((.341, .110, 0))), ("none", codex((0, 0, 0)))]
lab, L = C[part]; a = run2(W, pose(ctl2()), LAW=L); b = run2(W, pose(real()), T=.9, LAW=L); A, B = met(W, a), met(W, b); g0, g1 = brms(a["ay"], .06, .24), brms(b["ay"], .06, .24); pk = lambda O: np.nanmax(np.abs(W["off"][PRE:] - O["dy"]), 0)*100; dp = pk(b) - pk(a)
print("%-5s truck %-5s %-24s | lane reading %+4.0f%% (%d/%d) %.1f -> %.1f cm | own turning %+4.0f%% (%d) | quick %+4.0f%% jitter %+3.0f%% | peak: median %+.1f cm, most %+.1f, worse on %d" % (nm, kind, lab, q(A["slow"], B["slow"]), np.sum(B["slow"] < A["slow"]), len(g0), np.median(A["slow"]), np.median(B["slow"]), q(g0, g1), np.sum(g1 < g0), q(A["quick"], B["quick"]), q(A["jit"], B["jit"]), np.median(dp), dp.max(), np.sum(dp > 0)))
