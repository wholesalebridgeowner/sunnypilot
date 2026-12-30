"""Control group: below 40 mph every build steers the same. Same 500 m of the same road, same direction, hands off. If the weave also rose there, the
truck or the road changed, not the software. Prints no positions."""
import sys, numpy as np
import qx_sameroad2 as S
from qx_common import load
from qx_where import metrics
rf, name = sys.argv[1:3]; L = 500.
ref = load(rf); G = ref["G"]; g = G[np.isfinite(G[:, 1])]; ref0 = (g[0, 1], g[0, 2]); R = S.build_ref(ref, ref0); W = S.windows(R, ref, L=L, step=L); d = load(name); t, s = S.station(R, d, ref0); idx = np.where(np.isfinite(s))[0]; ss, tt = s[idx], t[idx]; rows = []
for s0 in W:
  for a in np.where((ss[:-1] <= s0) & (ss[1:] > s0) & (np.diff(tt) < 3))[0][:1]:
    b = a + np.searchsorted(np.maximum.accumulate(ss[a:a + 1000]), s0 + L)
    if b >= len(ss) or ss[b] < s0 + L or np.any(np.diff(ss[a:b + 1]) < -5) or tt[b] - tt[a] > 60: continue
    m = metrics(d, np.interp(s0, ss[a:a + 2], tt[a:a + 2]), np.interp(s0 + L, ss[b - 1:b + 1], tt[b - 1:b + 1]))
    if not isinstance(m, str): rows.append([s0, m["mph"], m["conf"], m["lane"], m["inert"], m["inq"], m["req"]])
np.save("c40_%s_%s.npy" % (rf[-3:], name[-3:]), np.array(rows).reshape(-1, 7))
