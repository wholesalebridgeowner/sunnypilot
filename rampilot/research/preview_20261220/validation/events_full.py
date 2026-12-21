"""Native sample checks, independent from the resampled route arrays."""

import glob

import numpy as np
from identify import emit


def describe(r):
    def stream(k):
        a = np.concatenate([np.load(p)[k] for p in glob.glob("full_" + r + "_*.npz")])
        return a[np.argsort(a[:, 0])]

    send = stream("sendcan")
    echo = stream("can")
    req = stream("carControl")
    car = stream("carState")
    stage = stream("liveParameters")
    pose = stream("livePose")
    press = car[car[:, 4] > 0, 0]
    idx = np.searchsorted(req[:, 0], send[:, 0], "right") - 1
    torque = np.round(req[:, 1] * 350)
    x = np.round(send[:, 1] * 350)
    unique = (idx > 0) & (req[idx, 2] > 0) & (torque[idx] == x) & (torque[idx - 1] != x)
    lag = (send[:, 0] - req[idx, 0])[unique] * 1000
    prior = {}
    j = 0
    times = []
    for row in echo:
        while j < len(send) and send[j, 0] <= row[0]:
            prior[tuple(send[j, 2:])] = send[j, 0]
            j += 1
        dt = row[0] - prior.pop(tuple(row[2:]), -1)
        if 0 <= dt < 0.1:
            times.append(dt * 1000)
    # No interpolation across gaps. Compare against yaw-speed using a left-positive device axis.
    i = np.searchsorted(car[:, 0], pose[:, 0], "right") - 1
    take = (
        (i >= 0) & (pose[:, 0] - car[i, 0] < 0.04) & (car[i, 1] > 25) & (pose[:, 4] > 0)
    )
    accel = pose[take, 2]
    yaw = pose[take, 1] * car[i[take], 1]
    return {
        "route": r,
        "request_samples": len(lag),
        "request_send_median": np.median(lag),
        "request_send_p95": np.percentile(lag, 95),
        "echoes": len(times),
        "sent": len(send),
        "send_echo_median": np.median(times),
        "send_echo_p95": np.percentile(times, 95),
        "accel_yaw_corr": np.corrcoef(accel, yaw)[0, 1],
        "raw_press_samples": len(press),
        "stiff_step_down": min(np.diff(stage[:, 3])),
        "stiff_step_up": max(np.diff(stage[:, 3])),
    }


if __name__ == "__main__":
    emit("native", [describe(r) for r in ("433", "462", "46b")])
