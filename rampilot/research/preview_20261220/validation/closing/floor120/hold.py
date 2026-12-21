import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paired import batch
from pathlib import Path

if __name__ == "__main__":
    rows = [x.split() for x in open("floor120/list.txt")]
    jobs = [
        (int(float(t)), "current", "warm_22", i, k, "held")
        for r, g, t, e, j in rows
        if Path("floor120/" + str(int(float(t))) + ".pkl").exists()
        for i in (0, 1)
        for k in (0.5, 0.6, 0.7)
    ]
    assert len(jobs) == 162
    batch("floor120/holdout", jobs)
