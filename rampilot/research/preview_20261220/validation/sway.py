"""Camera versus yaw on predeclared straights. Never publish positions."""

import csv
from pathlib import Path

import numpy as np
from identify import emit
from scipy.optimize import linear_sum_assignment
from scipy.signal import detrend

base = Path(__file__).resolve().parents[1] / "loop"


def cache(r):
    return dict(np.load("private_" + r + ".npz"))


def measure(d, t):
    grid = t + np.arange(60) * 0.5

    def pick(k, i):
        a = d[k]
        return np.interp(grid, a[:, 0], a[:, i])

    v = pick("car", 1)
    yaw = pick("yaw", 1) * v
    lane = pick("lane", 1)

    def band(x):
        return np.fft.rfft(detrend(x) * np.hanning(60))[2:8] / 30 / np.sqrt(0.375)

    f = np.arange(2, 8) / 30
    camera = band(lane)
    physical = -band(yaw) / (2 * np.pi * f) ** 2

    def mag(x):
        return np.linalg.norm(x) * 100 / np.sqrt(2)

    def alignment(a, b):
        return np.vdot(a, b).real / np.linalg.norm(a) / np.linalg.norm(b)

    def phase(a, b):
        return np.angle(np.vdot(a, b), deg=True)

    learn = d["learn"]
    index = np.searchsorted(learn[:, 0], t, "right") - 1
    assert index >= 0
    return {
        "minutes": (t - learn[0, 0]) / 60,
        "stiff": learn[index, 1],
        "ratio": learn[index, 2],
        "cam_cm": mag(camera),
        "cam_high_cm": mag(camera[1:]),
        "yaw_high_cm": mag(physical[1:]),
        "yaw_equiv_cm": mag(physical),
        "lane_yaw_cos": alignment(camera, physical),
        "phase_deg": phase(camera, physical),
        "lane_acc_cos": alignment(camera, -band(pick("yaw", 2))),
        "width_cm": mag(band(pick("lane", 3))),
        "speed": v.mean() / 0.44704,
    }


def location(d, t):
    grid = t + np.array([2, 15, 28])
    return np.array([np.interp(grid, d["gps"][:, 0], d["gps"][:, k]) for k in [1, 2]]).T


def select(r, d):
    if r != "462":
        with open(base / f"straight{r}.csv", newline="") as f:
            return [int(a["mono"]) for a in csv.DictReader(f)]
    out = []
    for t in range(int(d["car"][0, 0]) + 5, int(d["car"][-1, 0]) - 34, 3):
        if out and t - out[-1] < 30:
            continue

        def part(k, t=t):
            x = d[k]
            return x[(x[:, 0] >= t) & (x[:, 0] < t + 30), 1:]

        car, ctrl, gps, y, l = map(part, ["car", "ctrl", "gps", "yaw", "lane"])
        if (
            min(
                len(car) / 270,
                len(ctrl) / 270,
                len(gps) / 28,
                len(y) / 140,
                len(l) / 55,
            )
            < 1
        ):
            continue
        v = gps[:, 2] / 0.44704
        if (
            car[:, 1:].any()
            or not ctrl[:, 0].all()
            or ctrl[:, 1].any()
            or not l[:, 3].all()
        ):
            continue
        if min(l[:, 1]) < 0.7 or min(l[:, 2]) < 2.6 or max(l[:, 2]) > 4.6:
            continue
        if (
            min(v) < 57
            or max(v) > 88
            or np.ptp(v) > 6
            or np.ptp(np.unwrap(gps[:, 3], period=360)) > 2
        ):
            continue
        if (
            abs(y[:, 0].mean() * v.mean() * 0.44704) > 0.11
            or max(abs(np.convolve(y[:, 0], np.ones(10) / 10, "valid")))
            * v.mean()
            * 0.44704
            > 0.35
        ):
            continue
        out.append(t)
    return out


def run():
    D = {r: cache(r) for r in ["433", "462", "466", "46b"]}
    T = {r: select(r, d) for r, d in D.items()}
    M = {r: [measure(d, t) for t in T[r]] for r, d in D.items()}
    loc = {r: np.array([location(d, t) for t in T[r]]) for r, d in D.items()}
    rows = []
    for r in ["462", "466", "46b"]:
        delta = loc[r][:, None] - loc["433"][None, :]
        metres = np.max(
            np.hypot(
                delta[..., 0], delta[..., 1] * np.cos(np.deg2rad(loc[r][:, None, :, 0]))
            )
            * 111320,
            axis=2,
        )
        mph = abs(
            np.subtract.outer(
                [x["speed"] for x in M[r]], [x["speed"] for x in M["433"]]
            )
        )
        print(r, len(M[r]), "closest metres", metres.min())
        for label, dist in [("speed", None), ("road", 200)]:
            cost = mph if not dist else mph + metres / 200
            valid = mph <= 2
            if dist:
                valid &= metres < dist
            for i, j in zip(*linear_sum_assignment(np.where(valid, cost, 1e6))):
                if not valid[i, j]:
                    continue
                rows.append(
                    dict(
                        route=r,
                        group=label,
                        mono=T[r][i],
                        ref=T["433"][j],
                        **M[r][i],
                        **{"ref_" + k: v for k, v in M["433"][j].items()},
                    )
                )
    with open(base / "pairs.csv", newline="") as f:
        for p in csv.DictReader(f):
            if p["route"] != "46b":
                continue
            i, j = int(p["mono"]), int(p["dec7_mono"])
            rows.append(
                dict(
                    route="46b",
                    group="original",
                    mono=i,
                    ref=j,
                    **measure(D["46b"], i),
                    **{"ref_" + k: v for k, v in measure(D["433"], j).items()},
                )
            )
    emit("sway", rows)
    for r, d in D.items():
        a = d["learn"]
        highway = d["car"][d["car"][:, 1] > 25, 0]
        if not len(highway):
            continue
        b = a[(a[:, 0] >= highway[0]) & (a[:, 0] <= highway[0] + 600)]
        print(
            r,
            "first highway min, stiffness first/10min/end",
            round((highway[0] - a[0, 0]) / 60, 2),
            b[0, 1],
            b[-1, 1],
            a[-1, 1],
        )
    for r in ["462", "466", "46b"]:
        for low, high in [(0, 999), (0, 30), (30, 999)]:
            sub = [
                z
                for z in rows
                if z["route"] == r
                and z["group"] == "speed"
                and low <= z["minutes"] < high
            ]
            if sub:
                print(
                    r,
                    low,
                    high,
                    len(sub),
                    np.round(
                        [
                            np.median([x[k] for x in sub])
                            for k in [
                                "minutes",
                                "stiff",
                                "cam_cm",
                                "ref_cam_cm",
                                "yaw_equiv_cm",
                                "ref_yaw_equiv_cm",
                                "lane_yaw_cos",
                                "ref_lane_yaw_cos",
                                "width_cm",
                                "ref_width_cm",
                            ]
                        ],
                        3,
                    ),
                )


if __name__ == "__main__":
    run()
