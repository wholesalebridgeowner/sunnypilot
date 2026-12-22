"""Codex #160 asks: (1) paired, time-aligned separation of 2346cfd vs 59f3892 traces per clip (not peak magnitudes);
(2) validation of the model's 59f3892 response against the recorded 59f3892 drives at 45-55 mph (472 morning,
46f evening), including worst lane offsets. Per route so the recorded build is known."""
import os, numpy as np
import nextgen6 as N6, nextgen10 as N10, loop
from nextgen import *
from gfx import quick
import nextgen17 as N17, nextgen18 as N18
def per_quick(ay): return np.array([quick(ay[:, [j]])[0] for j in range(ay.shape[1])])
if __name__ == "__main__":
  r = os.environ["RT"]; lo, hi = float(os.environ.get("LO", 45)), float(os.environ.get("HI", 55)); z = np.load("plant_45_now.npz")
  W = N6.prep_laf((r,), lo, hi, (z["p"], float(z["w"])), N=2500); N6.set_gain(float(np.clip(2.0/np.median(W["laf"]) - 1.0, 0.0, None)))
  n = np.asarray(W["res"]).shape[1]; V = np.asarray(W["v"])[PRE:]*2.23694; skip = 500
  A = N17.run(W, "K.70/.78 59f3892", 0); B = N17.run(W, "K.80/.78", 0); R = recorded(W)
  print("## %s %g-%g mph: %d clips (%s)" % (r, lo, hi, n, " ".join("%.0f-%.0f" % (V[:, j].min(), V[:, j].max()) for j in range(n))))
  la = (W["off"][PRE:] - A["dy"])[skip:]*100; lb = (W["off"][PRE:] - B["dy"])[skip:]*100; lr = W["off"][PRE:][skip:]*100
  sep_lane = np.max(np.abs(lb - la), 0); sep_ay = np.max(np.abs(B["ay"] - A["ay"])[skip:], 0); sep_u = np.max(np.abs(B["u"] - A["u"])[skip:], 0)*350
  rms_lane = np.sqrt(np.mean((lb - la)**2, 0))
  print("paired separation 2346cfd - 59f3892 per clip: max lane cm " + " ".join("%.1f" % x for x in sep_lane) + " | rms lane cm " + " ".join("%.1f" % x for x in rms_lane)
        + " | max yaw x speed m/s2 " + " ".join("%.2f" % x for x in sep_ay) + " | max request units " + " ".join("%.0f" % x for x in sep_u))
  sA, sB, sR = N10.per_slow(W, A), N10.per_slow(W, B), N10.per_slow(W, R)
  wA, wB = N18.worst(W, A), N18.worst(W, B); wR = np.max(np.abs(lr - np.median(lr, 0)), 0)
  qA, qB, qR = per_quick(A["ay"]), per_quick(B["ay"]), per_quick(W["ays"][PRE:])
  print("slow cm   recorded " + " ".join("%.1f" % x for x in sR) + " | model 59f3892 " + " ".join("%.1f" % x for x in sA) + " | model 2346cfd " + " ".join("%.1f" % x for x in sB))
  print("worst cm  recorded " + " ".join("%.1f" % x for x in wR) + " | model 59f3892 " + " ".join("%.1f" % x for x in wA) + " | model 2346cfd " + " ".join("%.1f" % x for x in wB))
  print("quick     recorded " + " ".join("%.2f" % x for x in qR) + " | model 59f3892 " + " ".join("%.2f" % x for x in qA) + " | model 2346cfd " + " ".join("%.2f" % x for x in qB))
  c = lambda x, y: np.corrcoef(x, y)[0, 1] if len(x) > 2 else np.nan
  print("model vs recorded (59f3892 arm): slow median %.2f vs %.2f (r %.2f), worst median %.1f vs %.1f (r %.2f), quick median %.2f vs %.2f (r %.2f)" % (
    np.median(sA), np.median(sR), c(sA, sR), np.median(wA), np.median(wR), c(wA, wR), np.median(qA), np.median(qR), c(qA, qR)))
