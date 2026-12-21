"""Offline only. RAM_LOG_READER module exposes read(filename) yielding cereal events."""

import os, importlib, sys
import numpy as np
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "controller"))
from src.now_rampilot_bend_strength import BendStrength

read = importlib.import_module(os.getenv("RAM_LOG_READER", "read")).read
root = Path(os.getenv("RAM_LOG_DIR", "."))


def make(route, indices, name):
    streams = defaultdict(list)
    for n in indices:
        for e in read(str(root / f"r{route}_{n}")):
            k = e.which()
            if not e.valid:
                continue
            t = e.logMonoTime
            if k == "controlsState":
                a = e.controlsState
                if a.lateralControlState.which() != "torqueState":
                    continue
                b = a.lateralControlState.torqueState
                row = [
                    a.lateralPlanMonoTime,
                    b.desiredLateralAccel,
                    b.actualLateralAccel,
                    b.error,
                    b.f,
                    b.active,
                    b.saturated,
                    b.output,
                ]
            elif k == "modelV2":
                m = e.modelV2
                if len(m.laneLines) != 4:
                    continue
                left, right = (m.laneLines[1], m.laneLines[2])
                pos = m.position
                stations = np.array([0.0, 18.0, 37.0, 55.0, 74.0])
                mid = (
                    np.interp(stations, left.x, left.y)
                    + np.interp(stations, right.x, right.y)
                ) / 2
                plan = np.interp(stations, pos.x, pos.y)
                row = [
                    m.action.desiredCurvature,
                    min(m.laneLineProbs[1], m.laneLineProbs[2]),
                    str(m.meta.laneChangeState) != "off",
                    (t - m.timestampEof) / 1e9,
                    *((mid - plan) * 100),
                    *(mid * 100),
                ]
            elif k == "livePose" and e.livePose.angularVelocityDevice.valid:
                row = [-e.livePose.angularVelocityDevice.z]
            elif k == "carState":
                a = e.carState
                row = [a.vEgo, a.steeringPressed, a.leftBlinker or a.rightBlinker]
            elif k == "carOutput":
                row = [e.carOutput.actuatorsOutput.torqueOutputCan]
            elif k == "liveParameters":
                row = [e.liveParameters.roll]
            elif k == "liveTorqueParameters":
                row = [e.liveTorqueParameters.latAccelFactorFiltered]
            elif k == "gpsLocationExternal":
                row = [e.gpsLocationExternal.speed]
            elif k == "clocks":
                row = [e.clocks.wallTimeNanos / 1e9 - t / 1e9]
            else:
                continue
            streams[k].append([t, *row])
    r = {k: np.array(a).T for k, a in streams.items()}
    t, stamp, d, w, err, ff, on, sat, u = r["controlsState"]

    def get(k):
        a = r[k]
        return a[1:, np.searchsorted(a[0], t, "right").clip(1) - 1]

    ix = np.searchsorted(r["modelV2"][0], stamp).clip(max=r["modelV2"].shape[1] - 1)
    mt, curv, conf, lc, age, l, p18, p37, p55, p74, m0, m18, m37, m55, m74 = r[
        "modelV2"
    ][:, ix]
    v, pr, bl = get("carState")
    (yaw,) = get("livePose")
    (sent,) = get("carOutput")
    (roll,) = get("liveParameters")
    (fac,) = get("liveTorqueParameters")
    (gps,) = get("gpsLocationExternal")
    A = BendStrength(2.0)
    boost = (
        np.array(
            [
                -175 * A.update(bool(h), vs, ds, rs * 9.81, fs, bool(cs))
                for h, vs, ds, rs, fs, cs in zip(on, v, d, roll, fac, lc)
            ]
        )
        if route == "46b"
        else t * 0
    )
    wall = (t / 1e9 + np.median(r["clocks"][1]) - 21600) % 86400
    np.savez(
        name,
        t=wall,
        model=-curv * v * v,
        request=-d,
        actual=yaw * v,
        deg=yaw * 180 / np.pi,
        can=sent,
        lane=l,
        boost=boost,
        conf=conf,
        speed=gps * 2.23694,
        vego=v,
        plan18=p18,
        plan37=p37,
        plan55=p55,
        plan74=p74,
        mid37=m37,
        mid74=m74,
        ok=(mt == stamp) & (on == 1) & (pr == 0) & (lc == 0) & (bl == 0) & (sat == 0),
        age=age + (t - mt) / 1e9,
        command=u * 350,
    )


if __name__ == "__main__":
    make("46b", range(84, 89), "today")
    make("433", range(192, 195), "decA")
    make("433", range(199, 207), "decB")
