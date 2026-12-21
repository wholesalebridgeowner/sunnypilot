import csv
from paired import trial
from math import isclose

for f, case, mask, mode in [
    ("opposite", 161917, 1, "current"),
    ("opposite", 161917, 0, "prior"),
    ("swaps", 89734, 32, "next"),
    ("swaps", 89734, 2, "next"),
    ("swaps", 91360, 63, "next"),
    ("exits", 56308, 0, "rate"),
    ("road_swap", 153525, 1, "prior"),
    ("road_swap", 153525, 0, "current"),
]:
    t = trial((case, mode, "warm_22", mask))
    r = next(
        x
        for x in csv.DictReader(open(f + ".csv"))
        if int(x["case"]) == case
        and int(x["mask"]) == mask
        and x["mode"] == mode
        and x["stress"] == "warm_22"
    )
    for k in t:
        if str(t[k]) != r[k]:
            assert isclose(float(t[k]), float(r[k]), abs_tol=1e-9), (k, t[k], r[k])
    print(f, case, mask, mode, "OK")
