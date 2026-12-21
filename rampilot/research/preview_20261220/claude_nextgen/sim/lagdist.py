"""Model-free reaction-time check per drive (Codex #120: recheck measured delay before relying on gain).
15 s windows, steering on, no press/blinker/lane change, given speed band. Band-pass 0.15-1.2 Hz.
 cmd->turn: lag of peak cross-correlation from sent torque to gyro side accel (yaw*speed).
 turn->wheel: lag from gyro side accel to the wheel angle (wheel sensor behind the truck = play/compliance).
Prints medians and quartiles only."""
import sys, numpy as np
from base import D, windows, band
def lag(x, y, fs=100, maxlag=1.0):
  n = len(x); X = np.fft.rfft(x, 2*n); Y = np.fft.rfft(y, 2*n); c = np.fft.irfft(np.conj(X)*Y)[:int(maxlag*fs)+1]
  c = c/np.sqrt(np.sum(x*x)*np.sum(y*y)); i = int(np.argmax(c)); return i/fs, c[i]
vlo, vhi = float(sys.argv[1]), float(sys.argv[2])
print("%-26s %4s | cmd->turn lag s (q25 med q75) corr | turn->wheel lag s (q25 med q75) corr" % ("", "n"))
for arg in sys.argv[3:]:
  r, lab = arg.split("=")
  d = D(r); W = windows(d, "ram", 0, 86400, vlo/2.237, vhi/2.237, 1500, 750, .4); A, B = [], []
  u = -d.g("sent"); ang = d.ang
  s1 = np.sign(np.nanmean([np.corrcoef(u[i:i+1500], d.ay[i:i+1500])[0, 1] for i in W[:40]])) if W else 1
  for i in W:
    k = slice(i, i+1500); uu = band(u[k]*s1, .15, 1.2, 100); ay = band(d.ay[k], .15, 1.2, 100); an = band(ang[k], .15, 1.2, 100)
    if not (np.isfinite(uu).all() and np.isfinite(ay).all() and np.isfinite(an).all()): continue
    l1, c1 = lag(uu, ay); s2 = np.sign(np.corrcoef(ay, an)[0, 1]); l2, c2 = lag(ay, an*s2)
    if c1 > .3: A.append((l1, c1))
    if c2 > .3: B.append((l2, c2))
  A, B = np.array(A).reshape(-1, 2), np.array(B).reshape(-1, 2)
  q = lambda Z: (np.percentile(Z[:, 0], 25), np.median(Z[:, 0]), np.percentile(Z[:, 0], 75), np.median(Z[:, 1])) if len(Z) else (np.nan,)*4
  print("%-26s %4d | %.2f %.2f %.2f  %.2f | %.2f %.2f %.2f  %.2f  (n %d/%d)" % (lab, len(W), *q(A), *q(B), len(A), len(B)), flush=True)
