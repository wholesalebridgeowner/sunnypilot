"""Codex #237's challenge, my own code: four reference drives, 500 and 650 m, every drive with a known build. No positions printed."""
import sys, numpy as np
import qx_sameroad2 as S
from qx_common import load
from qx_where import metrics
rf, L = sys.argv[1], float(sys.argv[2]); ref = load("00000" + rf); G = ref["G"]; g = G[np.isfinite(G[:, 1])]; ref0 = (g[0, 1], g[0, 2]); R = S.build_ref(ref, ref0); W = S.windows(R, ref, L=L, step=L); rows = []
for name in "456 458 459 45d 45f 462 46b 46d 46f 472 474 473 475 476 47a 480 483 485 486".split():
  d = load("00000" + name); t, s = S.station(R, d, ref0); idx = np.where(np.isfinite(s))[0]
  if len(idx) < 50: continue
  ss, tt = s[idx], t[idx]
  for s0 in W:
    for a in np.where((ss[:-1] <= s0) & (ss[1:] > s0) & (np.diff(tt) < 3))[0][:1]:
      b = a + np.searchsorted(np.maximum.accumulate(ss[a:a + 1000]), s0 + L)
      if b >= len(ss) or ss[b] < s0 + L or np.any(np.diff(ss[a:b + 1]) < -5) or np.any(np.diff(tt[a:b + 1]) > 3) or tt[b] - tt[a] > 60: continue
      m = metrics(d, np.interp(s0, ss[a:a + 2], tt[a:a + 2]), np.interp(s0 + L, ss[b - 1:b + 1], tt[b - 1:b + 1]))
      if not isinstance(m, str): rows.append([int(name, 16), s0, m["mph"], m["conf"], m["lane"], m["inert"], m["inq"], m["req"]])
np.save("m4_%s_%d.npy" % (rf, L), np.array(rows).reshape(-1, 8)); print(rf, L, "stretches", len(W), "rows", len(rows))
