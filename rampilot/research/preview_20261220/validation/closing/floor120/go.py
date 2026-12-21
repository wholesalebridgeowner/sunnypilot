import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paired import batch
import numpy as np

if __name__ == "__main__":
    cases = [int(a) for a, *_ in np.loadtxt("road118.txt")] + [
        89734,
        91360,
        91114,
        91300,
        56226,
        56256,
        56308,
        56905,
        55158,
        15842,
    ]
    batch(
        "floor120/primary",
        [
            (a, "current", "warm_22", i, f)
            for a in cases
            for i in (0, 1)
            for f in (0.5, 0.6, 0.7)
            if f != 0.5 or not i or a in (55158, 15842)
        ],
    )
