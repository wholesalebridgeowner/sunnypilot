"""Summary of sameroad_462.npy: per drive, medians on windows shared with today's drive (both scored). Numbers only."""
import numpy as np
rows = list(np.load("sameroad_462.npy", allow_pickle=True)); ref = "462"
base = {r["s0"]: r for r in rows if r["drive"] == ref and r["mode"] == "auto"}
K = ["mph", "lane", "std", "rms", "mean", "inert", "jit", "lfast", "cjit", "lq", "wstd", "width"]
print("%-5s %-6s %3s " % ("drive", "mode", "n") + " ".join("%6s" % k for k in K) + " | vs reference: lane larger, std worse, inert worse")
for dv in dict.fromkeys(r["drive"] for r in rows):
  for mode in ("auto", "manual"):
    sh = [r for r in rows if r["drive"] == dv and r["mode"] == mode and r["s0"] in base]
    if not sh: continue
    med = lambda k: np.nanmedian([r.get(k, np.nan) for r in sh])
    line = "%-5s %-6s %3d " % (dv, mode, len(sh)) + " ".join("%6.2f" % (med(k) * (100 if k in ("lane", "span", "mean", "std", "rms") and False else 1)) for k in K)
    if dv != ref:
      b = lambda r, k: base[r["s0"]][k]
      line += " | %d/%d  %d/%d  %d/%d" % (sum(r["lane"] > b(r, "lane") for r in sh), len(sh), sum(r["std"] > b(r, "std") for r in sh), len(sh), sum(r["inert"] > b(r, "inert") for r in sh), len(sh))
      bb = [base[r["s0"]] for r in sh]
      line += "\n      reference on these %d: " % len(bb) + " ".join("%s %.2f" % (k, np.nanmedian([x.get(k, np.nan) for x in bb])) for k in ("mph", "lane", "std", "rms", "mean", "inert", "jit"))
    print(line)
