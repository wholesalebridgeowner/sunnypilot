"""Check native endpoints independently of reduced logs. Do not infer persistence from first publication."""

import importlib
import os

from identify import emit
from warm import ranges


def segment(route, number):
    read = importlib.import_module(os.environ["RAM_LOG_READER"]).read
    rows = []
    try:
        for e in read(f"r{route}_{number}"):
            if e.which() == "liveParameters":
                p = e.liveParameters
                rows.append(
                    [
                        e.logMonoTime * 1e-9,
                        p.stiffnessFactor,
                        p.steerRatio,
                        e.valid and p.valid,
                    ]
                )
    except FileNotFoundError:
        return
    if not rows:
        return
    valid = [x for x in rows if x[3]]
    for label, x in [("first", rows[0])] + (
        [("valid", valid[0]), ("last", valid[-1])] if valid else []
    ):
        yield {
            "route": route,
            "segment": number,
            "which": label,
            "from_first": round(x[0] - rows[0][0], 3),
            "stiff": x[1],
            "ratio": x[2],
            "valid": int(x[3]),
        }


if __name__ == "__main__":
    emit(
        "boundary",
        [
            row
            for r, span in ranges.items()
            for n in sorted(set(span))
            for row in segment(r, n)
        ],
    )
