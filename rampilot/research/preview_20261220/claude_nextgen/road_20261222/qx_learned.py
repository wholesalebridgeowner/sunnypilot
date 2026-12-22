"""Learned parameters at the start and end of each drive: are they carried over or reset?"""
import sys, numpy as np
from qx_common import load, central
print("%-6s %-9s | %-28s | %-28s | %s" % ("drive", "start", "first valid: ratio stiff offs", "last: ratio stiff offs", "delay first/last ms"))
prev = None
for name in sys.argv[1:]:
  d = load(name); LP = d["LP"]; v = LP[LP[:, 5] > 0.5] if LP.shape[1] > 5 else LP
  LD = d["LD"]
  f, l = v[0], v[-1]
  st = central(d, d["CS"][0, 0]) if d["mono2unix"] is not None else "?"
  # also the very first published sample (valid or not)
  a = LP[0]
  print("%-6s %-9s | %6.2f %5.3f %5.2f (raw %6.2f %5.3f) | %6.2f %5.3f %5.2f | %4.0f / %4.0f  (%.0f s to first valid)" % (
    name.split("/")[-1][-3:], st, f[2], f[3], f[4], a[2], a[3], l[2], l[3], l[4], 1000 * LD[0, 1], 1000 * LD[-1, 1], f[0] - LP[0, 0]))
