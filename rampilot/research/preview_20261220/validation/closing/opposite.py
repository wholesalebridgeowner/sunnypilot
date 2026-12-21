"""Reverse anchor. Require all 22 windows."""

from paired import batch
from pathlib import Path
import numpy as np

if __name__ == "__main__":
    rows = np.loadtxt("reverse118.txt")
    assert len(rows) == 22 and all(
        Path(str(int(b)) + ".pkl").exists() for _, b, _ in rows
    )
    batch(
        "opposite",
        [
            (int(b), m, "warm_22", i)
            for _, b, _ in rows
            for i, m in [
                (0, "prior"),
                (0, "current"),
                (1, "current"),
                (0, "dec18"),
                (1, "dec18"),
            ]
        ],
    )
