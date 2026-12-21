"""Offline route holdouts. Left-positive. All model inputs joined backwards."""

import csv
import glob
import sys

import numpy as np


def emit(name, rows):
    with open(name + ".csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)


def back(t, x):
    j = np.searchsorted(x, t, "right") - 1
    if np.any(j < 0):
        raise ValueError("future preload")
    return j


def join(route):
    files = sorted(glob.glob("full_" + route + "_*.npz"))

    def get(k):
        a = np.concatenate([np.load(p)[k] for p in files])
        return a[np.argsort(a[:, 0], kind="stable")]

    keys = [
        "carControl",
        "sendcan",
        "can",
        "carState",
        "livePose",
        "controlsState",
        "modelV2",
        "liveDelay",
        "liveParameters",
        "deviceState",
    ]
    A = [get(k) for k in keys]
    _req, sent, echo = A[:3]
    seen = {}
    lat = []
    j = 0
    for a in echo:
        while j < len(sent) and sent[j, 0] <= a[0]:
            seen[tuple(sent[j, 2:])] = sent[j, 0]
            j += 1
        dt = a[0] - seen.pop(tuple(a[2:]), -1)
        if dt < 0.1:
            lat.append(dt * 1000)
    t = np.arange(max(x[0, 0] for x in A), min(x[-1, 0] for x in A), 0.05)
    ok = np.ones(len(t), bool)
    for k, x in enumerate(A):
        i = back(t, x[:, 0])
        ok &= t - x[i, 0] < [0.05, 0.06, 0.06, 0.05, 0.12, 0.05, 0.12, 0.6, 0.2, 2][k]
        A[k] = x[i]
    u, s, e, c, p, b, m, d, l, h = A
    v = c[:, 1]
    valid = (
        ok
        & (u[:, 2] > 0)
        & (c[:, 4] == 0)
        & (c[:, 5] == 0)
        & (m[:, 3] == 0)
        & (p[:, 4] > 0)
        & (v > 25)
        & (m[:, 2] > 0.65)
        & (m[:, 6] > 3)
        & (m[:, 6] < 4.5)
    )
    print(
        route,
        len(files),
        len(lat),
        len(sent),
        np.percentile(lat, [50, 95]),
        valid.sum() / 20,
        np.unique([np.load(f)["build"][0] for f in files]),
    )
    np.savez(
        route + ".npz",
        t=t,
        ok=valid,
        v=v,
        u=u[:, 1],
        s=s[:, 1],
        e=e[:, 1],
        wheel=c[:, 2],
        yaw=p[:, 1],
        acc=p[:, 2],
        y=m[:, 1],
        head=(m[:, 17] + m[:, 24] - 2 * m[:, 1]) / 36,
        plan=m[:, 4] * v * v,
        des=b[:, 1],
        i=b[:, 4],
        delay=d[:, 1],
        ratio=l[:, 2],
        stiff=l[:, 3],
        roll=l[:, 1],
        temp=h[:, 1],
        age=t - m[:, 5],
        press=c[:, 4],
        width=m[:, 6],
        sat=b[:, 6],
    )


def windows(d, n):
    return np.flatnonzero(
        np.convolve(d["ok"].astype(int), np.ones(n, dtype=int), "valid") == n
    )


def rms(x):
    return np.sqrt(np.mean(x * x))


def design(d, h):
    j = windows(d, 41 + h)[::4] + 40

    def block(keys):
        return np.column_stack(
            [d[k][j - l] for k in keys.split() for l in (0, 2, 5, 10, 20, 40)]
        )

    state = block("v yaw wheel roll acc")
    act = block("s u i")
    lane = block("y head")
    plan = block("plan des")
    seq = j[:, None] + np.arange(1, h + 1)
    turn = np.cumsum(d["yaw"][seq] * 0.05, axis=1)
    y = d["y"][j + h] - d["y"][j]
    target = np.column_stack(
        (
            np.rad2deg(turn[:, -1]),
            (turn * d["v"][seq]).sum(1) * 0.05,
            y,
            d["plan"][j + h],
            d["yaw"][j + h] * d["v"][j + h],
        )
    )
    base = np.column_stack(
        (
            np.rad2deg(d["yaw"][j] * h * 0.05),
            d["yaw"][j] * d["v"][j] * h * (h + 1) * 0.05**2 / 2,
            np.zeros(len(j)),
            plan[:, 0],
            state[:, 0] * d["yaw"][j],
        )
    )
    return (
        [
            state,
            np.c_[state, act],
            np.c_[state, act, lane],
            np.c_[state, act, lane, plan],
            plan,
        ],
        target,
        base,
        j,
    )


def fit(x, y):
    m = x.mean(0)
    sd = x.std(0) + 1e-7
    z = (x - m) / sd
    w = np.linalg.solve(
        z.T @ z + np.eye(z.shape[1]) * len(x) * 0.002, z.T @ (y - y.mean(0))
    )
    return lambda a: (a - m) / sd @ w + y.mean(0)


def load(r):
    return dict(np.load(r + ".npz"))


def forecast(D):
    rows = []
    for h in [6, 10, 20, 40]:
        X, Y, _, _ = design(D["433"], h)
        for r in ("462", "46b"):
            Z, T, B, j = design(D[r], h)
            for a, name in enumerate(
                ["state", "queue", "lane", "planner", "plan_only", "persist"]
            ):
                P = fit(X[a], Y)(Z[a]) if a < 5 else B
                for label, f in [
                    ("all", np.ones(len(j), bool)),
                    ("straight", abs(D[r]["plan"][j]) < 0.15),
                    ("bend", abs(D[r]["plan"][j]) > 0.5),
                ]:
                    if not f.any():
                        continue
                    err = np.sqrt(np.mean((P[f] - T[f]) ** 2, 0))
                    rows.append(
                        {
                            "route": r,
                            "group": label,
                            "n": f.sum(),
                            "seconds": h / 20,
                            "model": name,
                            "heading_deg": err[0],
                            "yaw_path_m": err[1],
                            "lane_m": err[2],
                            "plan_acc": err[3],
                            "yaw_acc": err[4],
                            "yaw_sd_ratio": P[f, 4].std() / T[f, 4].std(),
                        }
                    )
    emit("forecast", rows)


def events(D):
    rows = []
    for r, d in D.items():
        j = windows(d, 41) + 20
        for typ in ["reverse", "reduce"]:
            out = []
            last = -100
            for a in j:
                if a - last < 20:
                    continue
                side = np.sign(d["s"][a - 1])
                u = d["s"][a - 10 : a + 1] * side
                if u[:-1].max() < 0.06 or side * d["yaw"][a] <= 0:
                    continue
                if typ == "reverse":
                    if u[-1] > 0:
                        continue
                elif not (0 < u[-1] < 0.5 * u[:-1].max() <= u[-2]):
                    continue
                last = a
                w = d["yaw"][a + 1 : a + 21] * side
                n = int(np.cumprod(w > 0).sum())
                angle = np.cumsum(w[:n]) * 0.05
                out.append(
                    [
                        n / 20,
                        np.rad2deg(0 if n == 0 else angle[-1]),
                        0.05 * (angle * d["v"][a + 1 : a + n + 1]).sum(),
                        (d["y"][a + n] - d["y"][a]) * side,
                    ]
                )
            for p in [50, 90]:
                if out:
                    t, b, x, y = np.percentile(out, p, axis=0)
                    rows.append(
                        {
                            "route": r,
                            "event": typ,
                            "n": len(out),
                            "pct": p,
                            "duration": t,
                            "deg": b,
                            "yaw_path_m": x,
                            "lane_delta_m": y,
                        }
                    )
    emit("residual", rows)


if __name__ == "__main__":
    for route in sys.argv[1:]:
        join(route)
    if len(sys.argv) == 1:
        D = {r: load(r) for r in ["433", "462", "46b"]}
        forecast(D)
        events(D)
