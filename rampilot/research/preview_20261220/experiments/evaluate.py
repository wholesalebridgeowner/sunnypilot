import numpy as np
import replay as rp
from detector import detect
from itertools import product

lanes = np.load("today.npz")["lane"]


def evaluate(start, end, offset=0):
    x = rp.a[(rp.a[:, 0] >= start - 10) & (rp.a[:, 0] < end)]
    mask = detect(x, lanes)
    spec = [(0, 0.55, 0, 3), (2, 0.55, 1, 3), (2, 0.55, 1, 3)]
    B, Z = rp.run(x, spec, np.column_stack([mask * 0, mask, mask * 0 + 1]))
    assert np.max(abs(B[:, 0])) < 1e-10
    T, V, O, D, M, P, U, Y, OK, Lane, Conf, GPS, pose = x.T
    y = Y * GPS / 2.23694 * np.pi / 1.8
    js = np.array(
        [
            j
            for j in range(np.searchsorted(T, start) + offset, len(T) - 159, 160)
            if min(Conf[j : j + 160]) > 0.65
            and max(abs(Y[j : j + 160])) < 1.5
            and 60 <= np.mean(GPS[j : j + 160]) <= 64
        ]
    )
    if not len(js):
        return
    jj = js[:, None] + np.arange(160)

    def delta(v):
        b = rp.band(v[..., jj])
        return 100 * (b[:, 1:] / b[:, :1] - 1)

    return np.concatenate([delta(y + 100 * B), delta(U + Z)], axis=-1), mask[jj].mean(1)


def report(groups):
    data = [evaluate(*p) for p in groups]
    q = np.concatenate([r[0] for r in data if r is not None], axis=-2)
    med = np.median(q, axis=-2)
    print(
        "intervals",
        groups,
        "windows",
        q.shape[-2],
        "mean engagement",
        round(np.concatenate([r[1] for r in data if r is not None]).mean(), 2),
    )
    for i, label in enumerate(["detector", "ungated"]):
        v = med[:, i]
        print(
            label,
            "median",
            np.median(v, 0).round(2),
            "worst",
            v.max(0).round(2),
            "all six lower",
            sum((v < -1e-6).all(1)),
            "of",
            len(v),
        )


early = [
    (960, 1140),
    (1200, 1311),
    (1352, 1426),
    (1482, 1574),
    (1608, 1632),
    (1668, 1693),
]
late = [(1886, 2019), (2060, 2098)]
if __name__ == "__main__":
    for p in [early[:1], early, late, early + late]:
        report(p)
    rp.cases = list(product([1.2, 1.86, 2.5], [2, 4, 6, 8], [0.25, 0.55], [0, 0.25]))
    rp.G, rp.L, rp.H, rp.F = np.array(rp.cases).T[:, :, None]
    for p in [early, late]:
        report(p)
