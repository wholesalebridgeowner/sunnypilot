"""Side-push size per swing-time band, any drive list and speed band (same method as quickband.py). Prints numbers only."""
import sys
from base import *
def bands(r, mode, lo, hi):
  d = D(r); N = 1600; W = windows(d, mode, 0, 86400, lo/2.237, hi/2.237, N, 800, .8)
  if len(W) < 3: return (len(W),) + (np.nan,)*5
  f = np.fft.rfftfreq(N//10, .1); Pa = 0
  for i in W:
    a = mm(d.ay[i:i+N], 10)[::10]; a = a - np.polyval(np.polyfit(np.arange(len(a)), a, 2), np.arange(len(a))); Pa = Pa + np.abs(np.fft.rfft(a*np.hanning(len(a))))**2
  s = lambda a, b: np.sqrt(Pa[(f >= a) & (f < b)].sum()/len(W))
  return len(W), s(.05, .15), s(.15, .25), s(.25, .7), s(.7, 1.5), s(.05, 1.5)
lo, hi = float(sys.argv[1]), float(sys.argv[2])
print("%s-%s mph %-22s %3s | slow 7-20 s | 4-7 s | quick 1.4-4 s | fast <1.4 s | all" % (sys.argv[1], sys.argv[2], "", "n"))
for a in sys.argv[3:]:
  r, m, lab = a.split("=")
  print("%-30s %3d | %5.2f | %5.2f | %5.2f | %5.2f | %5.2f" % (lab, *bands(r, m, lo, hi)), flush=True)
