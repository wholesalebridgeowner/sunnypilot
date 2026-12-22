from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from extract_full import job
from reader import read
import numpy as np


def one(p):
    k = p.parent.parent.name
    i = int(p.parent.name)
    job((k, i))
    out = Path("imu_" + k + "_" + str(i) + ".npz")
    if out.exists():
        return
    data = {"gyroscope": [], "accelerometer": [], "pid": []}
    for e in read("r" + k + "_" + str(i)):
        w = e.which()
        if not e.valid:
            continue
        if w in ("accelerometer", "gyroscope"):
            a = getattr(e, w)
            v = a.acceleration.v if w == "accelerometer" else a.gyroUncalibrated.v
            if len(v) >= 3:
                data[w].append([a.timestamp * 1e-9, e.logMonoTime * 1e-9, *list(v)[:3]])
        if (
            w == "controlsState"
            and e.controlsState.lateralControlState.which() == "torqueState"
        ):
            a = e.controlsState.lateralControlState.torqueState
            data["pid"].append([e.logMonoTime * 1e-9, a.p, a.i, a.f])
    np.savez(out, **data)


if __name__ == "__main__":
    files = [
        p for k in ("46f", "472") for p in Path("../private65", k).glob("*/rlog.zst")
    ]
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(one, files))
    print(len(files))
