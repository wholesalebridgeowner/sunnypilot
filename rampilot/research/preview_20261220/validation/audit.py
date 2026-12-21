"""Check supplied outputs and independently remeasure with full-rate messages."""

from collections import Counter
from pathlib import Path

import numpy as np
from closed import band
from identify import csv, emit, glob, load, rms, windows
from scipy import signal


def read(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def compare():
    for p in sorted(Path(__file__).resolve().parents[1].rglob("*.csv")):
        if p.parent.name == "validation" or not Path(p.name).exists():
            continue
        a, b = read(p), read(p.name)
        assert len(a) == len(b), (p.name, len(a), len(b))
        dif = 0
        bad = Counter()
        for x, y in zip(a, b):
            for k, v in x.items():
                if v != y[k]:
                    try:
                        d = abs(float(v) - float(y[k]))
                    except ValueError:
                        d = np.inf
                    dif = max(d, dif)
                    if d > 1e-4:
                        bad[k] += 1
        print(p.name, len(a), dif, bad.most_common(3))
    rows = read("loops.csv")
    for r in rows:
        if (
            r["mode"] == "0.5"
            and r["lag"] == "45"
            and r["route"] == "46b"
            and r["gain"] != "0"
        ):
            print(r["case"], r["peak"] or r["slow"], r["simpeak"] or r["simslow"])
    print(
        "full 650",
        Counter(
            r["failed"]
            for r in rows
            if r["sign"] != "0" and r["mode"] == "1.5" and r["lag"] == "65"
        ),
    )


def matched(D):
    rows = []
    for pair in read("pairs.csv"):
        if pair["route"] != "46b":
            continue
        for r, key in [("46b", "mono"), ("433", "dec7_mono")]:
            d = D[r]
            t = int(pair[key])
            j = np.searchsorted(d["t"], t)
            if not j or j + 600 > len(d["ok"]):
                break
            a = slice(j, j + 600)
            lane = d["y"][a] * 100
            cmd = d["e"][a] * 350
            spec = np.fft.rfft(signal.detrend(lane))
            f = 2 + np.argmax(abs(spec[2:8]))

            def phase(x, a=a, f=f, spec=spec):
                return np.angle(
                    np.fft.rfft(signal.detrend(x[a]))[f] * np.conj(spec[f]), deg=True
                )

            rows.append(
                {
                    "pair": pair["mono"],
                    "route": r,
                    "press": d["press"][a].sum(),
                    "clean": d["ok"][a].mean(),
                    "hz": f / 30,
                    "slow": band(lane, 20, 0.06, 0.24),
                    "cmd": band(cmd, 20, 0.06, 0.24),
                    "plan_phase": phase(d["plan"]),
                    "yaw_phase": phase(d["yaw"]),
                    "torque_phase": phase(d["s"]),
                    "peak": max(abs(lane)),
                    "rms": rms(lane),
                    "jitter": band(cmd, 20, 0.75, 1.5),
                }
            )
    emit("matched", rows)
    for i in [0, 1]:
        z = rows[i::2]
        print(
            len(z),
            sum(a["press"] for a in z),
            [
                round(np.median([a[k] for a in z]), 3)
                for k in ["slow", "cmd", "clean", "hz", "rms", "peak", "jitter"]
            ],
        )
    for k in ["slow", "cmd"]:
        print(k, sum(a[k] > b[k] for a, b in zip(rows[::2], rows[1::2])))
    d = D["46b"]
    print(
        "89824 press",
        d["t"][(d["t"] >= 89824) & (d["t"] < 89854) & (d["press"] > 0)][:1],
    )


def lag(d):
    starts = windows(d, 400)
    selected = []
    for j in starts:
        if not selected or j >= selected[-1] + 400:
            selected.append(j)
    ix = np.array(selected)[:, None] + np.arange(400)

    def norm(x):
        return (x - x.mean(1, keepdims=True)) / (x.std(1, keepdims=True) + 1e-8)

    def filt(x):
        return signal.sosfiltfilt(
            signal.butter(2, [0.18, 0.7], fs=20, btype="bandpass", output="sos"), x[ix]
        )

    B = {k: filt(d[k]) for k in ["u", "e", "wheel", "yaw", "acc", "plan", "y"]}
    B["heading"] = np.cumsum(B["yaw"], axis=1) * 0.05
    B["ay"] = filt(d["yaw"] * d["v"])
    for a, b in [
        ("plan", "u"),
        ("u", "e"),
        ("e", "wheel"),
        ("wheel", "yaw"),
        ("e", "yaw"),
        ("yaw", "acc"),
        ("yaw", "ay"),
        ("yaw", "heading"),
        ("heading", "y"),
        ("e", "y"),
    ]:
        shifts = np.arange(-18, 31)
        x = norm(B[a][:, 60:340])
        cor = np.array([(x * norm(B[b][:, 60 + i : 340 + i])).mean(1) for i in shifts])
        mid = np.median(cor, axis=1)
        k = mid.argmax()
        lo, hi = np.percentile(shifts[cor.argmax(0)] * 50, [25, 75])
        yield {
            "source": a,
            "target": b,
            "n": len(ix),
            "lag_ms": shifts[k] * 50,
            "median_corr": round(mid[k], 3),
            "q25_ms": lo,
            "q75_ms": hi,
        }


def timing(r):
    times = []
    for file in glob.glob("full_" + r + "_*.npz"):
        a = np.load(file)
        u, x = a["carControl"], a["sendcan"]
        i = np.searchsorted(u[:, 0], x[:, 0], "right") - 1
        ok = (
            (i > 0)
            & (u[i, 2] > 0)
            & (np.round(u[i, 1] * 350) == np.round(x[:, 1] * 350))
            & (np.round(u[i - 1, 1] * 350) != np.round(x[:, 1] * 350))
        )
        times.extend((x[ok, 0] - u[i[ok], 0]) * 1e3)
    return len(times), *np.percentile(times, [50, 95])


if __name__ == "__main__":
    compare()
    D = {r: load(r) for r in ["433", "462", "46b"]}
    matched(D)
    emit("timing", [dict(route=r, **x) for r, d in D.items() for x in lag(d)])
    for r, d in D.items():
        print(
            r,
            timing(r),
            {
                k: np.round(np.percentile(d[k][d["ok"]], [5, 50, 95]), 3).tolist()
                for k in ["delay", "ratio", "stiff", "temp", "age"]
            },
        )
