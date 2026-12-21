"""Offline replay score. Grid is used only after running the controller."""

from pathlib import Path
from functools import lru_cache
import csv
import numpy as np

base = Path("floor120")


@lru_cache(None)
def poses(route):
    a = np.vstack(
        [np.load(p)["livePose"] for p in Path(".").glob(f"full_{route}_*.npz")]
    )
    return a[a[:, 0].argsort()]


def band(y, fs, l, h, linear=False):
    x = np.arange(len(y))
    if linear:
        y = y - np.polyval(np.polyfit(x, y, 1), x)
    f = np.fft.rfftfreq(len(y), 1 / fs)
    return np.sqrt(2) * np.linalg.norm(np.fft.rfft(y)[(f >= l) & (f < h)]) / len(y)


def mm(x, n):
    return np.convolve(
        np.pad(x, (n // 2, n - 1 - n // 2), "edge"), np.ones(n) / n, mode="valid"
    )


def score(trace, route, t0):
    z = np.load(trace)
    grid = np.arange(3000) * 0.01
    assert z[0, 0] < 0.02 and z[-1, 0] > 29.96 and np.diff(z[:, 0]).max() < 0.04
    y, u, limited, d, dy, v, width, raw, obs = [
        np.interp(grid, z[:, 0], x) for x in z.T[1:]
    ]
    p = poses(route)
    j = np.searchsorted(p[:, 0], t0 + grid)
    assert min(j) > 0 and max(j) < len(p) and (p[j, 0] - p[j - 1, 0]).max() < 0.15
    yaw = np.interp(t0 + grid, p[:, 0], p[:, 1]) * v
    q = mm(raw, 100)
    ext = (abs(q) > 0.15) & (np.gradient(abs(q)) * 100 < -0.08)
    exit_y = (np.sign(q) * y * 100)[ext]
    out = exit_y.max() if len(exit_y) else ""
    sl = slice(500, None)
    return dict(
        slow=100 * band(mm(y[sl], 10)[::50], 2, 0.06, 0.24, True),
        peak=100 * abs(y[sl]).max(),
        margin=100 * min(width[sl] * 0.5 - abs(y[sl])),
        jit=band(u[sl], 100, 0.75, 1.5),
        sent=band(limited[sl], 100, 0.75, 1.5),
        rapid=band((yaw + dy)[sl], 100, 0.75, 1.5, True),
        quick=band((yaw + dy)[sl], 100, 0.25, 0.7, True),
        exit=out,
        ext_ticks=len(exit_y),
        yaw_corr=np.corrcoef(yaw, -raw)[0, 1],
        speed=v.mean() * 2.23694,
    )


if __name__ == "__main__":
    rows = []
    for line in open(base / "list.txt"):
        r, g, t, e, j = line.split()
        for i in [0, 1]:
            for k in (0.5, 0.6, 0.7):
                a = int(float(t))
                rows.append(
                    dict(
                        route=r,
                        group=g,
                        case=a,
                        mask=i,
                        k=k,
                        **score(base / f"held_{a}_{i}_{k}_22.npy", r, float(t)),
                    )
                )
    with (base / "per_window.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
