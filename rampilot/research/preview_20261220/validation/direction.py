"""Directional predictability is not causal identification in a feedback loop."""

import numpy as np
from identify import emit, fit, load, rms, windows


def matrix(d, h):
    j = windows(d, 41 + h)[::4] + 40
    groups = ["plan", "u", "e", "yaw", "wheel", "y", "head", "v", "roll"]
    X = {k: d[k][j[:, None] - [0, 1, 2, 4, 6, 10, 14, 20, 30, 40]] for k in groups}
    Y = {k: d[k][j + h] for k in groups}
    return X, Y, abs(d["plan"][j]) < 0.15


def run():
    rows = []
    for h in [2, 4, 10, 20]:
        X, Y, _ = matrix(load("433"), h)
        for r in ["462", "46b"]:
            Z, T, b = matrix(load(r), h)
            for key, src in [
                ("u", "plan"),
                ("plan", "u e"),
                ("plan", "yaw wheel y head"),
                ("yaw", "u e"),
                ("yaw", "plan"),
                ("y", "plan"),
                ("y", "u e"),
            ]:

                def pred(inputs, X=X, Y=Y, Z=Z, b=b, key=key):
                    def mat(d):
                        return np.column_stack([d[k] for k in inputs.split()])

                    return fit(mat(X), Y[key])(mat(Z)[b])

                base = key + " v roll"
                old = rms(pred(base) - T[key][b])
                new = rms(pred(base + " " + src) - T[key][b])
                rows.append(
                    {
                        "route": r,
                        "horizon": h / 20,
                        "target": key,
                        "extra": src,
                        "base": old,
                        "extended": new,
                        "improvement_pct": 100 * (1 - new / old),
                    }
                )
    emit("direction", rows)


if __name__ == "__main__":
    run()
