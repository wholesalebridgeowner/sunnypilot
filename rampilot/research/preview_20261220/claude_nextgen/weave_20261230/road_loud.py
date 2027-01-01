import numpy as np, time
from wv import brms
import shipmid
DT = .01; P = []
for lab, rs in (("16-18", ("456", "458", "459", "45d", "45f")), ("48cb", ("462",)), ("59f3", ("46f", "472", "474")), ("2346", ("473", "475", "476", "477", "47a", "480", "481", "482", "483", "485", "486", "488"))):
  for r in rs:
    z = np.load("../q/inc_00000%s.npz" % r); a = z["data"]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda n: a[:, C[n]]; v = g("v"); ay = g("yaw")*v; off = np.nanmedian(g("wall") - g("t")) - 21600; mph = v*2.23694
    ok = (g("lat") > .5) & ~(g("pressed") > .5) & ~((g("lblink") > .5) | (g("rblink") > .5) | (g("lc") > .5)) & (mph > 45) & (mph < 55.5) & np.isfinite(ay) & np.isfinite(g("des")) & np.isfinite(g("act")); c = np.r_[0, np.cumsum(~ok)]; i = 0; L = 2500
    while i + L < len(ok):
      if c[i+L] != c[i]: i += 50; continue
      k = slice(i, i+L); m = shipmid.MS.MidSpeed(); sh = np.mean([m.update(True, v[j], g("des")[j], g("act")[j]) for j in range(i, i+L)])
      if sh < .25:
        o = -(g("yl")[k] + g("yr")[k])/2; w = np.minimum(g("pl")[k], g("pr")[k]); rd = g("des")[k]*100; q = ay[k]*100
        P.append((lab, r, time.strftime("%m/%d %H:%M", time.gmtime(np.nanmedian(g("wall")[k]) - 21600)), mph[k].mean(), brms(q[:, None], .25, .9, 0)[0], brms(rd[:, None], .25, .9, 0)[0], brms(q[:, None], .06, .24, 0)[0], np.std(np.nan_to_num(o - np.nanmean(o)))*100, np.mean(w < .5), np.abs(np.diff(g("angle")[k][::20])).mean()))
      i += L
for lab in ("16-18", "48cb", "59f3", "2346"):
  X = np.array([p[3:] for p in P if p[0] == lab], float); print("%-6s n %2d median quick %.1f, request quick %.1f, slow turning %.1f, lane std %.1f cm | by drive: %s" % (lab, len(X), *np.median(X[:, [1, 2, 3, 4]], 0), "  ".join("%s n%d %.1f" % (r, sum(p[1] == r for p in P if p[0] == lab), np.median([p[4] for p in P if p[1] == r])) for r in dict.fromkeys(p[1] for p in P if p[0] == lab))))
print("loudest pieces"); [print("  %-5s %s %s %.0f mph quick %.1f (request %.1f) slow %.1f lane std %.0f cm weak lines %.0f%% wheel %.2f" % (*p[:9][:8], 100*p[8], p[9])) for p in sorted(P, key=lambda p: -p[4])[:10]]
