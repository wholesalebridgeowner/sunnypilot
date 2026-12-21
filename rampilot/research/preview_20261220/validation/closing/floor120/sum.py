import csv, numpy as np

rows = list(csv.DictReader(open("floor120/primary.csv")))
for mask in (0, 1):
    for k in (0.6, 0.7):
        print(mask, k)
        for r in ("46d", "46b"):

            def vals(i, f):
                a = [
                    x
                    for x in rows
                    if x["route"] == r
                    and int(x["mask"]) == i
                    and float(x["floor"]) == f
                    and not x["exit_out_cm"]
                ]
                return np.array(
                    [
                        [
                            float(x[j])
                            for j in (
                                "slow_cm",
                                "max_cm",
                                "jitter",
                                "limited_jit",
                                "minline_cm",
                            )
                        ]
                        for x in a
                    ]
                )

            a, b = vals(0, 0.5), vals(mask, k)
            print(
                r,
                len(b),
                np.round(np.median(a, 0), 2),
                np.round(np.median(b, 0), 2),
                np.sum(b < a, 0),
            )

        def ext(i, f):
            return np.array(
                [
                    float(x["exit_out_cm"])
                    for x in rows
                    if int(x["mask"]) == i
                    and float(x["floor"]) == f
                    and x["exit_out_cm"]
                ]
            )

        print("exit", np.round(ext(mask, k) - ext(0, 0.5), 2))
