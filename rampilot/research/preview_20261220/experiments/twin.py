"""Offline replay. Delays apply to changes around the recorded trajectory."""

import numpy as np
from itertools import product
import replay as rp
from policy import fit
from evaluate import late, lanes
from scipy.signal import butter, sosfiltfilt, find_peaks

beta = fit()


from physics import dynamics, segments, main, later, lower, aux, reference

lanes = aux["lanes"]


def grid(lags=(7,)):
    return list(
        product(lags, [0.06381780666, 0.092], [0.2, 0.35], [0, 0.25], [0.8, 1, 1.2])
    )


def simulate(windows, cases, policy=beta, feedback=True, impulse=0):
    # axes: scenario x window x IFC mode (off, detector, always) flattened for speed
    A = np.array(windows)
    n = len(A)
    N = A.shape[1]
    shape = (len(cases), n, 3)
    C = np.repeat(np.array(cases), n * 3, axis=0)
    lag, gain, tau, extra, stiff = C.T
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
    states = np.zeros((len(mode), 7))
    speeds = np.round(GPS[:, 95:].mean(1) / 2.23694, 1)
    models = [dynamics(speeds[ri], t, st) for ri, t, st in zip(row, tau, stiff)]
    Aphys = np.array([x[0] for x in models])
    Bphys = np.array([x[1] for x in models])
    for k in range(N):
        v = V[row, k]
        u = U[row, k]
        o = O[row, k]
        d = D[row, k]
        m = M[row, k]
        if k >= 95:
            # Recorded path defines zero deviation. Only changes in steering propagate.
            drive = Z[idx, k - lag - 1] * gain
            states = np.einsum("ijk,ik->ij", Aphys, states) + Bphys * drive[:, None]
            if k == 95:
                states[:, 1] += impulse / v
            B[:, k] = v * states[:, 1]
            X[:, k] = states[:, 6]
            # request reacts to the changed scene. Residual road and model inputs remain recorded.
            if feedback:
                b0, b1, b2 = policy
                Q[:, k] = (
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
        sign = np.where(abs(req) > 0.05, np.sign(req), 0)
        count = np.where(good, np.where(sign == prev, count + 1, 1), 0)
        prev = sign
        event = (sign != 0) & (sign != lastsign) & (count >= 3)
        if k >= 7:
            matched = (
                event
                & (lastsign != 0)
                & (validlen >= 8)
                & (sign * (center[:, k] - center[:, k - 6]) < 0)
                & (np.min(sign[:, None] * yaw[:, k - 5 : k + 1], 1) < -0.04)
            )
            pair = (esign == -sign) & (k - etime > 12) & (k - etime < 70)
            ready = np.where(good, np.where(matched, pair, ready), 0)
            esign = np.where(good, np.where(matched, sign, esign), 0)
            etime = np.where(matched, k, etime)
            if k >= 7:
                vals = center[:, max(0, k - 110) : k + 1]
                valid = np.arange(vals.shape[1])[::-1] < validlen[:, None]
                span = np.max(vals, axis=1, where=valid, initial=-1e6) - np.min(
                    vals, axis=1, where=valid, initial=1e6
                )
                goal = ready * (k - etime < 70) * np.clip((span - 21) / 12, 0, 1)
                active = np.where(good, active + 0.08 * (goal - active), 0)
        lastsign = np.where(good, np.where(event, sign, lastsign), 0)
        if k < 8:
            continue
        hist = hist_u[:, k - 6 : k + 1]
        pred[:, k] = np.diff(hist, axis=-1)[:, ::-1] @ rp.w
        if k < 41:
            continue
        pending = pred[:, k - 7 : k + 1][:, ::-1] @ np.array(
            [0.08, 0.08, 0, 0, 0, 0, 0.06, 0.1]
        )
        now, near, far = (
            hist_u[:, k - 39 : k + 1] @ rp.coef[:40]
            + yaw[:, k - 39 : k + 1] @ rp.coef[40:]
        ).T
        energy += 0.045 * (abs(now) - energy)
        noise += 0.08 * (abs(hist[:, -1] - hist[:, -2]) - noise)
        gate += 0.08 * (np.clip((energy - 0.01) / (0.045 + noise * 2), 0, 1) - gate)
        adj = -0.15 * gate * (now + near + gate * (far - near))
        sm += 0.55 * (adj - sm)
        sm2 += 0.55 * (sm - sm2)
        if k < 95:
            continue
        mix = np.where(mode == 1, active, mode == 2)
        weight[:, k] = mix
        err = req - m - B[:, k] - mix * pending
        # Local proportional, feedforward and friction response. Integral residual fixed.
        dz = (
            0.5 * (Q[:, k] + R[row, k] * (prop(err) - prop(d - m)))
            + extra * (err - (d - m))
            + mix * sm2
        )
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
