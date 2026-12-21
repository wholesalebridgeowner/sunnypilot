import csv, numpy as np
from pathlib import Path

rows = list(csv.DictReader(open(Path(__file__).with_name("per_window.csv"))))
assert len(rows) == 162
for group, route in [
    ("fast", "46d"),
    ("fast", "462"),
    ("mid", "462"),
    ("fast", None),
    ("bend", None),
]:
    print(group, route)
    for mask in ("0", "1"):

        def values(k):
            return [
                r
                for r in rows
                if r["group"] == group
                and (not route or r["route"] == route)
                and r["mask"] == mask
                and float(r["k"]) == k
            ]

        keys = ["slow", "peak", "jit", "sent", "quick", "rapid", "margin"]

        def a(k):
            return np.array([[float(r[key]) for key in keys] for r in values(k)])

        b = a(0.5)
        if group == "bend":
            for x, y, z in zip(values(0.5), values(0.6), values(0.7)):
                print(
                    mask,
                    x["case"],
                    x["ext_ticks"],
                    np.round([float(i["exit"] or "nan") for i in (x, y, z)], 2),
                    round(float(x["yaw_corr"]), 2),
                )
            continue
        print(mask, "base", np.round(np.median(b, 0), 4))
        for k in (0.6, 0.7):
            z = a(k)
            print(
                k,
                "med",
                np.round(np.median(z, 0), 4),
                "lower",
                np.sum(z < b - 1e-7, axis=0),
                "max peak growth",
                round(max(z[:, 1] - b[:, 1]), 2),
            )
