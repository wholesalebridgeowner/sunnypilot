import os, numpy as np, importlib

read = importlib.import_module(os.getenv("RAM_LOG_READER", "read")).read
from collections import defaultdict


def parse(f):
    a = defaultdict(list)
    wall = []
    for e in read(f):
        k = e.which()
        t = e.logMonoTime / 1e9
        if k == "clocks":
            wall.append(e.clocks.wallTimeNanos / 1e9 - 21600 - t)
        if not e.valid:
            continue
        if k == "livePose" and e.livePose.angularVelocityDevice.valid:
            a["y"].append([t, -e.livePose.angularVelocityDevice.z])
        if (
            k == "controlsState"
            and e.controlsState.lateralControlState.which() == "torqueState"
        ):
            b = e.controlsState.lateralControlState.torqueState
            a["control"].append([t, b.active, b.saturated, -b.desiredLateralAccel])
        if k == "carState":
            b = e.carState
            a["car"].append(
                [t, b.steeringPressed, b.leftBlinker or b.rightBlinker, b.vEgo]
            )
        if k == "carOutput":
            a["out"].append([t, e.carOutput.actuatorsOutput.torqueOutputCan])
        if k == "drivingModelData":
            b = e.drivingModelData
            l = b.laneLineMeta
            a["lane"].append(
                [
                    t,
                    50 * (l.leftY + l.rightY),
                    min(l.leftProb, l.rightProb),
                    l.rightY - l.leftY,
                    str(b.meta.laneChangeState) == "off",
                ]
            )
        if k == "gpsLocationExternal":
            b = e.gpsLocationExternal
            a["gps"].append([t, b.speed * 2.23694, b.bearingDeg, b.speedAccuracy])
        if k == "sentinel" and str(e.sentinel.type) == "endOfRoute":
            print("end", f, t)

    for k, v in a.items():
        a[k] = np.array(v)
    return a, np.median(wall)


import csv, sys
from scipy.signal import detrend


def band(y, fs, lo, hi):
    y = detrend(y)
    f = np.fft.rfftfreq(len(y), 1 / fs)
    spec = np.abs(np.fft.rfft(y)) ** 2 / len(y) ** 2
    return np.sqrt(2 * spec[(f >= lo) & (f < hi)].sum())


def scan(route, lo, hi):
    chunks = []
    walls = []
    seg = []
    for n in range(lo, hi):
        a, w = parse(route + "_" + str(n))
        chunks.append(a)
        if "car" in a and len(a["car"]):
            seg.append((a["car"][0, 0], n))
            walls.append(w)
    r = {
        k: np.vstack([a[k] for a in chunks if k in a])
        for k in ["lane", "out", "car", "gps", "control", "y"]
    }
    for k in r:
        r[k] = r[k][r[k][:, 0].argsort()]

    def sample(k, t):
        a = r[k]
        return a[
            np.searchsorted(a[:, 0], [t, t + 30])[0] : np.searchsorted(a[:, 0], t + 30)
        ].T

    nextok = 0
    for t in range(int(seg[0][0]) + 2, int(r["car"][-1, 0]) - 30, 3):
        if t < nextok:
            continue
        if any(
            np.max(np.diff(np.r_[t, sample(k, t)[0], t + 30])) > gap
            for k, gap in zip(
                ["lane", "out", "car", "gps", "control", "y"],
                [0.85, 0.31, 0.31, 1.6, 0.35, 0.35],
            )
        ):
            continue
        lt, l, conf, width, lc = sample("lane", t)
        gt, v, h, acc = sample("gps", t)
        ct, pr, bl, _ = sample("car", t)
        at, on, sat, d = sample("control", t)
        ot, o = sample("out", t)
        yt, y = sample("y", t)
        if (
            pr.any()
            or bl.any()
            or not lc.all()
            or not on.all()
            or sat.any()
            or conf.min() < 0.7
            or width.min() < 2.6
            or width.max() > 4.6
        ):
            continue
        heading = np.ptp(np.unwrap(h, period=360))
        if (
            v.min() < 57
            or v.max() > 88
            or np.ptp(v) > 6
            or heading > 2
            or abs(y.mean() * v.mean() / 2.237) > 0.11
        ):
            continue
        yt2, y2 = r["y"][(r["y"][:, 0] >= t - 4) & (r["y"][:, 0] < t + 33)].T
        if (
            len(y2) < 175
            or np.max(abs(np.convolve(y2, np.ones(10) / 10, "valid")))
            * v.mean()
            / 2.23694
            > 0.35
        ):
            continue
        reg = lambda ts, vals, fs: np.interp(t + np.arange(30 * fs) / fs, ts, vals)
        lane = reg(lt, l, 2)
        gyro = reg(yt, y, 5) * v.mean() / 2.237
        torque = reg(ot, o, 10)
        pos = max(n for st, n in seg if st <= t)
        wall = walls[np.searchsorted(np.array(seg)[:, 0], t, "right") - 1]
        yield dict(
            route=route,
            segment=pos,
            mono=t,
            central=round((t + wall) % 86400, 2),
            mph=v.mean(),
            heading=heading,
            span=np.ptp(lane),
            slow_cm=band(lane, 2, 0.06, 0.24),
            slow_yaw=band(gyro, 5, 0.06, 0.24),
            jitter_yaw=band(gyro, 5, 0.75, 1.5),
            slow_cmd=band(torque, 10, 0.06, 0.24),
            jitter_cmd=band(torque, 10, 0.75, 1.5),
        )
        nextok = t + 30


if __name__ == "__main__":
    for route, lo, hi in [("433", 191, 247), ("466", 0, 71), ("46b", 0, 132)]:
        rows = list(scan(route, lo, hi))
        print(route, len(rows), flush=True)
        if rows:
            with open("straight" + route + ".csv", "w") as f:
                wr = csv.DictWriter(f, fieldnames=rows[0])
                wr.writeheader()
                wr.writerows(rows)
