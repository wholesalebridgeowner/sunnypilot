"""The camera's reaction law per action time T, separated from the road: road = truck's turn - lane-relative acceleration.
des_T = c0*road + c1*road' + a*y'' + b*y' + g*y, y = truck right of the lane centre. Fitted on 0.05-0.5 Hz content (real-valued), 25 s pieces.
mode ram = steering on, hand = Mark steering (no loop through the steering: the clean check). Lag of the lane terms by grid."""
import sys, os, glob, numpy as np
os.chdir("../man")
from base import D, windows, mm
r, mode, lo, hi = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]); d = D("00000" + r); N = 2500
Z = [np.load(f) for f in sorted(glob.glob("../q/plans/%s_*.npz" % r))]; Z = [q for q in Z if len(q["t"])]; HT = (.45, .6, .7, .8, .9, 1., 1.25, 1.5)
if Z:
  T = np.concatenate([q["t"] for q in Z]); Kp = np.concatenate([q["k"] for q in Z]); o = np.argsort(T); T, Kp = T[o], Kp[o]; TI = (10*(np.arange(33)/32)**2)[:Kp.shape[1]]
  psi = np.concatenate([np.zeros((len(Kp), 1)), np.cumsum((Kp[:, 1:] + Kp[:, :-1])/2*np.diff(TI), 1)], 1); DK = np.array([[2*np.interp(h, TI, q)/h for h in HT] for q in psi]) - Kp[:, :1]; j = np.clip(np.searchsorted(T, d.t, "right") - 1, 0, len(T) - 1)
cs = np.sign(np.nansum((np.nan_to_num(d.ay)*np.nan_to_num(d.g("act")))[d.v > 15])); ay = np.nan_to_num(d.ay*cs); des = np.nan_to_num(d.g("mcurv"))*d.v**2 if mode == "hand" else np.nan_to_num(d.g("des"))
sd = np.sign(np.nansum((des*ay)[d.v > 15])) or 1; des = des*sd
f = np.fft.rfftfreq(N//10, .1); B = (f >= .05) & (f < .5); w = 2j*np.pi*f[B]; hann = np.hanning(N//10)
def S(x): x = mm(x, 10)[::10][:N//10]; t = np.linspace(-1, 1, len(x)); x = x - np.polyval(np.polyfit(t, x, 2), t); return x
F = lambda x: np.fft.rfft(x*hann)[B]
out = []
for i in windows(d, mode, 0, 86400, lo/2.237, hi/2.237, N, 1250, .8):
  k = slice(i, i+N); y = S(np.nan_to_num(d.o[k])); a = S(ay[k]); yd = np.gradient(mm(y, 3), .1); ydd = np.gradient(yd, .1); road = mm(a, 3) - ydd; rd = np.gradient(road, .1); q = [F(S(des[k]))]
  if Z and (d.t[k] - T[j[k]]).max() < .3:
    X = DK[j[k]]*d.v[k][:, None]**2; X = X*(np.sign(np.sum(X[:, 0]*ay[k])) or 1); q += [F(S(X[:, m])) for m in range(len(HT))]
  else: q += [np.full(B.sum(), np.nan + 0j)]*len(HT)
  out.append(np.stack([F(road), F(rd), F(ydd), F(yd), F(y)] + q))
np.savez("../weave/law_%s_%s_%d.npz" % (r, mode, lo), X=np.array(out), w=w)
