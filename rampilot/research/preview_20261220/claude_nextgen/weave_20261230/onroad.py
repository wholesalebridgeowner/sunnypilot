"""What the branch would have asked for on the recorded drives (open loop): how often on, how big, how steep. Steering on, no hands, no lane change."""
import sys
sys.argv = [sys.argv[0], sys.argv[1]]
r = sys.argv[1]
import real as RL
from wv2 import *
d = D("00000" + r); X = plan_T(r, d); dl = (X[:, HT.index(.9)] - X[:, 0]); L = RL.LA.LookAhead(); des = np.nan_to_num(d.g("des")); v = np.maximum(d.v, .1); press = d.g("pressed") > .5; lc = d.g("lc") > .5; lat = d.lat; out = np.zeros(len(v)); w = np.zeros(len(v))
nanv = ~np.isfinite(d.v); v = np.nan_to_num(v); v = np.maximum(v, .1)
for i in range(len(v)):
  s = float(dl[i]/v[i]**2) if np.isfinite(dl[i]) else None
  out[i] = L.update(bool(lat[i]), float(v[i]), float(des[i]/v[i]**2), s, bool(press[i]), bool(lc[i]))*v[i]**2; w[i] = L.straight
mid = lat & (v > 18.) & (v < 29.); hi = lat & (v >= 29.); m2 = mid & (w > 0); st = np.abs(np.diff(out))
print("%s | 40-65 mph steering on %5.1f min, look-ahead on %3.0f %% of it | size median %.3f, at the cap %2.0f %%, sum left/right %+.4f m/s2 | above 65 mph largest %.4f | biggest step per 10 ms %.3f, speed missing %d rows" % (r, mid.sum()/6000, 100*m2.sum()/max(mid.sum(), 1), np.median(np.abs(out[m2])) if m2.any() else 0, 100*np.mean(np.abs(out[m2]) > .0499) if m2.any() else 0, out[m2].mean() if m2.any() else 0, np.abs(out[hi]).max() if hi.any() else 0, st.max(), nanv.sum()))
