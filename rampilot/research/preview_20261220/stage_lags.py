"""Diagnostic associations from private per-stream exports. Never transmit data."""
from pathlib import Path
import sys
import numpy as np
from scipy.signal import butter, sosfiltfilt, correlate

# All vectors left positive. Filter is for retrospective diagnostics ONLY.
def peaks(x, y, dt, lo, hi):
    steps = np.arange(round(lo/dt), round(hi/dt)+1)
    r = correlate(y, x, method="fft")[len(x)-1+steps]
    r /= np.linalg.norm(x)*np.linalg.norm(y) + 1e-15
    i = np.argmax(r)
    return steps[i]*dt, r[i]


def stages(raw):
    cc = raw["cc"]
    def held(key, col, t):
        a = raw[key]
        i = np.searchsorted(a[:, 0], t, side="right")-1
        if min(i)<0 or max(t-a[i, 0]) > .16:
            raise ValueError("gap")
        return a[i, col]
    results = []
    for start in np.arange(cc[0, 0]+1, cc[-1, 0]-20, 20):
        t = start+np.arange(2000)*.01
        h = lambda key, col: held(key, col, t)
        try:
            if (not h('cc', 2).all() or h('car', 7).any() or
                min(h('car', 2)) < 20 or h('mdl', 5).any()):
                continue
            x = np.array([h('cc', 3), h('co', 2), h('car', 3), -h('pose', 4),
                          h('acc', 3), (h('mdl', 2)+h('mdl', 3))/2])
        except ValueError:
            continue
        if not np.isfinite(x).all() or np.std(x[0]) < .012:
            continue
        # Remove slowly changing bank/offset. Lateral accelerometer includes gravity.
        f = sosfiltfilt(butter(2, [.18, .7], fs=100, btype='bandpass', output='sos'), x)
        pairs = [(0, 1, 0, .15), (1, 2, 0, 1.25), (2, 3, -.6, .6),
                 (3, 4, -.6, .6), (3, 5, 0, 1.6), (1, 3, 0, 1.5)]
        results.append([peaks(f[i], f[j], .01, low, high) for i,j,low,high in pairs])
    return np.array(results)


if __name__ == "__main__":
    # Raw files stay private. Each stream has monotonic seconds, segment index,
    # then cc: active/request, co: sent, car: speed/angle/rate/driver/EPS/pressed,
    # pose: angular xyz, acc: raw xyz, mdl: left/right/curvature/change.
    for arg in sys.argv[1:]:
        blocks = [dict(np.load(p)) for p in arg.split(',')]
        raw = {}
        for k in ('cc', 'co', 'car', 'pose', 'acc', 'mdl'):
            x = np.vstack([b[k] for b in blocks])
            raw[k] = x[x[:, 0].argsort()]
        z = stages(raw)
        print(Path(arg.split(',')[0]).stem, len(z))
        for name, pairs in zip(('request-output', 'output-angle', 'angle-yaw',
                                'yaw-accel', 'yaw-lane', 'output-yaw'), z.transpose(1,0,2)):
            ok = pairs[:,1] >= .5
            print(name, sum(ok), np.round(np.percentile(pairs[ok,0], [25,50,75]),3)
                  if ok.any() else 'unresolved', round(np.median(pairs[:,1]),2))
