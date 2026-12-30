"""Same 500 m of the same road, same direction, hands off, 42-62 mph: each build against the Dec 16-18 builds. Input: c40_*.npy from ctl40.py. No positions."""
import glob, numpy as np
src = open("fr_sum.py").read(); exec(src[:src.index("O = [")]); rng = np.random.default_rng(0)
T = {}
for ref in ("472", "46f"):
  for f in glob.glob("c40_%s_*.npy" % ref):
    for q in np.load(f):
      if 42 <= q[1] <= 62: T.setdefault((ref, q[0]), []).append((f[-7:-4], q))
def pair(lab, A, C):
  P = []
  for L in T.values():
    a = [q for r, q in L if r in A]; c = [q for r, q in L if r in C]
    if a and c: P.append([np.log(np.nanmean([q[j] for q in c])/np.nanmean([q[j] for q in a])) for j in (3, 4, 5, 6)] + [np.mean([q[1] for q in c]) - np.mean([q[1] for q in a])])
  if len(P) < 3: print("%-34s only %d stretches" % (lab, len(P))); return
  P = np.array(P); b = np.exp([np.nanmean(P[rng.integers(0, len(P), len(P))], 0)[:4] for _ in range(4000)]); m = np.exp(np.nanmean(P, 0)[:4])
  print("%-34s n %2d | lane weave x%.2f [%.2f %.2f] | gyro weave x%.2f [%.2f %.2f], worse on %d | gyro quick x%.2f [%.2f %.2f] | asked x%.2f | %+.1f mph" % (lab, len(P), m[0], *np.percentile(b[:, 0], [5, 95]), m[1], *np.percentile(b[:, 1], [5, 95]), np.sum(P[:, 1] > 0), m[2], *np.percentile(b[:, 2], [5, 95]), m[3], P[:, 4].mean()))
G = lambda n: [r for r in B if B[r] == n]; OLD = G("Dec16-18"); LATE = G("4fd26a0") + G("59f3892") + G("2346cfd")
pair("48cb508 / Dec16-18", OLD, G("48cb508")); pair("4fd26a0 / Dec16-18", OLD, G("4fd26a0")); pair("59f3892 / Dec16-18", OLD, G("59f3892")); pair("2346cfd / Dec16-18", OLD, G("2346cfd")); pair("all since Dec 19 / Dec16-18", OLD, LATE); pair("all since Dec 19 / 48cb508", G("48cb508"), LATE)
for r in OLD: pair("  since Dec 19 / drive %s" % r, [r], LATE)
for r in LATE:
  if any(r == x for L in T.values() for x, _ in L): pair("  drive %s / Dec16-18" % r, OLD, [r])
pair("noise: 456+459 / 45d+45f", ["45d", "45f"], ["456", "459"]); pair("noise: 458 / 45d", ["45d"], ["458"])
