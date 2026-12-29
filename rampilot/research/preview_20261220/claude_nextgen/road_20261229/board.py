"""One scoreboard line per drive and speed band from the 100 Hz trace. 20 s windows: engaged, no driver press, blinker or lane change,
3 s mean |yaw*v| < 0.25 m/s2. slow = camera lane midpoint .06-.24 Hz cm (both lines > .5); gpath = gyro-only path, same band, cm;
quick = yaw*v .25-.7 Hz cm/s2; shake = sent .7-3 Hz units; lim = % of ticks the request is > 10 units from what was sent;
revs = direction changes of the sent command per minute (after 0.2 s smoothing, > 10 units each side); mov = |sent| step share at the limit."""
import sys, numpy as np
r = sys.argv[1]; z = np.load(f"inc_{r}.npz"); D = z["data"]; D = D[np.isfinite(D[:, 0])]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda k: D[:, C[k]]
def band(y, fs, lo, hi):
  n = np.arange(len(y)); y = y - np.polyval(np.polyfit(n, y, 1), n); f = np.fft.rfftfreq(len(y), 1 / fs); s = np.abs(np.fft.rfft(y)) ** 2 / len(y) ** 2
  return float(np.sqrt(2 * s[(f >= lo) & (f < hi)].sum()))
t = g("t"); rows = []; T = np.arange(t[0], t[-1] - 20, 20)
for a in T:
  i, j = np.searchsorted(t, [a, a + 20])
  if j - i < 1900 or np.max(np.diff(t[i:j])) > .1: continue
  s = D[i:j]; G = lambda k: s[:, C[k]]
  if not (G("lat") > 0).all() or (G("pressed") > 0).any() or (G("lblink") > 0).any() or (G("rblink") > 0).any() or (np.nan_to_num(G("lc")) > 0).any(): continue
  v = G("v"); mph = v.mean() * 2.23694
  if mph < 40: continue
  tt = np.arange(a, a + 20, .05)[:400]; I = lambda k: np.interp(tt, t[i:j], np.nan_to_num(G(k)))
  yv = I("yaw") * I("v"); m3 = np.convolve(yv, np.ones(60) / 60, "valid")
  if np.max(np.abs(m3)) > .25: continue
  mid = (I("yl") + I("yr")) * 50; good = min(np.nanmin(G("pl")), np.nanmin(G("pr"))) > .5
  X = np.cumsum(np.cumsum(yv - yv.mean()) * .05) * .05; n = np.arange(400); X = X - np.polyval(np.polyfit(n, X, 2), n)
  u = I("sent") * 350; us = np.convolve(u, np.ones(4) / 4, "same"); w = us - np.convolve(us, np.ones(60) / 60, "same"); h = np.where(np.abs(w) > 10, np.sign(w), 0); h = h[h != 0]
  c100, s100 = G("cmd") * 350, G("sent") * 350
  rows.append([mph, band(mid, 20, .06, .24) if good else np.nan, 100 * band(X, 20, .06, .24), 100 * band(yv, 20, .25, .7), band(u, 20, .7, 3), 100 * np.mean(np.abs(c100 - s100) > 10), 3 * np.sum(np.diff(h) != 0), np.mean(np.abs(u))])
R = np.array(rows) if rows else np.zeros((0, 8))
for lo, hi in ((40, 62), (62, 72), (72, 90)):
  k = (R[:, 0] >= lo) & (R[:, 0] < hi)
  if k.sum() >= 4: print("%s %d-%d n%3d | mph %4.1f slow %5.2f gpath %5.2f quick %4.2f shake %5.1f lim %4.1f%% revs %4.1f effort %4.1f" % ((r[-3:], lo, hi, k.sum()) + tuple(np.nanmedian(R[k], axis=0))))
