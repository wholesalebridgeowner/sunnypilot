"""Offline paired perturbation replay. The baseline and both IFC variants experience the same imposed response delay."""

import numpy as np
from itertools import product
import replay as rp
from policy import fit
from evaluate import late, lanes
from scipy.signal import butter, sosfiltfilt, find_peaks

beta = fit()


def samples(start, end, n=160):
    x = rp.a[(rp.a[:, 0] >= start - 10) & (rp.a[:, 0] < end)]
    t = x[:, 0]
    for j in range(np.searchsorted(t, start), len(t) - n + 1, n):
        z = x[j - 95 : j + n]
        if len(z) != n + 95 or min(z[:, 8]) == 0 or np.max(np.diff(z[:, 0])) > 0.13:
            continue
        if n == 160 and (
            min(z[95:, 10]) <= 0.65
            or max(abs(z[95:, 7])) >= 1.5
            or not 60 <= z[95:, 11].mean() <= 64
        ):
            continue
        yield z


def simulate(windows, cases, policy=beta, nominal=3.5, feedback=True, impulse=0):
    # axes: scenario x window x IFC mode (off, detector, always) flattened for speed
    A = np.array(windows)
    n = len(A)
    N = A.shape[1]
    shape = (len(cases), n, 3)
    C = np.repeat(np.array(cases), n * 3, axis=0)
    lag, gain, alpha, extra, scale = C.T
    fraction = lag % 1
    lag = lag.astype(int)
    mode = np.tile(np.arange(3), n * len(cases))
    idx = np.arange(len(mode))
    row = np.tile(np.repeat(np.arange(n), 3), len(cases))
    T, V, O, D, M, P, U, Y, ok, Lane, conf, GPS, pose = A.transpose(2, 0, 1)
    stamps = np.searchsorted(lanes[:, 0], T, "right") - 1
    lane_now = lanes[stamps]
    R = 1 + (np.interp(V, [0, 10, 20, 30], [15, 13, 10, 5]) / V) ** 2

    def prop(e):
        return 0.78 * e * (0.5 + np.clip(abs(e) - 0.3, 0, 0.5))

    assert np.max(abs(R * prop(D - M) - P)) < 0.001
    Z, B, X, Q, pred, weight = [np.zeros((len(mode), N)) for _ in range(6)]
    yaw = np.zeros_like(Z)
    center = np.zeros_like(Z)
    hist_u = np.zeros_like(Z)
    (
        heading,
        energy,
        noise,
        gate,
        sm,
        sm2,
        active,
        lastsign,
        prev,
        count,
        etime,
        esign,
        ready,
        validlen,
    ) = np.zeros((14, len(mode)))
    from attenuate import pulse
    adj_request = np.zeros_like(Z)
    for k in range(N):
        v = V[row, k]
        u = U[row, k]
        o = O[row, k]
        d = D[row, k]
        m = M[row, k]
        if k >= 95:
            # Each delay is measured in 100ms samples. Re-time recorded output as well as the compensator.
            h = int(nominal)
            frac = nominal - h
            reference = (1 - frac) * O[row, k - h] + frac * O[row, k - h - 1]
            drive = (
                (1 - fraction) * (O[row, k - lag] + Z[idx, k - lag])
                + fraction * (O[row, k - lag - 1] + Z[idx, k - lag - 1])
                - reference
            )
            B[:, k] = (1 - alpha) * B[:, k - 1] + alpha * gain * drive
            if k == 95:
                B[:, k] += impulse
            heading += 0.1 * B[:, k - 1] / V[row, k - 1]
            X[:, k] = X[:, k - 1] + 0.1 * v * heading
            # request reacts to the changed scene. Residual road and model inputs remain recorded.
            if feedback:
                b0, b1, b2 = policy
                Q[:, k] = scale * (
                    b0 * X[:, k - 1]
                    + b1 * (X[:, k - 1] - X[:, k - 6]) / 0.5
                    + b2 * B[:, k - 1]
                )
        yaw[:, k] = pose[row, k] + np.degrees(B[:, k - 1] / v)
        hist_u[:, k] = o + Z[:, k - 1]
        stamp, lane, prob, _, width, off = lane_now[row, k].T
        age = T[row, k] - stamp
        center[:, k] = (
            lane + 100 * X[idx, np.maximum(0, k - np.rint(age * 10).astype(int))]
        )
        req = d + Q[:, k]
        good = (
            (prob > 0.65)
            & (age <= 0.6)
            & (off > 0)
            & (width > 2.5)
            & (width < 4.6)
            & (abs(yaw[:, k]) <= 1.5)
            & (abs(req) <= 0.55)
            & (abs(GPS[row, k] - 62.5) <= 4.5)
        )
        validlen = np.where(good, validlen + 1, 0)
        adj_request[:,k]=req
        if k<95:continue
        if (k-95)%5==0:
            sl=slice(k-39,k+1)
            trim=pulse(center[:,sl],yaw[:,sl],hist_u[:,sl],adj_request[:,sl],mode)
            trim=np.where((mode>0)&good,trim,0.)
        dev=u-hist_u[:,k-39:k+1].mean(1)
        mix=np.where(good,np.sign(dev)*np.clip(trim*np.sign(dev),0,abs(dev)),0)
        weight[:,k]=mix
        err=req-m-B[:,k]
        dz=.5*(Q[:,k]+R[row,k]*(prop(err)-prop(d-m)))+extra*(err-(d-m))-mix
        Z[:, k] = np.clip(u + dz, -1, 1) - u

    def out(x):
        return x[:, 95:].reshape(*shape, N - 95)

    return dict(
        motion=out(100 * B) + (Y * GPS / 2.23694 * np.pi / 1.8)[None, :, None, 95:],
        lane=out(100 * X) + Lane[None, :, None, 95:],
        cmd=out(Z) + U[None, :, None, 95:],
        target=out(Q) + D[None, :, None, 95:],
        displacement=out(X),
        change=out(B),
        weight=out(weight),
    )


