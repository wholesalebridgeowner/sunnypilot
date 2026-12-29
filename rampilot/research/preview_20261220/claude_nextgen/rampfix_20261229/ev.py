"""Load a limit event at 100 Hz: everything in the controller's sign (+ = right). u = sent torque (-1..1, + = right)."""
import numpy as np
Q = "../q/"
EV = {"480": ("480", "18:26:32", 79, -8, 14), "462": ("462", "15:58:39", 78, -6, 14), "483": ("483", "16:24:14", 11, -5, 22)}
def load(name):
  r, hms, seg, a, b = EV[name]; z = np.load(Q + "inc_00000%s.npz" % r); D = z["data"]; C = {c: i for i, c in enumerate(z["cols"])}; g = lambda k: D[:, C[k]]
  w = g("wall"); o = np.flatnonzero(np.isfinite(w)); h, m, s = map(int, hms.split(":")); T = (np.nanmedian(w) - 21600)//86400*86400 + 21600 + h*3600 + m*60 + s
  t0 = g("t")[o[np.argmin(np.abs(w[o] - T))]]; t = g("t"); k = (t >= t0 + a - 1.5) & (t < t0 + b + 3); G = lambda c: np.nan_to_num(np.interp(np.arange(a - 1.5, b + 3, .01), t[k] - t0, np.nan_to_num(g(c)[k])))
  E = {c: G(c) for c in ("v", "des", "act", "p", "i", "f", "laf", "roll", "yaw", "pressed", "yl", "yr", "pl", "pr", "eps", "lat")}
  E["t"] = np.arange(a - 1.5, b + 3, .01)[:len(E["v"])]; E["u"] = -G("sent"); E["req"] = -G("out")*-1 if False else -G("cmd"); E["rg"] = E["roll"]*9.81; E["t0"] = t0
  gy = E["yaw"]*E["v"]; E["ay"] = gy*np.sign(np.corrcoef(gy, E["act"])[0, 1]); E["off"] = -(E["yl"] + E["yr"])/2  # + = truck right of centre, m
  return E
def mm(x, n): c = np.cumsum(np.concatenate([[0], np.pad(x, (n//2, n-1-n//2), "edge")])); return (c[n:] - c[:-n])/n
