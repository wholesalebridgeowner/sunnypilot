import numpy as np, time
f = lambda x: time.strftime("%H:%M:%S", time.gmtime(x - 6 * 3600)) + ("%.1f" % (x % 1))[1:]
z = np.load("inc_00000480.npz"); D = z["data"]; D = D[np.isfinite(D[:, 1])]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda k: D[:, C[k]]
w = g("wall"); mid0 = (np.nanmedian(w) - 21600) // 86400 * 86400 + 21600; a = mid0 + 18 * 3600 + 26 * 60
print("time        mph  mid  | plan  des   act  yaw*v | req   sent  lag | p     f    | drv prs")
for s in np.arange(a + 29.5, a + 45, .25):
  d = D[np.argmin(np.abs(w - s))]; G = lambda k: d[C[k]]
  print("%s %5.1f %4.0f | %5.2f %5.2f %5.2f %5.2f | %5.0f %5.0f %4.0f | %5.2f %5.2f | %4.0f %d" % (f(G("wall")), G("v") * 2.23694, (G("yl") + G("yr")) * 50, G("mcurv") * G("v") ** 2, G("des"), G("act"), G("yaw") * G("v"), G("cmd") * 350, G("sent") * 350, (G("cmd") - G("sent")) * 350, G("p"), G("f"), G("drv"), np.nan_to_num(G("pressed"))))
m = (w > a + 32) & (w < a + 43); print("share of time request differs from sent by >20 units: %.0f%%" % (100 * np.mean(np.abs(g("cmd")[m] - g("sent")[m]) * 350 > 20)))
