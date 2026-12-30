import numpy as np
src = open("fr_sum.py").read(); exec(src[:src.index("O = [")]); rng = np.random.default_rng(0); OLD, LATE = ("Dec16-18",), ("4fd26a0", "59f3892", "2346cfd")
def pairs(refs, L, A, C, dv=2., lo=42, hi=62):
  P = []
  for rf in refs:
    T = {}
    for q in np.load("m4_%s_%d.npy" % (rf, L)):
      r = "%x" % int(q[0])
      if r in B and lo <= q[2] <= hi: T.setdefault(q[1], []).append((r, q))
    for s0, X in T.items():
      a = [(r, q) for r, q in X if B[r] in A]; c = [(r, q) for r, q in X if B[r] in C]; best = min(((abs(p[1][2] - q[1][2]), p, q) for p in a for q in c), key=lambda z: z[0], default=None)
      if best and best[0] <= dv: P.append((best[1][0], best[2][0], *np.log(best[2][1][[4, 5, 6]]/best[1][1][[4, 5, 6]]), best[2][1][2]))
  return P
def show(lab, P):
  if len(P) < 3: print("  %-30s n %d" % (lab, len(P))); return
  X = np.array([p[2:5] for p in P]); D = {}
  for p in P: D.setdefault(p[1], []).append(p[2:5])
  k = list(D); bs = []
  for _ in range(3000): pick = [k[i] for i in rng.integers(0, len(k), len(k))]; bs.append(np.nanmean(np.concatenate([np.array(D[x]) for x in pick]), 0))   # whole drives resampled
  bs = np.exp(bs); m = np.exp(np.nanmean(X, 0)); print("  %-30s n %2d (%d later, %d earlier drives) mph %.0f-%.0f | lane x%.2f [%.2f %.2f] gyro x%.2f [%.2f %.2f] worse %d | quick x%.2f [%.2f %.2f]" % (lab, len(P), len(k), len({p[0] for p in P}), min(p[5] for p in P), max(p[5] for p in P), m[0], *np.nanpercentile(bs[:, 0], [5, 95]), m[1], *np.nanpercentile(bs[:, 1], [5, 95]), np.sum(X[:, 1] > 0), m[2], *np.nanpercentile(bs[:, 2], [5, 95])))
for L in (500, 650):
  for refs in (("472", "46f"), ("459", "458")):
    print("%d m, roads of %s, closest speed within 2 mph" % (L, "+".join(refs)))
    show("all since Dec 19 / Dec16-18", pairs(refs, L, OLD, LATE))
    for c in LATE: show("%s / Dec16-18" % c, pairs(refs, L, OLD, (c,)))
    show("2346cfd / 59f3892", pairs(refs, L, ("59f3892",), ("2346cfd",))); show("48cb508 / Dec16-18", pairs(refs, L, OLD, ("48cb508",)))
    show("since Dec 19 / Dec16-18, 56-62", pairs(refs, L, OLD, LATE, lo=56, dv=3.))
