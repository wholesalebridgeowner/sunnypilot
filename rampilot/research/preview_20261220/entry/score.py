"""Run after extract.py in the same scratch directory."""

import numpy as np, csv

groups = {
    "today": [(56226, -1), (56255, -1), (56308, 1)],
    "decA": [(77715, -1), (77788, 1)],
    "decB": [
        (78132, -1),
        (78247, -1),
        (78338, 1),
        (78453, -1),
        (78482, -1),
        (78531, 1),
    ],
}


def score():
    rows = []
    curve = []
    for key, anchors in groups.items():
        a = dict(np.load(key + ".npz"))
        t = a["t"]
        dist = np.cumsum(a["speed"] * np.gradient(t) / 2.23694)
        # Match camera frames by estimated distance travelled between exposures.
        frame = np.r_[True, np.diff(t - a["age"]) > 0.01]
        stations = np.interp(t - a["age"], t, dist)
        for anchor, s in anchors:
            model = s * a["model"]
            lane = s * a["lane"]
            actual = s * a["actual"]

            def onset(x, threshold):
                k = np.flatnonzero(
                    (t > anchor - 2)
                    & (t < anchor + 3)
                    & (
                        np.r_[
                            np.convolve(
                                (x >= threshold).astype(int), np.ones(20), "valid"
                            ),
                            np.zeros(19),
                        ]
                        == 20
                    )
                )[0]
                return t[k]

            start = onset(model, 0.30)
            stop = (
                t[np.where((t > anchor) & (a["boost"] * s > 0))[0][0]]
                if key == "today"
                else start + 1.4
            )
            q = (t >= start) & (t < stop)
            assert a["ok"][q].all() and a["conf"][q].min() > 0.65

            def at(y, when):
                return y[np.searchsorted(t, when)]

            def avg(y):
                return np.mean(y[q])

            def back(y):
                return np.mean(y[(t >= stop - 0.5) & (t < stop)])

            future = np.interp(stations + 37, stations[frame], lane[frame])
            fixed = (t >= start) & (t < start + 1.2)
            assert a["ok"][fixed].all() and not np.any(a["boost"][fixed])
            first = (t >= start) & (t < start + 0.2)
            # Integrate measured yaw from each exposure in the first 200 ms.
            # No sideslip or mounting correction. Diagnostic only.
            heading = np.cumsum(s * a["deg"] * np.pi / 180 * np.gradient(t))

            def travel(origin):
                distance = dist - origin
                grid = np.linspace(0, 37, 101)
                theta = np.interp(grid, distance, heading)
                return (
                    100 * np.mean(np.sin((theta[1:] + theta[:-1]) / 2 - theta[0])) * 37
                )

            gyro37 = np.mean([travel(o) for o in stations[first]])
            path37 = (-s * (a["mid37"] - a["plan37"]))[first].mean()
            assert stations[first].max() + 37 < np.interp(stop, t, dist)
            cols = dict(
                gyro37=gyro37,
                path37=path37,
                delta12=at(lane, start + 1.2) - at(lane, start),
                model12=model[fixed].mean(),
                actual12=actual[fixed].mean(),
                planDelta=(s * a["plan37"] - lane)[first].mean(),
                observedDelta=(future - lane)[first].mean(),
                anchor=anchor,
                sign=s,
                trigger=start - anchor,
                gyroLag=onset(actual, 0.30) - start,
                seconds=stop - start,
                mph=avg(a["speed"]),
                meanModel=avg(model),
                meanRequest=avg(s * a["request"]),
                meanYawV=avg(actual),
                yawDegSec=avg(s * a["deg"]),
                meanCAN=avg(s * a["can"]),
                laneStart=at(lane, start),
                laneEnd=at(lane, stop),
                moved=at(lane, stop) - at(lane, start),
                lastHalfLane=back(lane),
                lastHalfPlan=back(s * a["plan37"]),
                lastHalfActual37=back(future),
                error=back(future - s * a["plan37"]),
                mae=avg(abs(a["model"] - a["request"])),
                conf=a["conf"][q].min(),
            )
            rows.append(cols)
            for j in range(-10, 31):
                r = (t >= start + j * 0.2) & (t < start + (j + 1) * 0.2)
                curve.append(
                    dict(
                        anchor=anchor,
                        relative=j * 0.2,
                        **{
                            k: s * np.mean(a[k][r])
                            for k in "model request actual deg command can boost lane plan18 plan37 plan55 plan74".split()
                        },
                        observed37=future[r].mean(),
                        valid=a["ok"][r].mean(),
                        confidence=a["conf"][r].min()
                    )
                )
    for fn, table in [("summary.csv", rows), ("trace.csv", curve)]:
        with open(fn, "w") as f:
            w = csv.DictWriter(f, fieldnames=table[0])
            w.writeheader()
            for row in table:
                w.writerow({k: round(float(v), 4) for k, v in row.items()})


if __name__ == "__main__":
    score()
