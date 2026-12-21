import csv, numpy as n

r = list(csv.DictReader(open("floor120/per_window.csv")))
for m in ("0", "1"):
    for grp in ["46d", "462", "mid", "both", "75"]:
        a = [
            x
            for x in r
            if x["mask"] == m
            and (
                x["group"] == "mid"
                if grp == "mid"
                else x["group"] == "fast"
                and (
                    grp in (x["route"], "both")
                    or (grp == "75" and 62 <= float(x["speed"]) <= 75)
                )
            )
        ]
        b = n.array(
            [
                [
                    float(x[k])
                    for k in ("slow", "peak", "jit", "sent", "quick", "rapid", "margin")
                ]
                for x in a
            ]
        ).reshape(-1, 3, 7)
        print(
            m,
            grp,
            len(b),
            "slow",
            n.round(n.median(b[:, :, 0], axis=0), 2),
            "wins",
            (b[:, 1:, 0] < b[:, :1, 0]).sum(0),
        )
        if grp == "both":
            for i in (1, 2):
                print(
                    i,
                    "change",
                    n.round(100 * (n.median(b[:, i], 0) / n.median(b[:, 0], 0) - 1), 1),
                    "higher",
                    (b[:, i] > b[:, 0] + 1e-6).sum(0),
                )
            print("worst", a[3 * n.argmax(b[:, 2, 1] - b[:, 0, 1])]["case"])
            for k in (0, 1):
                print(
                    "60wins70loses",
                    k,
                    [
                        x["case"]
                        for x, z in zip(a[::3], b)
                        if z[1, k] < z[0, k] < z[2, k]
                    ],
                )
