"""How the camera's plan further ahead reacts to where the truck is in the lane (45-62 mph, hands off, straight).
des_T = 2*psi(T)/(v*T) - k(0), the software's own rule, for action times T. First: which T reproduces the logged request.
Then des_T regressed on the truck's present turn, sideways speed and lane offset (right +), 60 ms late."""
import sys, os, glob, numpy as np
os.chdir("../man")
from base import D, windows, mm
r = sys.argv[1]; Z = [np.load(f) for f in sorted(glob.glob("../q/plans/%s_*.npz" % r))]; Z = [q for q in Z if len(q["t"])]
T = np.concatenate([q["t"] for q in Z]); Kp = np.concatenate([q["k"] for q in Z]); o = np.argsort(T); T, Kp = T[o], Kp[o]; TI = (10*(np.arange(33)/32)**2)[:Kp.shape[1]]; d = D("00000" + r)
cs = np.sign(np.nansum((np.nan_to_num(d.ay)*np.nan_to_num(d.g("act")))[d.v > 15])); ay = mm(np.nan_to_num(d.ay*cs), 15); off = mm(np.nan_to_num(d.o), 25); vy = np.gradient(mm(off, 25), .01); des = d.g("des"); HT = (.3, .4, .5, .6, .7, .8, 1., 1.25, 1.5, 2.)
psi = np.concatenate([np.zeros((len(Kp), 1)), np.cumsum((Kp[:, 1:] + Kp[:, :-1])/2*np.diff(TI), 1)], 1)     # per unit speed
DT_ = np.array([[2*np.interp(h, TI, q)/h for h in HT] for q in psi]) - Kp[:, :1]; j = np.clip(np.searchsorted(T, d.t, "right") - 1, 0, len(T) - 1); X, Y, de = [], [], []
for i in windows(d, "ram", 0, 86400, 45/2.237, 62/2.237, 2500, 1250, .6):
  k = np.arange(i, i + 2500, 5); kk = k[(d.t[k] - T[j[k]]) < .06]; q = DT_[j[kk]]*d.v[kk][:, None]**2; q = q*(np.sign(np.sum(q[:, 2]*np.nan_to_num(des[kk]))) or 1)
  L = kk - 6; A = np.c_[ay[L], vy[L], off[L]]; X.append(A - A.mean(0)); Y.append(q - q.mean(0)); de.append(des[kk] - np.nanmean(des[kk]))
if not X: print(r, "none"); sys.exit()
np.savez("../weave/hz_%s.npz" % r, X=np.concatenate(X), Y=np.concatenate(Y), de=np.concatenate(de), n=len(X))
