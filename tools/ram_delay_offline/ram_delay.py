"""Offline RamPilot steering-delay sensitivity analysis. Read README before use."""

import argparse
from collections import defaultdict
from pathlib import Path
import glob
import capnp
import zstandard as z
import numpy as np
from scipy.ndimage import gaussian_filter1d as gs
from scipy.signal import detrend, lfilter


def events(f):
    with open(f, "rb") as fh, z.ZstdDecompressor().stream_reader(fh) as reader:
        yield from L.Event.read_multiple_bytes(reader.read())


def extract(f):
    # Align controller inputs to preceding samples. The 20 Hz analysis uses next samples.
    a = defaultdict(list)
    rows = []
    for e in events(f):
        if not e.valid:
            continue
        k = e.which()
        t = e.logMonoTime / 1e9
        if k == "modelV2":
            s = e.modelV2
            rows.append([t, s.action.desiredCurvature, s.orientationRate.z[0], *list(s.orientation.z)[:13]])
        if k == "carControl":
            a[k].append([t, e.carControl.latActive, e.carControl.actuators.torque])
        if k == "livePose":
            a[k].append([t, e.livePose.angularVelocityDevice.z * 57.296, e.livePose.accelerationDevice.y])
        if k == "liveTorqueParameters":
            a[k].append([t, e.liveTorqueParameters.latAccelFactorFiltered])
        if k == "modelV2":
            s = e.modelV2
            l, r = s.laneLines[1], s.laneLines[2]
            a[k].append(
                [
                    t,
                    (l.y[0] + r.y[0]) / 2,
                    min(s.laneLineProbs[1], s.laneLineProbs[2]),
                    r.y[0] - l.y[0],
                    s.action.desiredCurvature,
                    s.position.y[10],
                ]
            )
        if k == "controlsState":
            s = e.controlsState.lateralControlState.torqueState
            a[k].append(
                [
                    t,
                    s.output,
                    s.p,
                    s.i,
                    s.f,
                    s.desiredLateralAccel,
                    s.actualLateralAccel,
                    s.active,
                    s.saturated,
                ]
            )
        if k == "carState":
            s = e.carState
            a[k].append(
                [
                    t,
                    s.vEgo,
                    s.steeringAngleDeg,
                    s.steeringPressed,
                    s.leftBlinker or s.rightBlinker or s.brakePressed,
                    s.cruiseState.enabled,
                    s.steeringTorque,
                    s.aEgo,
                ]
            )
        if k == "liveParameters":
            s = e.liveParameters
            a[k].append(
                [t, s.steerRatio, s.stiffnessFactor, s.angleOffsetDeg, s.angleOffsetAverageDeg, s.roll]
            )
        if k == "liveDelay":
            a[k].append([t, e.liveDelay.lateralDelay])

    if len(rows) < 295:
        raise ValueError(f + " lacks full modelV2 data")
    np.save(f + ".plan", rows)
    m = np.array(a["controlsState"])
    for k in ["carState", "liveParameters", "liveDelay"]:
        b = np.array(a[k])
        if k == "carState":
            b = b[:, :5]
        j = np.searchsorted(b[:, 0], m[:, 0], side="right") - 1
        m = np.column_stack((m, b[j.clip(0), 1:]))
    np.save(f + ".full", m)
    m = np.array(a["modelV2"])
    for k in [
        "carState",
        "carControl",
        "livePose",
        "liveDelay",
        "liveParameters",
        "liveTorqueParameters",
        "controlsState",
    ]:
        b = np.array(a[k])
        if k == "carState":
            b = b[:, [0, 1, 3, 4, 5, 2, 6]]
            b[:, 1] *= 2.23694
        if k == "liveParameters":
            b = b[:, :4]
        if k == "controlsState":
            b = b[:, [0, 1, 2, 3, 4, 5, 6, 8]]
        m = np.column_stack((m, b[np.searchsorted(b[:, 0], m[:, 0]).clip(0, len(b) - 1), 1:]))
    np.save(f, m)


