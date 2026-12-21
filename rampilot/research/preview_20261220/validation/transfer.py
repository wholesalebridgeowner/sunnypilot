"""Independent full-rate mask and delayed-response model. No future inputs."""

import numpy as np
from audit import read
from identify import emit, glob, load, rms, windows
from scipy import signal


def rawcheck():
    clean = set()
    for r in ("433", "46b"):
        a = np.concatenate(
            [np.load(f)["carState"] for f in glob.glob("full_" + r + "_*.npz")]
        )
        times = np.sort(a[a[:, 4] > 0, 0])
        clean.update((r, int(t)) for t in times)
    match = read("matched.csv")
    old = {
        x["mono"]: int(x["dec7_mono"]) for x in read("pairs.csv") if x["route"] == "46b"
    }
    kept = []
    for row in match[::2]:
        key = row["pair"]
        bad = [
            (r, t)
            for r, j in [("46b", int(key)), ("433", old[key])]
            for t in range(j, j + 30)
            if (r, t) in clean
        ]
        if bad:
            print("exclude", key, bad)
        else:
            kept.append(key)
    for k in [
        "slow",
        "cmd",
        "rms",
        "peak",
        "hz",
        "jitter",
        "plan_phase",
        "torque_phase",
        "yaw_phase",
    ]:
        x = np.array([float(row[k]) for row in match if row["pair"] in kept]).reshape(
            -1, 2
        )
        print(k, len(x), np.round(np.median(x, 0), 3), sum(x[:, 0] > x[:, 1]))


def stage(d):
    j = windows(d, 81)[::2] + 40
    y = d["yaw"] * d["v"]
    w = (
        np.deg2rad(d["wheel"])
        * d["v"] ** 2
        / d["ratio"]
        / (3.88 + 0.0005 * d["v"] ** 2)
    )
    for source, target, name in [
        (d["e"], w, "wheel"),
        (w, y, "yaw"),
        (d["e"], y, "total"),
    ]:
        grid = []
        for lag in range(19):
            for tau in [0.10, 0.20, 0.27, 0.4, 0.6]:
                alpha = -np.expm1(-0.05 / tau)
                f = signal.lfilter([alpha], [1, alpha - 1], source)
                # Overlapping 0.5 s increments remove constant trim. Descriptive only.
                x = f[j - lag] - f[j - lag - 10]
                z = target[j] - target[j - 10]
                gain = np.clip(x @ z / (x @ x), 0, 6)
                grid.append((rms(z - gain * x), lag, tau, gain))
        err, lag, tau, gain = min(grid)
        yield {
            "stage": name,
            "delay": lag * 0.05,
            "tau": tau,
            "gain": gain,
            "rmse": err,
        }


def run():
    rawcheck()
    D = {r: load(r) for r in ["433", "462", "46b"]}
    rows = [dict(route=r, **k) for r, d in D.items() for k in stage(d)]
    emit("plant", rows)
    for r in rows:
        print(
            r["route"], r["stage"], [round(float(x), 4) for x in list(r.values())[2:]]
        )
    # Held out tests of previous IFC predictor, with original published weights.
    from pathlib import Path

    coef = np.loadtxt(
        Path(__file__).resolve().parents[1] / "earlier/ifc/weights.csv",
        delimiter=",",
        skiprows=1,
    )
    for r, d in D.items():
        j = windows(d, 21)[::2] + 12
        hist = d["e"][j[:, None] - np.arange(7) * 2]
        pred = -np.diff(hist, axis=1) @ coef
        y = d["yaw"] * d["v"]
        target = y[j[:, None] + [4, 8]] - y[j, None]
        print(
            r,
            "IFC persistence, forecast MAE",
            np.abs(target).mean(0),
            np.abs(target - pred).mean(0),
        )


if __name__ == "__main__":
    run()
