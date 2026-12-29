import sys, numpy as np, ev, fixes as X
from loopfit import Ev, sim, road, Ctl, HZ, NM
name = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ev.EV else "480"; S = Ev(name); Ps = np.concatenate([np.load("lf_%s_%d.npz" % (name, s))["P"][:1] for s in range(1, 7)])
def coefs(P, quiet=True):
  r, _, seg, a, b = ev.EV[name]; Z = np.load("../q/plan_%s_%s.npz" % (r, seg)); T = Z["t"] - S.E["t0"]; m = (T > -1.) & (T < 10.); Tm = T[m]; TI = 10*(np.arange(33)/32)**2; sg = np.sign(np.corrcoef(Z["a"], np.interp(T, S.t, S.E["des"]))[0, 1]); v2 = np.interp(Tm, S.t, S.E["v"])**2
  Y = np.array([np.interp(HZ, TI, q) for q in Z["k"][m]])*sg*v2[:, None]; L = P[7]; I = lambda q: np.interp(Tm - L, S.t, q); Xr = lambda h: road(P[None], Tm + h) ; C = []
  for i, h in enumerate(HZ):
    A = np.stack([I(S.ay) - road(P[None], Tm - L), I(S.vy), I(S.off)], 1); y = Y[:, i] - Xr(h); c = np.linalg.lstsq(A, y, rcond=None)[0]; C.append(c)
    if not quiet: print("  plan %.2f s ahead: turn %.2f drift %.2f offset %.2f | R2 %.3f" % (h, *c, 1 - np.var(y - A@c)/np.var(Y[:, i])))
  C = np.array(C); C[1] = P[4:7]; return C
VAR = [("fitted", {}), ("delay +50 ms", dict(delay=.05)), ("delay +100 ms", dict(delay=.1)), ("truck 20% stronger", dict(K=1.2)), ("truck 20% weaker", dict(K=.8)), ("camera 25% keener", dict(law=1.25)), ("camera 25% calmer", dict(law=.75)), ("more stick", dict(Fm=1.4))]
def score(t, O, half=.545):
  m = t > 1.; o = O["off"]; pk = np.abs(o[m]).max(0); w = np.abs(o[(t > -1) & (t <= 1.)]).max(0); s = O["sent"]; big = np.abs(s) >= .85; n = []
  for j in range(s.shape[1]): q = np.sign(s[big[:, j], j]); n.append(int(np.sum(np.diff(q) != 0)))
  late = (t > 7); return pk*100, 100*w, np.array(n), np.ptp(o[late], 0)*100
if __name__ == "__main__":
  coefs(Ps[2], False)
  arms = [("2346cfd", dict()), ("full push", dict(k=1., share=1.)), ("preview", dict(fix=X.preview())), ("preview .7r", dict(fix=X.preview(r=.7*X.RATE))), ("arrive", dict(fix=X.arrive())), ("arrive decay .6", dict(fix=X.arrive(decay=.6))), ("turnback", dict(fix=X.turnback())),
          ("preview .7r + turnback", dict(fix=X.both(X.preview(r=.7*X.RATE), X.turnback()))), ("arrive + turnback", dict(fix=X.both(X.arrive(), X.turnback()))),
          ("full push + arrive", dict(k=1., share=1., fix=X.arrive())), ("full push + preview .7r", dict(k=1., share=1., fix=X.preview(r=.7*X.RATE))), ("full push + arrive + turnback", dict(k=1., share=1., fix=X.both(X.arrive(), X.turnback())))]
  CO = np.stack([coefs(p) for p in Ps], 2)       # horizon x 3 x fits
  print("%-30s" % "peak off-centre after exit, cm (median of 6 fits)", " | ".join(v[0] for v in VAR))
  for nm, kw in arms:
    row = []
    for vn, var in VAR:
      t, O, R = sim(S, Ps, mk=lambda: Ctl(**kw), var=var, coef=CO); pk, w, n, late = score(t, O); row.append("%4.0f (%4.0f) r%d w%3.0f" % (np.median(pk), np.median(late), int(np.median(n)), np.median(w)))
    print("%-30s" % nm, " | ".join(row), flush=True)
  print("cell = peak cm after 1 s (still swinging after 7 s, cm) r = full-effort reversals, w = widest during the bend exit. Lane line is crossed at 55 cm.")