def trial(group, spd, tol, sm=0.3):
    out = []
    for f in sorted(glob.glob("d" + str(group) + "_*.zst.npy")):
        m = np.load(f)
        for i in range(4):
            b = m[300 * i : 300 * i + 300]
            if len(b) < 295 or np.diff(b[:, 0]).max() > 0.1:
                continue
            if (
                b[:, 8].any()
                or not b[:, 9].all()
                or abs(b[:, 6].mean() - spd) > tol
                or b[:, 6].std() > 1
                or b[:, 2].mean() < 0.8
                or np.ptp(b[:, 1]) > 1
            ):
                continue
            if b[:, 12].all():
                if b[:, 7].any():
                    continue
            elif b[:, 12].any() or spd < 70:
                continue
            if abs(b[:, 14].mean()) > 0.25 or max(abs(z.mean()) for z in np.array_split(b[:, 14], 3)) > 0.5:
                continue
            x, y, w, cmd, des, act, acc = gs(b[:, [1, 14, 10, 21, 25, 26, 15]].T, sm * 20, axis=1)
            x = x * 39.37
            score = [
                b[:, 6].mean(),
                y.mean(),
                abs(np.diff(x)).sum(),
                np.ptp(x),
                y.std(),
                w.std(),
                cmd.std(),
                des.std(),
                act.std(),
                acc.std(),
                np.mean(np.abs(x)),
                b[:, 2].mean(),
                np.mean(b[:, 3]),
            ]
            out.append((np.array(score), f + str(i), b))
    return out


def model(m, sr=None, st=None, avg=False):
    t, out, p, integ, ff, req, act, active, sat, v, sa, pr, br, ratio, stiff, off, slow, roll, delay = m.T
    if sr is None:
        sr = ratio
    if st is None:
        st = stiff
    if avg:
        off = slow
    l = 3.88000011444
    F = 322493.0625
    R = 400553.875
    a = 1.70720005
    sf = 2629 * (F * a - R * (l - a)) / (l * l * F * R * st)
    pred = -v * v * (np.radians(sa - off) / l / sr + 9.81 * roll * sf) / (1 - sf * v * v)
    err = req - pred
    prop = err * (1 + np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5]) ** 2 / v**2)
    feed = req - 9.81 * roll + np.clip(err / 3, -0.1, 0.1)
    i = integ[0] + np.r_[0, np.cumsum(prop[1:] * 0.003 * (np.diff(integ) != 0))]
    return pred, prop, feed, -(prop + feed + i) * 0.5, -(prop + feed + integ) * 0.5


def fetch(w):
    x, f, b = w
    m = np.load(f[:-5] + ".full.npy")
    return m[(m[:, 0] >= b[0, 0]) & (m[:, 0] < b[0, 0] + 15)]


def valid(w):
    m = fetch(w)
    return len(m) >= 1490 and m[:, 7].all() and not m[:, [8, 11, 12]].any()


def plan(p, v, t, tau=0.1):
    ts = np.arange(13) ** 2 * 10 / 1024
    k = np.searchsorted(ts, t)
    fract = (t - ts[k - 1]) / (ts[k] - ts[k - 1])
    psi = p[np.arange(len(p)), k + 2] * (1 - fract) + p[np.arange(len(p)), k + 3] * fract
    raw = (2 * psi / t - p[:, 2]) / v
    a = np.exp(-0.05 / tau) if tau else 0
    return lfilter([1 - a], [1, -a], raw, zi=[a * p[0, 1]])[0]


