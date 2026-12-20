from closed import *

main = list(samples(960, 1140))
hold = [x for p in late for x in samples(*p)]


def continuous():
    x = list(samples(960, 1140, 1800))
    assert len(x) == 1
    cases = grid()
    o = simulate(x, cases)
    for lag in (3.5, 4, 6, 8):
        ix = np.array([c[0] == lag for c in cases])
        print("continuous lag", lag)
        for m in range(3):
            invalid = (abs(o["displacement"][ix, 0, m]) > 0.75) | (
                abs(o["change"][ix, 0, m]) > 0.75
            )
            good = ~invalid.any(-1)
            print(
                m,
                "within limits",
                sum(good),
                "of",
                len(good),
                "median seconds to cutoff capped at 180",
                np.median(np.where(good, 180, invalid.argmax(1) / 10)),
            )
            if good.any():
                signal = o["motion"][ix, 0, m][good]
                slow = sosfiltfilt(
                    butter(3, [0.06, 0.23], fs=10, btype="bandpass", output="sos"),
                    signal,
                )
                print(
                    "median extrema",
                    np.median(
                        [
                            sum(
                                len(find_peaks(sign * v, prominence=10, distance=30)[0])
                                for sign in (-1, 1)
                            )
                            for v in slow[:, 30:-30]
                        ]
                    ),
                    "lane range",
                    np.median(np.ptp(o["lane"][ix, 0, m][good], axis=1)).round(1),
                )


if __name__ == "__main__":
    continuous()
    for name, kwargs in [
        ("weaker", dict(policy=beta * 0.65)),
        ("stronger", dict(policy=beta * 1.35)),
        ("no direct yaw", dict(policy=beta * [1, 1, 0])),
        ("300 ms anchor", dict(nominal=3)),
        ("400 ms anchor", dict(nominal=4)),
        ("fixed request", dict(feedback=False)),
    ]:
        print(name)
        summary(main + hold, grid([6, 8]), **kwargs)
