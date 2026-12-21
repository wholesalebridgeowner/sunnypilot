"""Private road118.txt columns are start, end, observed current and old cm, station and mph pair."""

import numpy as np
from pathlib import Path
from paired import batch

if __name__ == "__main__":
    windows = np.loadtxt("road118.txt")
    jobs = [
        (int(a), m, "warm_22", i)
        for a, *_ in windows
        if Path(str(int(a)) + ".pkl").exists()
        for i, m in [
            (0, "current"),
            (0, "prior"),
            (1, "prior"),
            (0, "dec18"),
            (1, "dec18"),
        ]
    ]
    print(len(jobs), flush=True)
    batch("road_swap", jobs)