def simulate(w):
    x, f, b = w
    m = fetch(w)
    p = np.load(f[:-5] + ".plan.npy")
    whole = np.load(f[:-5] + ".full.npy")
    a = whole[np.searchsorted(whole[:, 0], p[:, 0]).clip(0, len(whole) - 1)]
    v = a[:, 9].clip(1)
    j = np.searchsorted(p[:, 0], m[:, 0])
    idx = (j[:, None] - np.arange(3)).clip(0, len(p) - 1)
    err = abs(p[idx, 1] * m[:, 9, None] ** 2 - m[:, 5, None])
    z = idx[np.arange(len(m)), np.argmin(err, axis=1)]
    base = plan(p, v, a[:, 18] + 0.15)

    def sim(d=None, sr=None, st=None, avg=False):
        n = m.copy()
        y = base if d is None else plan(p, v, d + 0.15)
        n[:, 5] = y[z] * n[:, 9] ** 2
        u = model(n, sr, st, avg)[3]
        return [
            u.std(),
            detrend(u).std(),
            np.std(n[:, 5]),
            np.max(abs(u)),
            np.percentile(abs(u - m[:, 1]), 99),
            np.abs(np.diff(u)).mean(),
            np.std(model(n, sr, st, avg)[4]),
        ]

    old = (0.273, 15.77, 1.017)
    new = (0.363, 14.66, 1.478)
    return np.array(
        [sim(), sim(*old), sim(*new), sim(old[0]), sim(None, *old[1:]), sim(avg=True), sim(new[0])]
    )


def trace(f):
    """Summarize startup cache and live range, never print raw params or route identifiers."""
    cache = saved = None
    build = "unknown"
    rows = []
    for e in events(f):
        if e.which() == "initData":
            build = e.initData.gitCommit[:12]
            for p in e.initData.params.entries:
                if p.key == "LagdValueCache" and p.value:
                    cache = round(float(p.value) * 1000, 2)
                if p.key == "LiveDelay" and p.value:
                    with L.Event.from_bytes(p.value) as ev:
                        saved = round(ev.liveDelay.lateralDelayEstimate * 1000, 2)
        if e.which() == "liveDelay" and e.valid:
            d = e.liveDelay
            rows.append(
                (
                    e.logMonoTime / 1e9,
                    d.lateralDelay * 1000,
                    d.lateralDelayEstimate * 1000,
                    d.lateralDelayEstimateStd * 1000,
                    d.validBlocks,
                    str(d.status),
                )
            )
    if not rows:
        print(Path(f).name, "no valid liveDelay")
        return
    y = np.array([r[1] for r in rows])
    print(
        Path(f).name,
        build,
        "cache_ms",
        cache,
        "saved_estimate_ms",
        saved,
        "live_ms first/min/max/last",
        np.round([y[0], min(y), max(y), y[-1]], 2),
        "final_estimate/std_ms",
        np.round(rows[-1][2:4], 2),
        "blocks",
        rows[-1][4],
        "statuses",
        sorted({r[5] for r in rows}),
    )
    for i in np.flatnonzero(abs(np.diff(y)) >= 5) + 1:
        print("jump at segment +%.2fs: %.2f -> %.2f ms" % (rows[i][0] - rows[0][0], y[i - 1], y[i]))


def report():
    for i, s in [(0, 80), (1, 55), (2, 55), (2, 80)]:
        g = [w for w in trial(i, s, 6 if s == 55 else 1) if valid(w)]
        if not g:
            continue
        r = np.array([simulate(w) for w in g])
        print(
            "group", i, "speed band", s, "windows", len(g), "worst baseline p99", round(r[:, 0, 4].max(), 6)
        )
        for k, label in enumerate(
            ["old_all", "new_all", "old_delay", "old_ratio_stiffness", "slow_offset", "new_delay"], 1
        ):
            change = 100 * (r[:, k, 0] / r[:, 0, 0] - 1)
            print(
                label,
                "median SD change %",
                round(np.median(change), 2),
                "lower",
                sum(change < 0),
                "peaks up",
                sum(r[:, k, 3] > r[:, 0, 3]),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["trace", "replay"])
    parser.add_argument("files", nargs="*")
    parser.add_argument("--schema", default="log.capnp")
    args = parser.parse_args()
    L = capnp.load(str(Path(args.schema).resolve()))
    if args.mode == "trace":
        for f in args.files or sorted(glob.glob("d[012]_*.zst")):
            trace(f)
    else:
        if args.files:
            parser.error("Run replay in a clean private directory containing only the named input set")
        files = sorted(glob.glob("d[012]_*.zst"))
        if not files:
            parser.error("No input logs")
        for f in files:
            extract(f)
        report()
