import csv, numpy as np
from identify import emit


def summarize():
    obs = np.loadtxt("road118.txt")
    old = {int(k): int(b) for k, b, _ in np.loadtxt("reverse118.txt")}
    by = {int(a[0]): a for a in obs}
    with open("road_swap.csv") as f:
        rows = list(csv.DictReader(f))
    runs = {(int(r["case"]), r["mode"], int(r["mask"])): r for r in rows}
    for label, filter_speed, disjoint in [
        ("all", False, False),
        ("within2mph", True, False),
        ("disjoint", False, True),
    ]:
        last = -1000
        keys = []
        for t, (_, _, now, prev, s, v, w) in sorted(by.items()):
            if (t, "current", 0) not in runs:
                continue
            if filter_speed and abs(v - w) > 2:
                continue
            if disjoint and s - last < 1000:
                continue
            keys.append(t)
            last = s
        if not keys:
            continue
        print(label, len(keys))
        now, prev = np.array([by[t][2:4] for t in keys]).T

        def compare(title, a, b):
            valid = np.isfinite(a + b)
            x, y = a[valid], b[valid]
            print(
                title,
                len(x),
                round(np.median(x), 3),
                round(np.median(y), 3),
                round(np.median(x) / np.median(y), 3),
                sum(x > y),
            )

        compare("observed", now, prev)

        def scores(mode, mask):
            return np.array(
                [float(runs[t, mode, mask]["slow2"] or "nan") for t in keys]
            )

        ref = scores("current", 0)
        print("anchor median abs diff cm", round(np.median(abs(ref - now)), 3))
        for mask in (0, 1):
            compare("current/prior " + str(mask), ref, scores("prior", mask))
            compare(
                "dec18/prior " + str(mask), scores("dec18", mask), scores("prior", mask)
            )
    emit(
        "road_obs",
        [
            dict(
                case=t,
                older_case=old[t],
                current_cm=a[2],
                old_cm=a[3],
                speed_delta=a[5] - a[6],
                station_delta=a[4] - obs[0, 4],
            )
            for t, a in by.items()
        ],
    )


if __name__ == "__main__":
    summarize()
