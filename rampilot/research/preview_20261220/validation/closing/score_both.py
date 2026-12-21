"""Validate both anchor choices from public scores only."""

import csv
from pathlib import Path
import numpy as np


def load(name):
    with Path(name + ".csv").open() as stream:
        return list(csv.DictReader(stream))


def run():
    obs = load("road_obs")
    assert len(obs) == 22
    for filename, anchor, field, observed in [
        ("road_swap", "current", "case", "current_cm"),
        ("opposite", "prior", "older_case", "old_cm"),
    ]:
        scores = load(filename)
        assert len(scores) == 110
        lookup = {
            (int(r["case"]), r["mode"], int(r["mask"])): float(r["slow2"] or "nan")
            for r in scores
        }
        print(filename, "failures", sum(bool(r["failed"]) for r in scores))
        for name in ("all", "disjoint", "speed"):
            last = -1000
            sub = []
            for r in obs:
                station = float(r["station_delta"])
                if name == "disjoint" and station - last < 1000:
                    continue
                if name == "speed" and abs(float(r["speed_delta"])) > 2:
                    continue
                last = station
                sub.append(r)

            def values(mode, mask):
                return np.array(
                    [
                        lookup[int(r[field]), mode, 0 if mode == anchor else mask]
                        for r in sub
                    ]
                )

            def compare(m, a, b):
                ok = np.isfinite(a + b)
                a, b = a[ok], b[ok]
                print(
                    name,
                    m,
                    len(a),
                    round(np.median(a) / np.median(b), 3),
                    int(sum(a > b)),
                )

            baseline = values(anchor, 0)
            if name == "all":
                print(
                    "median absolute anchor difference",
                    round(
                        np.median(
                            abs(baseline - np.array([float(r[observed]) for r in sub]))
                        ),
                        4,
                    ),
                )
            compare(
                "measured",
                *[
                    np.array([float(r[key]) for r in sub])
                    for key in ("current_cm", "old_cm")
                ],
            )
            for i in (0, 1):
                compare(i, values("current", i), values("prior", i))
                if name == "all":
                    compare("wheel+soft", values("dec18", i), values("prior", i))


if __name__ == "__main__":
    run()
