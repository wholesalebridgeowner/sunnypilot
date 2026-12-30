"""Where the slow lane weave (0.06-0.24 Hz) comes from. The lane motion y obeys y'' = ay - road, and the camera asks des = road - L(y) + n.
So y'' + L(y) = n + e with e = ay - des (what the steering did not deliver). y_e = the loop's answer to e alone (integrated in time from rest,
camera law kh*y' + ky*y, 60 ms late); y - y_e = what is left with perfect steering: camera noise and road entry.
Also des -> ay in the band: gain and lag. Right positive. 30 s pieces, hands off, no lane change."""
import sys, numpy as np, os
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../man"))
from base import D, windows, mm
r = sys.argv[1]; relaxed = len(sys.argv) > 2 and sys.argv[2] == "all"; d = D("00000" + r); N, WU = 3000, 1000
cs = np.sign(np.nansum((np.nan_to_num(d.ay)*np.nan_to_num(d.g("act")))[d.v > 15])); ay = d.ay*cs; des = d.g("des")
if relaxed: d.bad = d.bad & ~((np.minimum(d.g("pl"), d.g("pr")) < .5) & np.isfinite(d.o) & np.isfinite(d.ay))
def loop(e, kh, ky, lag=6):
  y = h = 0.; Y = np.empty(len(e)); B = [(0., 0.)]*lag
  for k in range(len(e)):
    hh, yy = B.pop(0); h += (e[k] - kh*hh - ky*yy)*.01; y += h*.01; B.append((h, y)); Y[k] = y
  return Y
f = np.fft.rfftfreq(N//10, .1); B = (f >= .06) & (f < .24); Q = (f >= .25) & (f < .7); J = (f >= .75) & (f < 1.5); hann = np.hanning(N//10)
def spec(x): x = mm(np.nan_to_num(x), 10)[::10]; t = np.linspace(-1, 1, len(x)); x = x - np.polyval(np.polyfit(t, x, 2), t); return np.fft.rfft(x*hann)
rms = lambda X, b=B: float(np.sqrt(2*np.sum(np.abs(X[b])**2)/np.sum(hann**2)/len(hann)))
rows = []
for lo, hi in ((40, 62), (62, 86)):
  for i in windows(d, "ram", 0, 86400, lo/2.237, hi/2.237, N + WU, N, .8):
    k = slice(i, i+N+WU); e = (ay - des)[k]; e = np.nan_to_num(e - np.nanmean(e)); s = slice(WU, None); Y = spec(d.o[k][s]); De, A, T = spec(des[k][s]), spec(ay[k][s]), spec(-d.g("sent")[k][s]*2.); rr = [rms(Y)*100]
    for kh, ky in ((1.1, .5), (.8, .35), (1.4, .7)): E = spec(loop(e, kh, ky)[s]); rr += [100*rms(E), 100*rms(Y - E)]
    X = np.sum(A[B]*np.conj(De[B])); rr += [100*rms(De), 100*rms(A), 100*rms(A - De), X.real, X.imag, np.sum(np.abs(De[B])**2), np.sum(np.abs(A[B])**2), 100*rms(T, J), 100*rms(A, J), 100*rms(A, Q), 100*rms(De, J), 100*rms(De, Q), np.nanmin(np.minimum(d.g("pl"), d.g("pr"))[k]), d.v[k].mean()*2.237, d.sod[i]]
    rows.append([lo] + rr)
np.savez("../weave/split_%s%s.npz" % (r, "_all" if relaxed else ""), R=np.array(rows).reshape(-1, 23))
