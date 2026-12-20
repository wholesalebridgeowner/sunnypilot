from physics import record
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
from scipy.optimize import linear_sum_assignment


def observed(w):
    return np.stack([w[:, 95:, 11], w[:, 95:, 7], w[:, 95:, 9]], axis=-1)


def split(x):
    return x.reshape(-1, 80, 3)


def metrics(x):
    v, y, l = x.transpose(2, 0, 1)
    q = (
        np.fft.rfft(
            (
                y * v / 2.23694 * np.pi / 1.8
                - (y * v / 2.23694 * np.pi / 1.8).mean(1, keepdims=True)
            )
            * np.hanning(80)
        )
        * np.sqrt(2 / 0.375)
        / 80
    )
    return np.stack(
        [
            v.mean(1),
            np.ptp(l, axis=1),
            np.linalg.norm(q[:, 1:2], axis=1),
            np.linalg.norm(q[:, 2:6], axis=1),
            np.linalg.norm(q[:, 6:13], axis=1),
        ],
        1,
    )


def match():
    x = segments(main + later + lower)
    o = simulate(x, grid(), **kwargs)
    base = split(observed(x))
    manual = np.stack([aux[k] for k in aux if k != "lanes"])
    print(
        "manual",
        [(k, metrics(aux[k][None])[0].round(2).tolist()) for k in aux if k != "lanes"],
    )
    gap = abs(metrics(manual)[:, 0, None] - metrics(base)[:, 0])
    ii, jj = linear_sum_assignment(np.where(gap <= 1.0, gap, 100))
    g = gap[ii, jj] <= 1.0
    ii, jj = ii[g], jj[g]
    print("matched ids", ii, jj, "max gap", gap[ii, jj].max())
    print("manual", len(ii), np.median(metrics(manual[ii]), 0).round(2))
    print("assist", np.median(metrics(base[jj]), 0).round(2))
    print("Dec7", np.median(metrics(split(observed(reference()))), 0).round(2))
    sims = []
    for j in range(len(grid())):
        z = observed(x)
        z[:, :, 1] = o["motion"][j, :, 1] / (z[:, :, 0] / 2.23694 * np.pi / 1.8)
        z[:, :, 2] = o["lane"][j, :, 1]
        sims.append(metrics(split(z)[jj]))
    print("ifc", np.median(np.median(sims, 1), 0).round(2))
    print("matched pairs, manual/assist/ifc")
    print(
        np.column_stack(
            [
                metrics(manual[ii])[:, :2],
                metrics(base[jj])[:, :2],
                np.median(sims, 0)[:, 1],
            ]
        ).round(2)
    )


def continuous():
    x = record["today"]
    j = np.searchsorted(x[:, 0], 960)
    w = x[j - 95 : j + 1800][None]
    for lag in ([7] if "--empirical" in sys.argv else [3, 5, 7, 8]):
        o = simulate(w, grid([lag]), **kwargs)
        for m in [0, 1, 2]:
            valid = (np.max(abs(o["displacement"][:, 0, m]), -1) < 0.75) & (
                np.max(abs(o["change"][:, 0, m]), -1) < 0.75
            )
            print(lag, m, "within envelope", valid.sum(), end=" ")
            if not valid.any():
                print()
                continue
            a = sosfiltfilt(
                butter(3, [0.06, 0.23], fs=10, btype="bandpass", output="sos"),
                o["motion"][valid, 0, m],
            )[:, 30:-30]
            b = o["lane"][valid, 0, m]
            print(
                "extrema",
                np.median(
                    [
                        sum(
                            len(find_peaks(s * v, prominence=10, distance=30)[0])
                            for s in [-1, 1]
                        )
                        for v in a
                    ]
                ),
                "range cm",
                np.median(np.ptp(b, axis=1)).round(2),
                "std cm",
                np.median(np.std(b, axis=1)).round(2),
            )


if __name__ == "__main__":
    match()
    continuous()
