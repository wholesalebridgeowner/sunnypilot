import numpy as np, csv
from scipy.optimize import linear_sum_assignment
from pathlib import Path

here = Path(__file__).resolve().parent


def load(r):
    return np.genfromtxt(
        here / f"straight{r}.csv",
        names=True,
        delimiter=",",
        dtype=None,
        encoding="utf-8",
    )


out = []
for route in ["46b", "466"]:
    for low, high in [(57, 75), (75, 88), (57, 88)]:
        a, b = load(route), load("433")
        if route == "46b":
            a = a[a["mono"] != 89824]  # full rate carState steeringPressed
        a = a[(a["mph"] >= low) & (a["mph"] < high)]
        b = b[(b["mph"] >= low) & (b["mph"] < high)]
        diff = abs(a["mph"][:, None] - b["mph"][None, :])
        i, j = linear_sum_assignment(np.where(diff <= 2, diff, 999))
        ok = diff[i, j] <= 2
        i = i[ok]
        j = j[ok]
        print(route, low, high, len(i))
        if len(i):
            for k in (
                "mph",
                "span",
                "slow_cm",
                "slow_yaw",
                "jitter_yaw",
                "slow_cmd",
                "jitter_cmd",
            ):
                x, y = a[k][i], b[k][j]
                print(
                    k,
                    *np.round(
                        [np.median(x), np.median(y), np.median(x - y), sum(x > y)], 4
                    ),
                )
            if high - low == 31:
                for m, n in zip(i, j):
                    out.append(
                        [
                            route,
                            a[m]["mono"],
                            b[n]["mono"],
                            round(a[m]["mph"], 2),
                            round(b[n]["mph"], 2),
                        ]
                    )
with open(here / "pairs.csv", "w") as f:
    w = csv.writer(f)
    w.writerow(["route", "mono", "dec7_mono", "mph", "dec7_mph"])
    w.writerows(out)
