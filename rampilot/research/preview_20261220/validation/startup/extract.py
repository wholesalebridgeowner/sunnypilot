from reader import msgs
from pathlib import Path
import os, numpy as np


def extract(route):
    q = Path(os.environ["QB"])
    files = list(Path("private65", route).glob("*/qlog.zst")) or list(
        (q / "ql").glob("00000" + route + "--*/qlog.zst")
    )
    if not files:
        files = list((q / ("r" + route)).glob("*/rlog.zst"))
    rows = []
    build = set()

    def num(f):
        return int(f.parent.name.split("--")[-1])

    for f in sorted(files, key=num):
        s = ang = assist = offset = ratio = stiff = roll = fac = use = valid = lat = (
            pressed
        ) = signal = ts = float("nan")
        for e in msgs(f):
            k = e.which()
            t = e.logMonoTime * 1e-9
            if k == "initData":
                build.add(e.initData.gitCommit[:10])
            if not e.valid:
                continue
            if k == "carState":
                x = e.carState
                s = x.vEgo
                ang = x.steeringAngleDeg
                pressed = x.steeringPressed
                signal = x.leftBlinker or x.rightBlinker
                ts = t
            elif k == "carControl":
                assist = e.carControl.latActive
            elif k == "liveParameters":
                x = e.liveParameters
                offset = x.angleOffsetDeg
                ratio = x.steerRatio
                stiff = x.stiffnessFactor
                roll = x.roll
            elif k == "liveTorqueParameters":
                x = e.liveTorqueParameters
                fac = x.latAccelFactorFiltered
                use = x.useParams
                valid = x.liveValid
            elif (
                k == "controlsState"
                and e.controlsState.lateralControlState.which() == "torqueState"
            ):
                lat = (
                    e.controlsState.lateralControlState.torqueState.desiredLateralAccel
                )
            elif k == "livePose":
                x = e.livePose
                if (
                    x.angularVelocityDevice.valid
                    and x.inputsOK
                    and x.sensorsOK
                    and x.posenetOK
                    and t - ts < 0.16
                ):
                    rows.append(
                        [
                            num(f),
                            t,
                            s,
                            ang,
                            assist,
                            offset,
                            ratio,
                            stiff,
                            roll,
                            fac,
                            use,
                            valid,
                            lat,
                            pressed,
                            signal,
                            x.angularVelocityDevice.z,
                        ]
                    )
    np.save("startup162/pose" + route + ".npy", np.array(rows))
    print(route, len(files), len(rows), build, flush=True)


if __name__ == "__main__":
    for r in ("472", "46f", "433", "462"):
        extract(r)
