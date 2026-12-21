"""Read owner-provided rlogs. Save only to private scratch. No I/O with a vehicle."""

import importlib
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np


def extract(route, segment):
    read = importlib.import_module(os.environ.get("RAM_LOG_READER", "read")).read
    rows = defaultdict(list)
    for event in read(
        str(Path(os.environ.get("RAM_LOG_DIR", ".")) / f"r{route}_{segment}")
    ):
        k = event.which()
        t = event.logMonoTime / 1e9
        if k == "initData":
            rows["build"].append(event.initData.gitCommit[:10])
            continue
        if not event.valid:
            continue
        if k in ("sendcan", "can"):
            for frame in getattr(event, k):
                if frame.address != 166 or frame.src != (128 if k == "can" else 0):
                    continue
                b = frame.dat
                if len(b) == 8:
                    rows[k].append([t, ((b[1] & 7) * 256 + b[2] - 1024) / 350, *b])
            continue
        if k not in (
            "carState",
            "livePose",
            "controlsState",
            "carControl",
            "carOutput",
            "liveParameters",
            "modelV2",
            "liveDelay",
            "accelerometer",
            "deviceState",
            "clocks",
            "liveCalibration",
        ):
            continue
        a = getattr(event, k)
        if k == "carState":
            r = [
                a.vEgo,
                a.steeringAngleDeg,
                a.steeringTorque,
                a.steeringPressed,
                a.leftBlinker or a.rightBlinker,
                a.steeringTorqueEps,
            ]
        elif k == "livePose":
            w = a.angularVelocityDevice
            r = [
                -w.z,
                -a.accelerationDevice.y,
                a.accelerationDevice.z,
                a.inputsOK and a.sensorsOK and a.posenetOK and w.valid,
                a.velocityDevice.x,
                a.velocityDevice.y,
            ]
        elif k == "controlsState":
            if a.lateralControlState.which() != "torqueState":
                continue
            b = a.lateralControlState.torqueState
            r = [
                -b.desiredLateralAccel,
                -b.actualLateralAccel,
                b.output,
                b.i,
                b.error,
                b.saturated,
                a.lateralPlanMonoTime / 1e9,
            ]
        elif k == "carControl":
            r = [a.actuators.torque, a.latActive]
        elif k == "carOutput":
            r = [a.actuatorsOutput.torqueOutputCan / 350]
        elif k == "liveParameters":
            r = [a.roll, a.steerRatio, a.stiffnessFactor]
        elif k == "liveCalibration":
            if len(a.rpyCalib) != 3:
                continue
            r = list(a.rpyCalib)
        elif k == "liveDelay":
            r = [a.lateralDelay]
        elif k == "clocks":
            r = [(a.wallTimeNanos / 1e9 - 21600) % 86400]
        elif k == "accelerometer":
            if len(a.acceleration.v) != 3:
                continue
            r = [a.acceleration.v[1]]
        elif k == "deviceState":
            if not len(a.cpuTempC):
                continue
            r = [np.mean(a.cpuTempC)]
        elif k == "modelV2":
            if len(a.laneLines) != 4 or len(a.position.x) < 3:
                continue
            l, h = (
                a.laneLines[1:3]
                if isinstance(a.laneLines, list)
                else (a.laneLines[1], a.laneLines[2])
            )
            r = [
                (l.y[0] + h.y[0]) / 2,
                min(a.laneLineProbs[1:3])
                if isinstance(a.laneLineProbs, list)
                else min(a.laneLineProbs[1], a.laneLineProbs[2]),
                str(a.meta.laneChangeState) != "off",
                -a.action.desiredCurvature,
                a.timestampEof / 1e9,
                h.y[0] - l.y[0],
            ]
            for path in (a.position, l, h):
                r.extend(np.interp([0, 5, 10, 18, 27, 37, 55], path.x, path.y))
            r.extend([a.velocity.x[0], a.velocity.y[0]])
        rows[k].append([t, *r])
    return dict(rows)


def job(item):
    route, segment = item
    dest = Path(f"full_{route}_{segment}.npz")
    if dest.exists():
        return
    data = extract(route, segment)
    tmp = dest.with_suffix(".part")
    with tmp.open("wb") as f:
        np.savez(f, **data)
    tmp.replace(dest)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    jobs = []
    for spec in sys.argv[1:]:
        route, lo, hi = spec.split(":")
        jobs.extend((route, i) for i in range(int(lo), int(hi) + 1))
    with ProcessPoolExecutor(4) as pool:
        for _ in pool.map(job, jobs):
            pass
