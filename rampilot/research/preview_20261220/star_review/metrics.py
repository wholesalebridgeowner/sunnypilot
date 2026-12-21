"""Paired command replay. Short impulse sensitivity starts from a common state."""

from pathlib import Path
from itertools import product
import numpy as np, csv
from plant100 import dynamics

here = Path(__file__).resolve().parent


def shift(cmd, v):
    out = []
    for gain, tau, stiff in product([0.0638178, 0.092], [0.2, 0.35], [0.8, 1, 1.2]):
        F, G = dynamics(v, tau, stiff)
        x = np.zeros((7, 2))
        for i, d in enumerate(cmd):
            x = F @ x + G[:, None] * d / 350
            if i in (39, 49, 69, 89):
                out.append(x[6] * 100)
    return np.percentile(out, [0, 50, 100], axis=0)


rows = []
for c in np.genfromtxt(
    here.parent / "entry" / "summary.csv", delimiter=",", names=True
):
    a = int(c["anchor"])
    s = c["sign"]
    z = np.load(f"{a}.npy")
    paired = np.load(f"pair{a}.npy")
    assert (
        np.allclose(z[:, :3], paired[:, :3])
        and np.isfinite(z).all()
        and np.max(np.diff(z[:, 0])) < 0.03
    )
    for name, mask in [
        ("entry", np.arange(len(z)) < 120),
        ("bend", (np.arange(len(z)) >= 120) & (z[:, 0] < z[-1, 0] - 5)),
        ("exit", z[:, 0] >= z[-1, 0] - 5),
    ]:
        x = z[mask]
        u = x[:, 1:4] * s
        p = paired[mask, 3] * s
        req = x[:, 4:7] * s
        d = dict(
            anchor=a,
            phase=name,
            mph=c["mph"],
            signed_lane_cm=np.mean(s * x[:, 7]),
            coverage=x[:, 9].mean(),
            req_max_error=max(abs(req[:, 0] - req[:, 1])),
            raw=np.mean(req[:, 0]),
            centered=np.mean(req[:, 2]),
            delta=np.mean(req[:, 2] - req[:, 1]),
            recorded=u[:, 0].mean(),
            off=u[:, 1].mean(),
            on=u[:, 2].mean(),
            on_pair=p.mean(),
            on_minus_off=np.mean(u[:, 2] - u[:, 1]),
            paired_effect=np.mean(p - u[:, 1]),
            logged_step=np.abs(np.diff(u[:, 0])).mean(),
            off_step=np.abs(np.diff(u[:, 1])).mean(),
            on_step=np.abs(np.diff(u[:, 2])).mean(),
        )
        if name == "entry":
            for k, bounds in zip(
                ["policy", "centering"],
                shift(np.c_[u[:, 1] - u[:, 0], p - u[:, 1]], x[:, 10].mean()).T,
            ):
                for tag, val in zip(["min", "median", "max"], bounds):
                    d[k + "_" + tag + "_cm"] = val
        rows.append(d)
with open("results.csv", "w") as f:
    w = csv.DictWriter(f, fieldnames=rows[0])
    w.writeheader()
    for r in rows:
        w.writerow(
            {k: round(v, 5) if isinstance(v, float) else v for k, v in r.items()}
        )
for phase in ["entry", "bend", "exit"]:
    for sub in [rows[:9], rows[9:]]:
        group = [r for r in sub if r["phase"] == phase]
        print(
            phase,
            len(group),
            {
                k: round(float(np.median([r[k] for r in group])), 3)
                for k in group[0]
                if k not in ("anchor", "phase")
            },
        )
