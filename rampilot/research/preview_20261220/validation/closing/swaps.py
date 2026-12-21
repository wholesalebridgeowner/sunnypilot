"""Offline assumption swaps on the pinned 46b caches. Run in private scratch."""

from paired import batch

if __name__ == "__main__":
    targets = (89734, 91360)
    batch(
        "swaps",
        [
            (k, "next", "warm_22", i)
            for k in targets
            for i in (*range(16), *range(32, 64))
        ],
    )
    batch(
        "screen",
        [
            (k, m, "warm_22", i)
            for k in targets
            for i in [0, 1]
            for m in (
                "current",
                "slow",
                "fraction",
                "drift",
                "smooth",
                "ease",
                "lead",
                "decay",
                "rate",
            )
        ],
    )
    batch(
        "exits",
        [
            (k, m, "warm_" + str(delay), i)
            for k in [89734, 91360, 91114, 91300, 56226, 56256, 56308, 56905]
            for delay in (22, 45)
            for i in (0, 1)
            for m in ("current", "next", "rate")
        ],
    )
