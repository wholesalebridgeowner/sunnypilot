import glob, re, sys, statistics as st
for K in ("2.18", "2.62"):
  R = []
  for f in sorted(glob.glob(sys.argv[1] % K)):
    for l in open(f):
      m = re.match(r"(\S+) (\S+ \S+) \| +(\d+) mph \| asked (\S+) of full \| hand (\d) \| +(\S+) cm farther (\w+) in 2 s \| room to that line +(\S+) -> +(\S+) cm", l)
      if l.startswith("#"): continue
      if not m: print("unreadable:", l[:120]); continue
      R.append((m[1], m[2], int(m[3]), float(m[4]), int(m[5]), float(m[6]), m[7], float(m[8]), float(m[9])))
  if not R: print(K, "no moments"); continue
  ev = [r for r in R if r[1].startswith("12/26 18:26")]; ot = [r for r in R if r not in ev]; d = sorted(r[5] for r in ot) or [0.]
  print("truck %s m/s2 per full torque: %d moments, %d in the Dec 26 swing. The other %d: median %.1f cm farther out in 2 s, 90%% under %.1f, most %.1f, over 10 cm: %d" % (K, len(R), len(ev), len(ot), st.median(d), d[int(.9*len(d))], d[-1], sum(x > 10 for x in d)))
  n = [r for r in ot if r[7] >= 0 > r[8]]; print("  over a lane line because of the rule: %s | room unknown (faint lines): %d" % (n or "none", sum(r[7] != r[7] for r in ot)))
  for r in sorted(ot, key=lambda r: -r[5])[:8]: print("   %s %s %d mph, asked %.2f of full, hand in the window %d: %.1f cm farther %s, room %.0f -> %.0f cm" % r)
