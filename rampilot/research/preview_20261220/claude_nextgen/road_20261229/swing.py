"""Quarter-second trace of a cap event and how close it came to the lane lines. args: ROUTE8 HH:MM:SS secs_before secs_after"""
import sys, time, numpy as np
r, hms, b, a = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
z = np.load("inc_%s.npz" % r); D = z["data"]; D = D[np.isfinite(D[:, 1])]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda k: D[:, C[k]]
w = g("wall"); h, m, s = map(int, hms.split(":")); m0 = (np.nanmedian(w) - 21600) // 86400 * 86400 + 21600; T = m0 + h*3600 + m*60 + s
k = (w > T - b) & (w < T + a); f = lambda x: time.strftime("%H:%M:%S", time.gmtime(x - 21600)); W = w[k]; G = lambda c: g(c)[k]
sent = G("sent")*350 if np.nanmax(np.abs(G("sent"))) < 2 else G("sent"); cmd = G("cmd")*350 if np.nanmax(np.abs(G("cmd"))) < 2 else G("cmd")
mid = (G("yl") + G("yr"))*50; ok = (G("pl") > .5) & (G("pr") > .5)
print("time      mph   des   act  gyro | cmd  sent | mid cm (+left) pl pr | drv lat brake blinkL/R")
for t in np.arange(W[0], W[-1], .5):
  j = np.argmin(np.abs(W - t)); y = G("yaw")[j]*G("v")[j]
  print("%s.%d %4.0f %5.2f %5.2f %5.2f | %4.0f %4.0f | %4.0f %.2f %.2f | %d %d %d %d/%d" % (f(W[j]), int(W[j]%1*10), G("v")[j]*2.23694, G("des")[j], G("act")[j], y, cmd[j], sent[j], mid[j], G("pl")[j], G("pr")[j], G("pressed")[j], G("lat")[j], G("brake")[j], G("lblink")[j], G("rblink")[j]))
q = (W > T) & ok & (G("lat") > 0); H = 1.03
if q.any():
  L = -G("yl")[q] - H; R = G("yr")[q] - H; WQ = W[q]
  print("lane %.2f m | mid %+.0f .. %+.0f cm | closest left %.0f cm at %s | closest right %.0f cm at %s" % (np.median((G("yr") - G("yl"))[q]), mid[q].min(), mid[q].max(), 100*L.min(), f(WQ[L.argmin()]), 100*R.min(), f(WQ[R.argmin()])))
print("request vs sent >20 units: %.0f%% of ticks | driver pressed %.0f%% | BSM %d/%d lead %d" % (100*np.mean(np.abs(cmd - sent) > 20), 100*np.mean(G("pressed") > 0), np.nanmax(G("lbsm")), np.nanmax(G("rbsm")), np.nanmax(G("lead"))))
