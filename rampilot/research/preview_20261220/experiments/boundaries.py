"""Check model reversals at native model sample times, without interpolating lane position."""

import numpy as np
from timing20 import groups


def audit(f, start, end, threshold=0.05):
    r = dict(np.load(f + ".npz"))
    L = r["lane"]
    step = round(0.5 / np.median(np.diff(L[:, 0])))

    def past(k, t):
        x = r[k]
        return x[np.searchsorted(x[:, 0], t, side="right") - 1]

    rows = []
    last = 0
    for j in range(2 * step, len(L) - 2 * step):
        t, center, conf, curve, width, off = L[j]
        if not start + 2 <= t < end - 2:
            continue
        m = curve * past("cs", t)[1] ** 2
        if abs(m) < threshold:
            continue
        sign = np.sign(m)
        if not last or sign == last:
            last = sign
            continue
        last = sign
        z = L[j - 2 * step : j + 2 * step + 1]
        if (
            z[:, 2].min() < 0.65
            or not z[:, 5].min()
            or not past("cs", t)[2]
            or not past("pid", t)[6]
        ):
            continue
        drift = sign * (center - L[j - step, 1])
        dw = sign * (width - L[j - step, 4]) * 50
        rows.append(
            [
                t,
                sign,
                drift,
                drift - dw,
                drift + dw,
                sign * past("pose", t)[1],
                sign * past("pose", t + 1)[1],
                sign * (L[j + 2 * step, 1] - center),
                sign * (past("sent", t + 1)[1] - past("sent", t - 1)[1]),
            ]
        )
    a = np.array(rows)
    print(
        f,
        start,
        threshold,
        "n",
        len(a),
        "prior opposing drift",
        sum(a[:, 2] < 0),
        "both lines",
        sum(np.max(a[:, 3:5], 1) < 0),
        "opposed yaw",
        sum(a[:, 5] < 0),
        "yaw following at 1s",
        sum(a[:, 6] > 0),
        "continued drift",
        sum(a[:, 7] < 0),
        "torque moved with request",
        sum(a[:, 8] > 0),
        "median signed",
        np.median(a[:, 2:], 0).round(3),
    )
    return a


if __name__ == "__main__":
    for h in [0.05, 0.03, 0.07]:
        for z in groups:
            audit(*z, h)
