import glob, numpy as np
B = {"433": "Dec 7", "456": "Dec16-18", "458": "Dec16-18", "459": "Dec16-18", "45d": "Dec16-18", "45f": "Dec16-18", "462": "48cb508", "46b": "4fd26a0", "46d": "4fd26a0", "46f": "59f3892", "472": "59f3892", "474": "59f3892", "473": "2346cfd"}
B.update({k: "2346cfd" for k in ("475", "476", "47a", "480", "483", "485", "486")})
O = ["Dec 7", "Dec16-18", "48cb508", "4fd26a0", "59f3892", "2346cfd"]
for ref in ("472", "46f"):
  T = {}
  for f in glob.glob("fr_%s_*.npy" % ref):
    r = f[-7:-4]
    if r not in B: continue
    for q in np.load(f):
      if 42 <= q[1] <= 62: T.setdefault(q[0], []).append((r, q))
  print("\nroad of %s, %d stretches at 42-62 mph" % (ref, len(T)))
  for nm in O:
    Q = np.array([q for L in T.values() for r, q in L if B[r] == nm]); ds = sorted({r for L in T.values() for r, q in L if B[r] == nm})
    if len(Q): print("%-9s n %3d %-32s mph %.0f | line sureness %.2f | weave lane %.1f gyro %.1f | quick %.1f | asked slow %.1f quick %.1f | not delivered %.1f" % (nm, len(Q), ",".join(ds), *np.nanmedian(Q[:, [1, 2, 3, 4, 5, 6, 7, 8]], 0)))
  for nm in O:
    if nm == "Dec16-18": continue
    P = []
    for s0, L in T.items():
      a = [q for r, q in L if B[r] == "Dec16-18"]; b = [q for r, q in L if B[r] == nm]
      if a and b: P.append(np.log(np.nanmean(np.array(b)[:, 3:], 0)/np.nanmean(np.array(a)[:, 3:], 0)).tolist() + [np.nanmean(np.array(b)[:, 2]) - np.nanmean(np.array(a)[:, 2]), np.nanmean(np.array(b)[:, 1]) - np.nanmean(np.array(a)[:, 1])])
    if P: P = np.array(P); print("  %-8s against Dec16-18, same %2d stretches: weave lane x%.2f gyro x%.2f (worse on %d) quick x%.2f asked slow x%.2f not delivered x%.2f | sureness %+.2f mph %+.0f" % (nm, len(P), *np.exp(np.nanmean(P[:, :2], 0)), np.sum(P[:, 1] > 0), *np.exp(np.nanmean(P[:, [2, 3, 5]], 0)), *np.nanmean(P[:, 6:], 0)))
