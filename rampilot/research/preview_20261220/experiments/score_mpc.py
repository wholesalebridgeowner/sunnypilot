from mpc_twin import *
import sys
kwargs=dict(additive="--add" in sys.argv)
if "--empirical" in sys.argv:
    from diagnose import design, solve, p
    y,_,_,x=design(p.segments(p.train))
    kwargs["empirical"]=solve(x[:,:,7:],y)
    def grid(*args):
        return [(7,0,.2,f,1) for f in [0,.25]]
import replay as rp


def score(windows, cases, label):
    o = simulate(windows, cases, **kwargs)
    assert np.max(abs(o["displacement"][:, :, 0])) < 1e-10
    levels = np.concatenate(
        [
            rp.band(o["motion"]),
            rp.band(o["cmd"]),
            np.ptp(o["lane"], axis=-1)[..., None],
        ],
        axis=-1,
    )
    fail = (np.max(abs(o["displacement"]), -1) > 0.75) | (
        np.max(abs(o["change"]), -1) > 0.75
    )
    print(label, len(windows), "base", np.median(levels[0, :, 0], 0).round(3))
    for lag in sorted(set(c[0] for c in cases)):
        ix = np.array([c[0] == lag for c in cases])
        for i in (1, 2):
            pair = ~fail[ix, :, i]
            data = levels[ix]
            change = 100 * (data[:, :, i] / data[:, :, 0] - 1)
            if pair.any():
                print(
                    lag,
                    i,
                    "failed",
                    (~pair).sum(),
                    "/",
                    pair.size,
                    "median",
                    np.median(change[pair], 0).round(2),
                    "levels",
                    np.median(data[:, :, i][pair], 0)[[0, 1, 2, 6]].round(2),
                    "both lane and jitter down",
                    np.mean((change[pair][:, [2, 6]] < 0).all(1)).round(3),
                )
            else:
                print(lag, i, "all failed")
    return o


def baseline(x):
    m = x[:, 95:, 7] * x[:, 95:, 11] / 2.23694 * np.pi / 1.8
    return np.median(np.c_[rp.band(m), np.ptp(x[:, 95:, 9], axis=1)], 0)


if __name__ == "__main__":
    print("Dec7", baseline(reference()))
    for label, group in [("weave", main), ("later", later), ("lower", lower)]:
        score(segments(group), grid([3, 5, 7, 8]), label)
