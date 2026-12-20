"""Offline replay. Delays apply to changes around the recorded trajectory."""

import numpy as np
from itertools import product
from mpc import Preview
from additive import Preview as Additive
from policy import fit

from scipy.signal import butter, sosfiltfilt, find_peaks

beta = fit()


from physics import dynamics, segments, main, later, lower, aux, reference

lanes = aux["lanes"]


def grid(lags=(7,)):
    return list(
        product(lags, [0.06381780666, 0.092], [0.2, 0.35], [0, 0.25], [0.8, 1, 1.2])
    )


def simulate(windows, cases, policy=beta, feedback=True, impulse=0, additive=False, empirical=None):
    # axes: scenario x window x IFC mode (off, MPC with queue, MPC ignoring queue) flattened for speed
    A = np.array(windows)
    n = len(A)
    N = A.shape[1]
    shape = (len(cases), n, 3)
    C = np.repeat(np.array(cases), n * 3, axis=0)
    lag, gain, tau, extra, stiff = C.T
    heading=np.zeros(len(lag))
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
    Z, B, X, Q, weight = [np.zeros((len(mode), N)) for _ in range(5)]
    yaw = np.zeros_like(Z)
    center = np.zeros_like(Z)
    hist_u = np.zeros_like(Z)
    controller = (Additive if additive else Preview)(len(mode))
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
            if empirical is not None:
                # Independent command-to-yaw sensitivity model. Integrate
                # heading without sideslip in this alternative only.
                B[:, k]=v*np.deg2rad(Z[:,k-30:k-6][:,::-1]@empirical)
                heading+=.05*(B[:,k-1]+B[:,k])
                X[:,k]=X[:,k-1]+.1*heading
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
        if k<8:
            continue
        adj=controller.step(stamp,center[:,k]/100,yaw[:,k]*np.pi/180*v,
                            hist_u[:,k-7:k+1],good,mode)
        if k<95:
            controller.trim.fill(0)
            continue
        weight[:,k]=adj
        err=req-m-B[:,k]
        # Local proportional, feedforward and friction response. Integral residual fixed.
        dz = (
            0.5 * (Q[:, k] + R[row, k] * (prop(err) - prop(d - m)))
            + extra * (err - (d - m))
            + adj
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
