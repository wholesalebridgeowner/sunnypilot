from reader import msgs, L
import numpy as np
from pathlib import Path


def fields(p):
    return [
        p.stiffnessFactor,
        p.steerRatio,
        p.angleOffsetAverageDeg,
        p.stiffnessFactorStd,
        p.valid,
        p.stiffnessFactorValid,
    ]


def audit(k):
    data = []
    cache = []
    ends = []
    build = set()
    s = a = press = assist = rev = fac = float("nan")
    for f in sorted(
        Path("private65", k).glob("*/qlog.zst"), key=lambda p: int(p.parent.name)
    ):
        n = int(f.parent.name)
        for x in msgs(f):
            w = x.which()
            if w == "initData":
                build.add(x.initData.gitCommit[:10])
                for it in x.initData.params.entries:
                    if it.key == "LiveParametersV2":
                        with L.from_bytes(it.value) as e:
                            cache.append([n, *fields(e.liveParameters)])
            if w == "sentinel":
                ends.append((n, str(x.sentinel.type)))
            if not x.valid:
                continue
            if w == "carState":
                y = x.carState
                s = y.vEgo
                a = y.steeringAngleDeg
                press = y.steeringPressed
                rev = str(y.gearShifter) == "reverse"
            if w == "carControl":
                assist = x.carControl.latActive
            if w == "liveTorqueParameters":
                fac = x.liveTorqueParameters.latAccelFactorFiltered
            if w == "liveParameters":
                data.append(
                    [
                        n,
                        x.logMonoTime * 1e-9,
                        *fields(x.liveParameters),
                        s,
                        a,
                        press,
                        assist,
                        rev,
                        fac,
                    ]
                )
    z = np.array(data)
    c = np.array(cache)
    np.savez("startup162/" + k + ".npz", rows=z, cache=c)
    print(
        k, build, ends[-1:], len(c), c[0].round(5), z[[0, -1], 2:5].round(5), flush=True
    )


if __name__ == "__main__":
    for k in ["472", "46f", "470", "471"]:
        audit(k)
