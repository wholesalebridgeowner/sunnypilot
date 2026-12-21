"""Reproduce selected rows in private scratch, including both planner settings."""

import sys, csv
from pathlib import Path
from math import isclose

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paired import trial

for name, case, mask, k in [
    ("holdout", 15440, 1, 0.7),
    ("holdout", 153614, 0, 0.6),
    ("holdout", 16340, 0, 0.5),
    ("primary", 56308, 0, 0.7),
    ("primary", 153525, 1, 0.6),
]:
    args = (case, "current", "warm_22", mask, k)
    if name == "holdout":
        args += ("held",)
    result = trial(args)
    with Path(__file__).with_name(name + ".csv").open() as f:
        row = next(
            x
            for x in csv.DictReader(f)
            if int(x["case"]) == case
            and int(x["mask"]) == mask
            and float(x["floor"]) == k
        )
    for key, val in result.items():
        if str(val) != row[key]:
            assert isclose(float(val), float(row[key]), abs_tol=1e-8), (
                case,
                key,
                val,
                row[key],
            )
    print(name, case, mask, k, "OK")
