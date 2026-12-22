"""Same-road summary against a reference drive: medians on windows both drives scored, and per-window worse counts. Numbers only."""
import sys, numpy as np
REF = sys.argv[1]; rows = list(np.load("sameroad_%s.npy" % REF, allow_pickle=True))
keys = [k for k in rows[0] if isinstance(rows[0][k], (float, np.floating, int)) and k not in ("s0", "t0", "t1")]
print("keys:", keys)
base = {r["s0"]: r for r in rows if r["drive"] == REF and r["mode"] == "auto"}
K = [k for k in ("mph", "lane", "inert", "yaw", "mean", "jit", "width") if k in keys]
print("%-5s %-6s %3s " % ("drive", "mode", "n") + " ".join("%7s" % k for k in K) + " | ref drive larger on: lane, inert")
for dv in dict.fromkeys(r["drive"] for r in rows):
  for mode in ("auto", "manual"):
    sh = [r for r in rows if r["drive"] == dv and r["mode"] == mode and r["s0"] in base]
    if not sh: continue
    line = "%-5s %-6s %3d " % (dv, mode, len(sh)) + " ".join("%7.2f" % np.nanmedian([r.get(k, np.nan) for r in sh]) for k in K)
    if dv != REF or mode != "auto":
      line += " | %d/%d  %d/%d" % (sum(base[r["s0"]]["lane"] > r["lane"] for r in sh), len(sh), sum(base[r["s0"]]["inert"] > r["inert"] for r in sh), len(sh))
      line += "   ref on these: lane %.2f inert %.2f mph %.1f" % (np.median([base[r["s0"]]["lane"] for r in sh]), np.median([base[r["s0"]]["inert"] for r in sh]), np.median([base[r["s0"]]["mph"] for r in sh]))
    print(line)
