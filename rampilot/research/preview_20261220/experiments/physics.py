"""Linear single-track model for log replay. SI units. No device I/O."""

import numpy as np
from scipy.linalg import expm
from scipy.signal import lfilter
from functools import lru_cache
from itertools import product

record = np.load("extended.npz")
aux = np.load("twin_data.npz")
train = [(780, 958), (1200, 1310), (1352, 1426), (1482, 1574)]
main = [(960, 1140)]
later = [(1886, 2019), (2060, 2098), (2280, 2393), (2419, 2440), (2463, 2481)]
lower = [
    (2866, 2987),
    (3783, 3818),
    (3858, 3886),
    (3914, 3953),
    (4007, 4057),
    (4068, 4119),
]


def segments(periods, lo=58, hi=65):
    data = record["today"]
    windows = []
    for start, end in periods:
        for j in range(
            np.searchsorted(data[:, 0], start),
            np.searchsorted(data[:, 0], end) - 159,
            160,
        ):
            x = data[j - 95 : j + 160]
            z = x[95:]
            if (
                min(x[:, 8]) == 0
                or max(np.diff(x[:, 0])) > 0.13
                or min(z[:, 10]) < 0.65
                or max(abs(z[:, 7])) > 1.5
                or not lo <= z[:, 11].mean() <= hi
            ):
                continue
            windows.append(x)
    return np.array(windows)


@lru_cache(None)
def dynamics(speed, tau, stiff=1.0, ratio=14.66, relax=0.6):
    # State: lateral velocity, yaw rate, front wheel angle, front/rear forces, heading, offset
    m = 2629.0
    I = 9283.659
    a = 1.7072
    b = 3.88 - a
    cf = 322493.0 * stiff
    cr = 400554.0 * stiff
    v = speed
    k = v / relax
    A = np.zeros((8, 8))
    A[0, [1, 3, 4]] = [-v, 1 / m, 1 / m]
    A[1, [3, 4]] = [a / I, -b / I]
    A[2, [2, 7]] = [-1 / tau, 1 / (tau * ratio)]
    A[3, [0, 1, 2, 3]] = k * np.array([-cf / v, -cf * a / v, cf, -1])
    A[4, [0, 1, 4]] = k * np.array([-cr / v, cr * b / v, -1])
    A[5, 1] = 1
    A[6, [0, 5]] = [1, v]
    F = expm(A * 0.1)
    return F[:7, :7], F[:7, 7]


def predict(win, lag, tau, stiff=1, ratio=14.66, relax=0.6):
    # Constant mean GPS speed within each short window. Predict changes about the mean.
    out = []
    for x in win:
        A, B = dynamics(round(x[95:, 11].mean() / 2.23694, 1), tau, stiff, ratio, relax)
        state = np.zeros(7)
        y = []
        for u in x[:, 2]:
            y.append(state[1])
            state = A @ state + B * u
        y = np.interp(np.arange(95, 255) - lag, np.arange(255), y)
        out.append(y - y.mean())
    return np.array(out)


def observed(win):
    y = np.radians(win[:, 95:, 7])
    return y - y.mean(1, keepdims=True)


def fit():
    z = segments(train)
    target = observed(z)
    results = []
    for lag, tau in product(
        [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10], [0.05, 0.1, 0.2, 0.35, 0.5, 0.7, 0.9]
    ):
        y = predict(z, lag, tau)
        gain = (y * target).sum() / (y * y).sum()
        results.append((np.mean((y * gain - target) ** 2), lag, tau, gain))
    return min(results)[1:]


def reference():
    b = record["ref"]
    out = []
    last = -999
    for i in range(95, len(b) - 159):
        if i < last + 160:
            continue
        x = b[i : i + 160]
        if (
            x[:, 8].min()
            and x[:, 10].min() > 0.65
            and np.max(np.diff(x[:, 0])) < 0.13
            and 60 <= x[:, 11].mean() <= 64
            and max(abs(x[:, 7])) < 1.5
        ):
            out.append(b[i - 95 : i + 160])
            last = i
    return np.array(out)


if __name__ == "__main__":
    lag, tau, gain = fit()
    print("fit", lag, tau, gain)
    for name, win in [
        ("train", segments(train)),
        ("main", segments(main)),
        ("later", segments(later)),
        ("lower", segments(lower)),
        ("Dec7", reference()),
    ]:
        o = observed(win)
        y = predict(win, lag, tau, ratio=16.65 if name == "Dec7" else 14.66) * gain
        print(
            name,
            len(win),
            "speed",
            win[:, 95:, 11].mean().round(2),
            "r",
            np.corrcoef(o.flatten(), y.flatten())[0, 1].round(3),
            "RMSE",
            np.degrees(np.mean((o - y) ** 2) ** 0.5).round(4),
            "actual predicted SD",
            np.degrees([o.std(), y.std()]).round(4),
        )
