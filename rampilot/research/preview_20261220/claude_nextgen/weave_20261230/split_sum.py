import numpy as np, sys
suf = sys.argv[1] if len(sys.argv) > 1 else ""
G = [("8c0f838 Dec 7", ["433"]), ("ca30163/99fe323 12/16-18", ["456", "458", "459", "45d", "45f"]), ("48cb508 12/18", ["462"]), ("4fd26a0 12/19-21", ["46b", "46c", "46d"]), ("59f3892", ["46f", "472", "474"]), ("2346cfd", ["473", "476", "477", "47a", "480", "481", "482", "483", "485", "486"])]
for lo in (40, 62):
  print("\n== %d mph band %s\n%-26s %3s | weave | steering part, rest with perfect steering (3 camera laws) | asked  did  missed | gain lag s coh | torque jit  truck jit  quick | asked jit quick" % (lo, suf, "build", "n"))
  for g, rs in G:
    R = []
    for r in rs:
      try: R.append(np.load("split_%s%s.npz" % (r, suf))["R"])
      except FileNotFoundError: pass
    R = np.concatenate(R) if R else np.zeros((0, 24)); R = R[R[:, 0] == lo] if len(R) else R
    if len(R) < 3: print("%-26s %3d" % (g, len(R))); continue
    m = np.median(R, 0); X = R[:, 11].sum() + 1j*R[:, 12].sum(); H = X/R[:, 13].sum(); coh = abs(X)**2/R[:, 13].sum()/R[:, 14].sum()
    print("%-26s %3d | %5.1f | %4.1f %4.1f   %4.1f %4.1f   %4.1f %4.1f | %5.1f %5.1f %5.1f | %.2f %5.2f %.2f | %5.2f %5.2f %5.2f | %5.2f %5.2f" % (g, len(R), m[1], *m[2:8], m[8], m[9], m[10], abs(H), -np.angle(H)/(2*np.pi*.13), coh, m[15], m[16], m[17], m[18], m[19]))
