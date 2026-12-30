"""My loop on Codex's own stretches (462 and 46f; its 46d ones have no logged camera path here), same 30 s, same measure, five trucks that each reproduce the recording."""
import sys, csv; ARG = sys.argv[1:]; sys.argv = sys.argv[:1]
import wv2
from wv2 import *
from real import real
kind = ARG[0]; CASES = {"462": (15380.0, (15626, 15758, 15967, 16222, 17226, 17408)), "46f": (12019.5, (14156, 14242, 14277, 14374, 14492))}
BT = {r["case"]: r for r in csv.DictReader(open("../weave/base387.csv")) if r["stress"] == "warm_45"}; wv2.faint_mode(); wv2.FILT = None; info = []; cur = []
def pick(d, *a, **k):
  r = cur.pop(0); off, cs = CASES[r]; oo = np.nan_to_num(d.o)**2; c = np.r_[0, np.cumsum(oo)]; R = 100*np.sqrt((c[3000:] - c[:-3000])/3000); vv = np.r_[0, np.cumsum(np.nan_to_num(d.v))]; V = (vv[3000:] - vv[:-3000])/3000*2.23694; out = []
  for q in cs:
    m = np.searchsorted(d.t, d.t[0] + q - off); s = slice(max(m - 1000, 0), m + 1000); E = np.abs(R[s] - float(BT[str(q)]["raw_cm"])) + 3*np.abs(V[s] - float(BT[str(q)]["mph"])); j = s.start + int(np.argmin(E)); ok = np.isfinite(d.ay[j-60:j+3000]).all() and d.lat[j-60:j+3000].all()
    if ok and E.min() < 1.5: out.append(j - 60); info.append((r, q, d.t[j] - d.t[0] - q + off, E.min(), np.mean(np.minimum(d.g("pl"), d.g("pr"))[j:j+3000] < .5)*100))
  return out
loop.windows = pick; cur = ["462", "46f"]; W = prep2(("462", "46f"), lo=42, N=3000 + PRE - PRE, plant="plant_45_now.npz" if kind == "now" else "../weave/P_%s.npz" % kind); n = W["res"].shape[1]; J = N[0] if False else {(r["case"], r["stress"], r["mode"]): r for r in csv.DictReader(open("../weave/native387.csv"))}
a = run2(W, pose(ctl2())); out = [run2(W, pose(real()), T=.9)]
def slow(O): return 100*brms(W["off"][PRE:] - O["dy"], .06, .24, skip=0)
s0, s1 = slow(a), slow(out[0]); g0, g1 = brms(a["ay"], .06, .24, skip=0), brms(out[0]["ay"], .06, .24, skip=0)
if kind == "now":
  for i, (r, q, sh, e, wk) in enumerate(info): c = {s: 100*(float(J[str(q), s, "lookclear"]["slow_cm"])/float({(x["case"], x["stress"]): x for x in csv.DictReader(open("../weave/base387.csv"))}[str(q), s]["slow_cm"]) - 1) for s in ("warm_22", "warm_45")}; print("%s %s found %+.1f s from its time, match %.2f, weak lines %2.0f%% | mine %4.1f cm %+4.0f%% | Codex %4.1f cm %+4.0f%% (220 ms) %+4.0f%% (450 ms)" % (r, q, sh, e, wk, s0[i], 100*(s1[i]/s0[i] - 1), float(BT[str(q)]["slow_cm"]), c["warm_22"], c["warm_45"]))
print("truck %-8s %d stretches | lane reading median %+.0f%%, mean %+.0f%%, better on %d | own turning median %+.0f%%, better on %d" % (kind, n, 100*np.median(s1/s0 - 1), 100*(np.exp(np.mean(np.log(s1/s0))) - 1), np.sum(s1 < s0), 100*np.median(g1/g0 - 1), np.sum(g1 < g0)))
