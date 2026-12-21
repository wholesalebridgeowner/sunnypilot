import csv, numpy as np


def read(file):
    return list(csv.DictReader(open(file + ".csv")))


def report(file):
    rows = read(file)
    assert len(rows) == 96
    for stress in ("warm_22", "warm_45"):
        for mask in ("0", "1"):
            for mode in ("next", "rate"):
                d = [r for r in rows if r["stress"] == stress and r["mask"] == mask]

                def delta(k, curve):
                    def vals(m):
                        return np.array(
                            [
                                float(r[k] or "nan")
                                for r in d
                                if r["mode"] == m and (int(r["case"]) < 60000) == curve
                            ]
                        )

                    return vals(mode) - vals("current")

                changes = [delta(k, False) for k in ("slow_cm", "jitter", "max_cm")]
                e = delta("exit_out_cm", True)
                print(
                    stress,
                    mask,
                    mode,
                    "wins",
                    *[sum(x < 0).item() for x in changes],
                    "all",
                    sum(np.max(changes, axis=0) <= 0).item(),
                    "exit",
                    np.round(e, 2),
                )


if __name__ == "__main__":
    report("exits")


def check():
    rows = read("swaps")
    assert len(rows) == 96 and not any(r["failed"] for r in rows)
    for case in ("89734", "91360"):
        sel = {int(r["mask"]): r for r in rows if r["case"] == case}
        for metric in ("slow_cm", "max_cm", "jitter", "integral_peak"):
            for x, y in [(0, 32), (1, 63)]:
                assert np.isclose(
                    float(sel[x][metric]), float(sel[y][metric]), atol=1e-8, rtol=0
                )
        z = [float(sel[i + 32]["slow_cm"]) for i in range(32)]
        print(
            case,
            "factor mean deltas",
            np.round(
                [
                    np.mean([z[i + b] - z[i] for i in range(32) if not i & b])
                    for b in [1, 2, 4, 8, 16]
                ],
                3,
            ),
        )
    a = read("screen")
    assert len(a) == 36 and not any(r["failed"] for r in a)
    for m in sorted({x["mode"] for x in a} - {"current"}):
        pair = [
            (x, y)
            for x in a
            if x["mode"] == m
            for y in a
            if y["mode"] == "current"
            and (x["case"], x["mask"]) == (y["case"], y["mask"])
        ]
        assert len(pair) == 4
        print(
            m,
            "joint wins",
            sum(
                float(x["slow_cm"]) < float(y["slow_cm"])
                and float(x["jitter"]) <= float(y["jitter"])
                and float(x["max_cm"]) <= float(y["max_cm"])
                for x, y in pair
            ),
        )
    for x in read("exits"):
        if x["failed"]:
            print(
                "envelope stop",
                x["case"],
                x["stress"],
                x["mode"],
                x["mask"],
                x["failed"],
                x["elapsed"],
            )


if __name__ == "__main__":
    check()
