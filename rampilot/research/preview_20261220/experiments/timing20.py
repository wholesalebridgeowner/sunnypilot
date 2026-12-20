import numpy as np
from scipy.signal import butter, sosfiltfilt, find_peaks


def signals(f, start, end):
    r = np.load(f + ".npz")
    t = np.arange(start, end, 0.1)

    def at(k, j=1):
        x = r[k]
        return np.interp(t, x[:, 0], x[:, j])

    v = at("cs")
    m = at("lane", 3) * v**2
    pid = at("pid")
    u = at("sent")
    lane = at("lane")
    yaw = at("pose")
    cam = at("cam")
    gps = -np.gradient(at("gps", 3)) / 0.1
    conf = at("lane", 2)
    valid = (at("pid", 6) > 0.99) & (at("cs", 2) > 0.99) & (at("lane", 5) > 0.99)
    return (
        t,
        at("gps"),
        conf,
        valid,
        np.array(
            [
                m,
                pid,
                u,
                lane,
                yaw,
                cam,
                gps,
                at("pid", 3),
                at("pid", 5),
                at("lane", 4),
                at("pid", 2),
            ]
        ),
        at("delay"),
    )


def bp(x, lo=0.06, hi=0.23):
    return sosfiltfilt(butter(3, [lo, hi], fs=10, btype="bandpass", output="sos"), x)


def lag(x, y, p, lim=17):
    ii = np.where(p)[0]
    R = [np.corrcoef(x[ii], y[ii + j])[0, 1] for j in range(-lim, lim + 1)]
    return [float(round((np.argmax(R) - lim) / 10, 2)), float(round(max(R), 3))]


def check(f, start, end, lo=0.06, hi=0.23):
    t, v, c, g, X, delay = signals(f, start, end)
    p = (t >= start + 2) & (t < end - 2) & (c > 0.65) & g
    m, d, u, x, y, cam, gps, P, F, width, cmd = bp(X, lo, hi)
    vel = np.gradient(x) * 10
    print(
        f,
        start,
        end,
        "speed",
        v[p].mean().round(2),
        "duration",
        p.sum() / 10,
        "delay",
        np.median(delay[p]).round(3),
        "valid",
        g.mean(),
        "raw model/target",
        np.corrcoef(X[0, p], X[1, p])[0, 1].round(3),
    )
    print(
        "lane velocity -> model, model -> target, sent, gyro, camera, GPS, lane extreme, sent->gyro",
        lag(-vel, m, p),
        *[lag(m, k, p) for k in (d, u, y, cam, gps, -x)],
        lag(u, y, p)
    )
    print(
        "std m,d,u,x,y,cam,gps,P,F,width,cmd",
        np.std(np.array([m, d, u, x, y, cam, gps, P, F, width, cmd])[:, p], 1).round(4),
    )
    print(
        "gain u/m y/m m/lane m/vel",
        np.round(
            [z[p].std() / b[p].std() for z, b in [(u, m), (y, m), (m, x), (m, vel)]], 4
        ),
    )
    rows = []
    for sign in (-1, 1):
        for i in find_peaks(sign * m, distance=28, prominence=0.08)[0]:
            if (
                i < 20
                or i + 26 >= len(t)
                or not min(g[i - 16 : i + 26])
                or min(c[i - 16 : i + 26]) < 0.65
            ):
                continue

            def delta(j, k, l):
                return sign * (X[j, i + l] - X[j, i + k])

            rows.append(
                [
                    t[i],
                    delta(3, -10, 0),
                    delta(3, 0, 10),
                    delta(3, 10, 25),
                    delta(4, -10, 10),
                    delta(5, -10, 10),
                    sign * m[i],
                ]
            )
    if rows:
        a = np.array(rows)
        print(
            "peaks",
            len(a),
            "positive",
            (a[:, 1:] > 0).sum(0),
            "median",
            np.median(a[:, 1:], 0).round(3),
        )
    return rows


groups = [
    ("ref", 47994, 48032),
    ("full", 47994, 48032),
    ("today", 958, 1142),
    ("today", 1200, 1310),
    ("today", 1886, 1954),
    ("today", 1967, 2015),
]
if __name__ == "__main__":
    for z in groups:
        check(*z)
