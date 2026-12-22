import numpy as np


def wheel(v, angle, offset, ratio, k, roll):
    m, L, f, r, a = (
        2629.0,
        3.880000114440918,
        322493.0625,
        400553.875,
        1.707200050354004,
    )
    sf = m * (f * a - r * (L - a)) / (L**2 * f * r * k)
    return (
        -v
        * v
        * (
            np.deg2rad(angle - offset) / (ratio * L * (1 - sf * v * v))
            + 9.81 * roll / (1 / sf - v * v)
        )
    )


for route in ("433", "462", "46f", "472"):
    z = np.load("startup162/pose" + route + ".npy")
    n, t, v, ang, assist, off, sr, k, roll, fac, use, valid, des, press, blink, yaw = (
        z.T
    )
    for lo, hi in [(62, 75), (75, 81)]:
        sel = (
            (v >= lo * 0.44704)
            & (v < hi * 0.44704)
            & (assist == 1)
            & (press == 0)
            & (blink == 0)
            & np.all(np.isfinite(z), axis=1)
        )
        if not sel.any():
            continue
        x = wheel(v, ang, off, sr, k, roll)
        e = wheel(v, ang, off, sr, k + 0.1115, roll) - x
        print(
            route,
            lo,
            sel.sum(),
            np.round(np.median(z[sel][:, [6, 7, 9, 10]], 0), 4),
            "use",
            use[sel].sum(),
            "demand>.3",
            round(np.mean(abs(des[sel]) > 0.3), 3),
            "angle roll delta p95",
            np.percentile(abs(e[sel]), 95).round(4),
            "yaw corr",
            round(np.corrcoef(x[sel], (yaw * v)[sel])[0, 1], 3),
        )
