"""Run from the pinned offline nextgen simulation workspace with its private inputs."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
import nextgen8 as ng, numpy as np, csv
from nextgen import PRE, mm, band_rms
import nextgen6 as N6, loop


def job(spec):
    name, lag, variant = spec
    aligned = name == "matched"
    skip = 200 if aligned else 500
    import inspect
    from rampilot_closing_pushback import ClosingGate, p_share

    src = inspect.getsource(ng.ma3)
    src = src.replace(
        "pk = 1 - (1 - ps)*f",
        'if "gates" not in st: st["gates"]=[ClosingGate() for _ in range(n)]\n    pk=np.array([p_share(ps[i],st["gates"][i].update(True,m[i],e[i])) for i in range(n)])',
    )
    assert "ClosingGate()" in src
    exec(src, {**vars(ng), "ClosingGate": ClosingGate, "p_share": p_share}, tmp := {})
    code = inspect.getsource(loop.run)
    if variant == "planner":
        code = code.replace(
            "kh*h + ky*y", '0.92306*h + 0.20852*y + .27772*(ay-W["ays"][t-1])'
        )
    exec(code, vars(loop), out := {})
    run = out["run"]
    z = np.load("plant_62_now.npz")
    p = z["p"].copy()
    p[1] = 22 if variant == "fixed" else lag
    bends = name == "bends"
    routes = ("0000046b",) if name != "older" else ("0000045d", "0000045f", "00000462")
    anchors = [89734, 89764, 91114, 91300, 91360]

    def choose(d, *args):
        return [int(np.searchsorted(d.t, t - 2)) - PRE for t in anchors]

    import base

    init = base.D.__init__

    def patched(d, route):
        init(d, route)
        bad = np.flatnonzero((d.t > 89780.72) & (d.t < 89780.78) & np.isnan(d.g("v")))
        if not len(bad):
            return
        assert len(bad) == 6
        for key in ("v", "roll", "yaw", "act", "des", "sent", "i", "laf"):
            x = d.g(key)
            for k in bad:
                if not np.isfinite(x[k]):
                    x[k] = x[k - 1]
        for k in bad:
            d.o[k] = d.o[k - 1]
            d.ay[k] = d.ay[k - 1]

    previous = loop.windows
    if aligned:
        base.D.__init__ = patched
        loop.windows = choose
    try:
        W = N6.prep_laf(
            routes,
            55 if bends else 62,
            86,
            (p, float(z["w"])),
            N=3200 if aligned else 3000,
            bends=bends,
        )
    finally:
        base.D.__init__ = init
        loop.windows = previous
    N6.set_gain(float(np.clip(2.0 / np.median(W["laf"]) - 1.0, 0, None)))
    W["p"] = W["p"].copy()
    W["p"][1] = lag
    rows = []
    q = np.apply_along_axis(lambda x: mm(x, 100), 0, W["des"][PRE:])
    dq = np.gradient(abs(q), axis=0) / 0.01
    for i in (1, 2, 4):
        O = run(W, ng.pose(tmp["ma3"](ng.v4m, v4=True)) if i == 4 else ng.VAR8[i][1]())
        if i == 1:
            ref = O["dy"].copy()
        for j in range(O["u"].shape[1]):
            y = 100 * (W["off"][PRE:, j] - O["dy"][:, j])
            z = np.sign(q[:, j]) * y
            ext = (abs(q[:, j]) > 0.15) & (dq[:, j] < -0.08)
            ent = (abs(q[:, j]) > 0.3) & (dq[:, j] > 0.08)
            road = 100 * W["off"][PRE:, j]
            gap = 100 * ref[:, j]

            def metric(z):
                return band_rms(mm(z[skip:], 10)[::50], 2)

            rows.append(
                dict(
                    obs=metric(road),
                    slow100=band_rms(y[skip:], 100),
                    delta100=band_rms(y[skip:] + gap[skip:], 100),
                    paired=metric(y + gap),
                    baseline_err=np.sqrt(np.mean(gap[skip:] ** 2)),
                    name=name,
                    variant=variant,
                    lag=lag,
                    arm=i,
                    clip=anchors[j] if aligned else j,
                    mph=2.237 * W["v"][PRE:, j].mean(),
                    slow=band_rms(mm(y[skip:], 10)[::50], 2),
                    cmd=band_rms(350 * O["u"][skip:, j], 100, 0.75, 1.5),
                    yaw=band_rms(O["ay"][skip:, j], 100, 0.75, 1.5),
                    peak=max(abs(y[skip:])),
                    exit=max(-z[ext]) if ext.any() else np.nan,
                    entry=z[ent].mean() if ent.any() else np.nan,
                    disp=max(abs(O["dy"][:, j])),
                )
            )
    return rows


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(4) as pool:
        data = [
            r
            for rows in pool.map(
                job,
                [
                    ("older", 22, "exact"),
                    ("bends", 22, "exact"),
                    ("matched", 22, "exact"),
                    ("matched", 45, "exact"),
                    ("recent", 22, "exact"),
                    ("recent", 45, "fixed"),
                    ("recent", 22, "planner"),
                    ("recent", 45, "planner"),
                    ("recent", 45, "exact"),
                    ("recent", 32, "exact"),
                ],
            )
            for r in rows
        ]
    with open("crosscheck.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0])
        w.writeheader()
        w.writerows(data)
