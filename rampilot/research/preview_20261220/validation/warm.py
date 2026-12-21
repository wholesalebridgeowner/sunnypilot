"""Private scratch only. Keep position and all intermediate files local."""

import importlib
import os
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from identify import emit

ranges = {
    "433": (191, 246),
    "462": (0, 84),
    "463": (0, 39),
    "464": (0, 105),
    "465": (0, 14),
    "466": (0, 70),
    "467": (0, 0),
    "468": (0, 0),
    "469": (0, 0),
    "46a": (0, 0),
    "46b": (0, 131),
}


def extract(r):
    read = importlib.import_module(os.environ["RAM_LOG_READER"]).read
    rows = defaultdict(list)
    first, end = ranges[r]
    for i in range(first, end + 1):
        if r in ("463", "464", "465") and i not in (first, end):
            continue
        for e in read(f"{r}_{i}"):
            t = e.logMonoTime / 1e9
            k = e.which()
            if k == "liveParameters":
                a = e.liveParameters
                rows["learn"].append(
                    [t, a.stiffnessFactor, a.steerRatio, e.valid, a.valid, i]
                )
            if not e.valid:
                continue
            if k == "gpsLocationExternal":
                a = e.gpsLocationExternal
                rows["gps"].append([t, a.latitude, a.longitude, a.speed, a.bearingDeg])
            if k == "livePose":
                a = e.livePose
                if a.angularVelocityDevice.valid:
                    rows["yaw"].append(
                        [t, -a.angularVelocityDevice.z, -a.accelerationDevice.y]
                    )
            if k == "drivingModelData":
                a = e.drivingModelData.laneLineMeta
                rows["lane"].append(
                    [
                        t,
                        (a.leftY + a.rightY) / 2,
                        min(a.leftProb, a.rightProb),
                        a.rightY - a.leftY,
                        str(e.drivingModelData.meta.laneChangeState) == "off",
                    ]
                )
            if k == "carState":
                a = e.carState
                rows["car"].append(
                    [t, a.vEgo, a.steeringPressed, a.leftBlinker or a.rightBlinker]
                )
            if (
                k == "controlsState"
                and e.controlsState.lateralControlState.which() == "torqueState"
            ):
                a = e.controlsState.lateralControlState.torqueState
                rows["ctrl"].append([t, a.active, a.saturated, a.output])
    np.savez("private_" + r + ".npz", **rows)


def endpoints():
    out = []
    for r, (lo, hi) in ranges.items():
        a = np.load("private_" + r + ".npz")
        if "learn" not in a:
            continue
        b = a["learn"]
        first = b[(b[:, 3] > 0) & (b[:, 4] > 0)]
        if not len(first):
            continue
        for typ, row in [("first", b[0]), ("valid", first[0]), ("last", first[-1])]:
            out.append(
                {
                    "route": r,
                    "segment": int(row[5]),
                    "type": typ,
                    "from_first_s": round(row[0] - b[0, 0], 2),
                    "stiff": row[1],
                    "ratio": row[2],
                    "valid": int(row[3] * row[4]),
                    "first_seg": lo,
                    "last_seg": hi,
                }
            )
    emit("warm", out)


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as pool:
        list(pool.map(extract, ranges))
    endpoints()
