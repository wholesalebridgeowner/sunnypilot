from timing20 import *


def raw(f, start, end, threshold=0.05):
    t, v, c, g, X, delay = signals(f, start, end)
    # Use accepted target sampled at 10 Hz. Require persistent changes in opposite direction.
    m, d, u, x, y, cam, gps, P, F, width, cmd = X
    rows = []
    sign = 0
    for k in range(20, len(t) - 26):
        s = int(np.sign(d[k]))
        if not s or s == sign or min(s * d[k : k + 3]) < threshold:
            continue
        prior = sign
        sign = s
        if not prior or not min(g[k - 15 : k + 26]) or min(c[k - 15 : k + 26]) < 0.65:
            continue
        rows.append(
            [
                t[k],
                s * (x[k] - x[k - 10]),
                s * (x[k + 10] - x[k]),
                s * y[k],
                s * y[k + 10],
                s * (y[k + 10] - y[k]),
                s * (cam[k + 10] - cam[k]),
                s * (u[k] - u[k - 10]),
                s * (d[k + 5] - d[k]),
                s * (x[k + 25] - x[k + 10]),
                s * (x[k - 5] - x[k - 10]),
                s * (x[k] - x[k - 5]),
                s * (y[k - 5]),
                s * (u[k - 5] - u[k - 10]),
            ]
        )
    if rows:
        a = np.array(rows)
        print(
            f,
            start,
            threshold,
            len(a),
            "positive",
            (a[:, 1:] > 0).sum(0),
            "median",
            np.median(a[:, 1:], 0).round(3),
        )
    return rows


if __name__ == "__main__":
    for th in [0.05, 0.03, 0.07]:
        for z in groups:
            raw(*z, th)
