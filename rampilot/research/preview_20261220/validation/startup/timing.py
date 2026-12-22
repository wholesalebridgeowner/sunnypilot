"""Blocked prediction check. No samples from the prediction horizon enter features."""

from rapid import load
from scipy.signal import butter, sosfilt
import numpy as np

a = load("46f")
windows = np.genfromtxt("../startup162/quick46f.csv", names=True, delimiter=",")
cut = np.median(windows["rough"])


def features(t):
    g = t + np.arange(400) * 0.05

    def prev(k, j):
        b = a[k]
        ts = (
            np.maximum(b[:, 0], b[:, 1])
            if k in ("gyroscope", "accelerometer")
            else b[:, 0]
        )
        ids = np.searchsorted(ts, g, "right") - 1
        assert min(ids) >= 0 and np.all(ts[ids] <= g)
        return b[ids, j]

    raw = np.column_stack(
        [
            prev("can", 1),
            prev("gyroscope", 2),
            prev("accelerometer", 2),
            prev("controlsState", 1),
            prev("accelerometer", 3),
        ]
    )
    y = sosfilt(
        butter(2, [0.75, 1.5], btype="bandpass", fs=20, output="sos"), raw, axis=0
    )
    return y


Y = np.array([features(t) for t in windows["t"]])
import sys

for target, extra in [(1, 0), (0, 1), (0, 2)]:
    for delay in [2, 5, 8]:
        tt = np.arange(80, 400 - delay)

        def design(cols):
            return np.concatenate(
                [Y[:, tt - l, :][:, :, cols] for l in [0, 1, 2, 4, 6, 8, 12, 16, 20]],
                axis=2,
            )

        cols = [j for j in range(5) if j != extra]
        out = Y[:, tt + delay, target]
        errors = []
        for X in (design(cols), design(cols + [extra])):
            e = np.empty_like(out)
            for test in np.array_split(np.arange(len(Y)), 4):
                train = (
                    np.arange(test[0])
                    if "--forward" in sys.argv
                    else np.setdiff1d(np.arange(len(Y)), test)
                )
                if not len(train):
                    e[test] = np.nan
                    continue
                x = X[train].reshape(-1, X.shape[-1])
                y = out[train].ravel()
                std = x.std(0)
                x = x / std
                coef = np.linalg.solve(
                    x.T @ x + len(y) * 0.002 * np.eye(x.shape[1]), x.T @ y
                )
                e[test] = (out[test] - (X[test] / std) @ coef) ** 2
            errors.append(e.mean(1))
        print(
            target,
            extra,
            delay,
            [
                round(
                    100
                    * (
                        1 - np.sqrt(np.nanmean(errors[1][k]) / np.nanmean(errors[0][k]))
                    ),
                    2,
                )
                for k in [windows["rough"] <= cut, windows["rough"] > cut]
            ],
        )
