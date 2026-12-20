import numpy as np
from itertools import product
from scipy.signal import butter, sosfiltfilt

d = np.load("morning.npz")
a = d["today"]
w = d["weights"]
tr = np.load("training.npz")
X = tr["X"]
Ytr = tr["Y"]
coef = np.linalg.solve(X.T @ X + np.eye(80), X.T @ Ytr)
cases = list(product([1.46, 1.86, 2.2], [2, 3, 4], [0.35, 0.65], [0, 0.25]))
G, L, H, F = np.array(cases).T[:, :, None]


def run(x, specs, mask):
    T, V, O, D, M, P, U, Yaw, OK, Lane, Conf, GPS, pose = x.T
    R = 1 + (np.interp(V, [0, 10, 20, 30], [15, 13, 10, 5]) / V) ** 2

    def prop(e):
        return 0.78 * e * (0.5 + np.clip(abs(e) - 0.3, 0, 0.5))

    assert (
        np.max(abs(R * prop(D - M) - P)) < 0.001
        and min(OK) > 0
        and max(np.diff(T)) < 0.13
    )
    Z = np.zeros((len(cases), len(specs), len(T)))
    B = np.zeros_like(Z)
    pred = np.zeros_like(Z)
    strength, rate, prior, shape = np.array(specs).T
    sm = 0.0
    sm2 = 0.0
    energy = 0.0
    noise = 0.0
    prev = 0.0
    gate = 0.0
    for k in range(8, len(T)):
        past = Z[np.arange(len(cases)), :, k - L[:, 0].astype(int)]
        B[..., k] = (1 - H) * B[..., k - 1] + H * G * past
        hist = O[k - 6 : k + 1] + Z[..., k - 7 : k]
        pred[..., k] = np.diff(hist, axis=-1)[..., ::-1] @ w
        pending = pred[..., k - 7 : k + 1][..., ::-1] @ np.array(
            [0.08, 0.08, 0, 0, 0, 0, 0.06, 0.1]
        )

        def cmd(adj):
            return 0.5 * R[k] * (prop(D[k] - M[k] - adj) - prop(D[k] - M[k])) - F * adj

        if k < 41:
            continue
        history = np.concatenate(
            (
                O[k - 39 : k + 1] + Z[..., k - 40 : k],
                pose[k - 39 : k + 1] + B[..., k - 40 : k] * 57.29578 / V[k - 40 : k],
            ),
            axis=-1,
        )
        now, near, far = np.moveaxis(history @ coef, -1, 0)
        energy += 0.045 * (abs(now) - energy)
        noise += 0.08 * (abs(hist[..., -1] - hist[..., -2]) - noise)
        gate += 0.08 * (np.clip((energy - 0.01) / (0.045 + noise * 2), 0, 1) - gate)
        gate = np.where(shape == 5, 0.75, gate)
        after = near + np.where(shape == 5, 0.75, gate) * (far - near)
        trim = -np.sign(now) * np.maximum(
            0, abs(now) - np.maximum(0, np.sign(now) * after)
        )
        adj = (
            gate
            * strength
            * np.where(
                shape == 0,
                trim,
                np.where(
                    shape == 1,
                    (after - now) * 0.5,
                    -0.15
                    * (
                        now + (np.where(shape == 5, 3, shape) - 2) * 0.5 * (after - now)
                    ),
                ),
            )
        )
        sm = sm + rate * (adj - sm)
        sm2 = sm2 + rate * (sm - sm2)
        scale = mask[k]
        Z[..., k] = (
            np.clip(
                U[k] + cmd(B[..., k] + pending * prior * scale) + sm2 * scale, -1, 1
            )
            - U[k]
        )
    return B, Z


def band(x):
    f = (
        np.fft.rfft((x - x.mean(-1, keepdims=True)) * np.hanning(160))
        * np.sqrt(2 / 0.375)
        / 160
    )
    return np.stack(
        [np.linalg.norm(f[..., i:j], axis=-1) for i, j in [(1, 4), (4, 12), (12, 25)]],
        -1,
    )