def grid(lags=(3.5, 4, 6, 8), scales=(1.0,)):
    return list(product(lags, [1.46, 1.86, 2.2], [0.35, 0.65], [0, 0.25], scales))


def summary(windows, cases, **kwargs):
    o = simulate(windows, cases, **kwargs)
    print(
        "windows",
        len(windows),
        "recorded",
        np.median(
            rp.band(
                np.stack(
                    [x[95:, 7] * x[95:, 11] / 2.23694 * np.pi / 1.8 for x in windows]
                )
            ),
            0,
        ).round(2),
    )
    levels = np.concatenate(
        [
            rp.band(o["motion"]),
            rp.band(o["cmd"]),
            np.ptp(o["lane"], axis=-1)[..., None],
        ],
        axis=-1,
    )
    fail = (np.max(abs(o["displacement"]), -1) > 0.75) | (
        np.max(abs(o["change"]), -1) > 0.75
    )
    for lag in sorted(set(c[0] for c in cases)):
        ix = np.array([c[0] == lag for c in cases])
        print(
            "lag",
            lag,
            "failed",
            fail[ix].sum((0, 1)),
            "of",
            fail[ix].shape[0] * len(windows),
        )
        for i in (1, 2):
            pair = ~(fail[ix, :, 0] | fail[ix, :, i])
            data = levels[ix]
            change = 100 * (data[:, :, i] / data[:, :, 0] - 1)
            if pair.any():
                print(
                    i,
                    "pairs",
                    pair.sum(),
                    "median",
                    np.median(change[pair], 0).round(2),
                    "off/on slow jitter lane",
                    np.median(data[:, :, 0][pair], 0)[[0, 2, 6]].round(2),
                    np.median(data[:, :, i][pair], 0)[[0, 2, 6]].round(2),
                    "all lower",
                    np.mean((change[pair] < 0).all(1)).round(3),
                )


if __name__ == "__main__":
    main = list(samples(960, 1140))
    hold = [x for p in late for x in samples(*p)]
    for windows in [main, hold]:
        summary(windows, grid())
