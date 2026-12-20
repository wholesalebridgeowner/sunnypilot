import numpy as np


def data(f, s, e):
    r = dict(np.load(f + ".npz"))
    lane = r["lane"]
    t, x, c, q, width, ok = lane[(lane[:, 0] >= s) & (lane[:, 0] < e)].T

    def past(k, i):
        v = r[k]
        return v[np.searchsorted(v[:, 0], t, "right") - 1, i]

    v = past("cs", 1)
    X = np.stack(
        [x / 100, np.r_[0, np.diff(x)] / 0.5 / 100, past("pose", 1) * np.pi / 180 * v],
        1,
    )
    Y = q * v**2
    good = (
        (c > 0.65)
        & (ok > 0)
        & (past("cs", 2) > 0)
        & (past("pid", 6) > 0)
        & (abs(past("gps", 1) - 62) < 3)
        & (abs(past("pose", 1)) < 1.5)
        & (abs(Y) < 0.55)
    )
    good[0] = False
    good[1:] &= good[:-1].copy()
    X = X[good]
    Y = Y[good]
    return X - X.mean(0), Y - Y.mean()


train = [
    ("today", 780, 958),
    ("today", 1200, 1310),
    ("today", 1352, 1426),
    ("today", 1482, 1574),
]
test = [
    ("today", 960, 1140),
    ("today", 1886, 1954),
    ("today", 1967, 2015),
    ("ref", 47994, 48032),
]


def fit():
    x, y = (np.concatenate(v) for v in zip(*(data(*p) for p in train)))
    return np.linalg.solve(x.T @ x + 0.1 * np.eye(3), x.T @ y)


if __name__ == "__main__":
    b = fit()
    print(b)
    for p in train + test:
        x, y = data(*p)
        print(
            p,
            len(x),
            np.linalg.lstsq(x, y, rcond=None)[0].round(2),
            np.corrcoef(x @ b, y)[0, 1].round(3),
            np.std(y - x @ b).round(3),
            y.std().round(3),
        )
