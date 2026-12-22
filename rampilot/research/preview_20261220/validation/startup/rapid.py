import numpy as np, sys, csv
from pathlib import Path


def rms(x, lo=0.75, hi=1.5):
    f = np.fft.rfftfreq(len(x), 0.01)
    y = x - np.polyval(np.polyfit(np.arange(len(x)), x, 1), np.arange(len(x)))
    return np.linalg.norm(np.fft.rfft(y)[(f >= lo) & (f < hi)]) * np.sqrt(2) / len(x)


def load(r):
    files = sorted(
        Path(".").glob("imu_" + r + "_*.npz"), key=lambda x: int(x.stem.split("_")[-1])
    )
    f = [np.load(str(p).replace("imu_", "full_")) for p in files]
    m = [np.load(p) for p in files]

    def get(k):
        a = np.vstack([p[k] for p in (m if k in m[0].files else f)])
        return a[a[:, 0].argsort()]

    return {
        k: get(k)
        for k in [
            "gyroscope",
            "accelerometer",
            "carState",
            "carControl",
            "pid",
            "modelV2",
            "livePose",
            "can",
            "controlsState",
            "liveCalibration",
        ]
    }


def analyze(r):
    a = load(r)
    rows = []
    t = int(a["pid"][0, 0]) + 1
    while t + 20 < a["pid"][-1, 0]:
        g = t + np.arange(2000) * 0.01
        t += 1

        def v(k, j):
            x = a[k]
            return np.interp(g, x[:, 0], x[:, j])

        mph = v("carState", 1) / 0.44704
        if not 77 <= mph.mean() <= 81 or mph.min() < 75 or mph.max() > 83:
            continue
        if (
            v("carControl", 2).min() < 1
            or max(v("carState", 4) + v("carState", 5) + v("modelV2", 3)) > 0
            or v("modelV2", 2).min() < 0.5
        ):
            continue
        if any(
            np.diff(z[(z[:, 0] >= g[0] - 0.15) & (z[:, 0] <= g[-1] + 0.15), 0]).max(
                initial=0
            )
            > (0.12 if k in ("modelV2", "livePose") else 0.055)
            or not (z[:, 0] <= g[0]).any()
            or not (z[:, 0] >= g[-1]).any()
            or sum((z[:, 0] > g[0]) & (z[:, 0] < g[-1])) < 300
            for k, z in a.items()
            if k != "liveCalibration"
        ):
            continue
        yaw = v("livePose", 1)
        if (
            max(abs(np.convolve(yaw * mph * 0.44704, np.ones(200) / 200, "valid")))
            > 0.3
        ):
            continue
        sig = dict(
            yaw=yaw * 180 / np.pi,
            gyro=v("gyroscope", 2) * 180 / np.pi,
            vertical=v("accelerometer", 2),
            lateral=v("accelerometer", 3),
            req=v("controlsState", 3) * 350,
            sent=v("can", 1) * 350,
            eps=v("carState", 6),
            p=v("pid", 1) * 350,
            des=v("controlsState", 1),
        )
        rows.append(
            dict(
                t=g[0],
                mph=mph.mean(),
                slow=rms(v("modelV2", 1) * 100, 0.08, 0.35),
                rough=rms(sig["vertical"], 0.35, 0.8),
                **{k: rms(x) for k, x in sig.items()},
            )
        )
        t += 19
    if not rows:
        print(r, "empty")
        return
    with open("../startup162/quick" + r + ".csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    x = np.array([list(z.values()) for z in rows])
    print(r, len(x), list(rows[0]))
    for b in [x, x[x[:, 3] <= np.median(x[:, 3])], x[x[:, 3] > np.median(x[:, 3])]]:
        if len(b):
            print(len(b), np.round(np.median(b, 0), 4))
    print("corr w/sent", np.round(np.corrcoef(x.T)[9], 2))


if __name__ == "__main__":
    for r in sys.argv[1:]:
        analyze(r)
