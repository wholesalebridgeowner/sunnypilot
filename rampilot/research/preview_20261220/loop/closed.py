"""Offline paired perturbation simulation only. Never connects to a vehicle."""

import sys, os, csv, copy, pickle
from pathlib import Path
from types import SimpleNamespace as NS
from concurrent.futures import ProcessPoolExecutor
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "hybrid"))
from replay import sp, Hybrid, extras
from star_review.plant100 import dynamics
from scan import band
from diagnostic import trim_only

groups = [
    (
        "46b",
        range(84, 89),
        [(56226.7928, 56241, -1), (56256.0824, 56265, -1), (56308.6827, 56335, 1)],
    ),
    ("46b", range(87, 92), [(89734, 0, 0), (89764, 0, 0)]),
    ("46b", range(110, 116), [(91114, 0, 0), (91300, 0, 0), (91360, 0, 0)]),
    (
        "433",
        range(200, 205),
        [(581019, 0, 0), (581115, 0, 0), (581145, 0, 0), (78337.5915, 78351, 1)],
    ),
    ("433", range(225, 229), [(582501, 0, 0), (582531, 0, 0), (582561, 0, 0)]),
    ("433", range(192, 195), [(77714.132, 77768, -1), (77788.4829, 77825, 1)]),
]


def simple(m):
    def path(z):
        return NS(x=np.array(z.x), y=np.array(z.y), yStd=np.array(z.yStd))

    return NS(
        position=path(m.position),
        laneLines=[path(p) for p in m.laneLines],
        laneLineStds=list(m.laneLineStds),
        laneLineProbs=list(m.laneLineProbs),
        roadEdges=[path(p) for p in m.roadEdges],
        roadEdgeStds=list(m.roadEdgeStds),
        meta=NS(laneChangeState=sp.log.LaneChangeState.off),
        action=NS(desiredCurvature=m.action.desiredCurvature),
    )


def prep(group):
    route, ids, cases = group
    _, models, rows = sp.load(route, ids)
    ex = dict(extras(route, ids))
    print(route, ids, rows[0][1] / 1e9, rows[-1][1] / 1e9, flush=True)
    for a, end, s in cases:
        if not s:
            end = a + 30
        data = []
        frames = {}
        base = Hybrid(None, route == "46b", route == "433")
        freeze = True
        for row in rows:
            time, t, stamp, on, w, u, i, cs, roll, delay, out, d = row
            sec = (time if s else t / 1e9) - a
            if sec < -(4 if s else 2) or sec >= end - a + (10 if s else 0):
                continue
            if stamp not in models:
                continue
            orig = models[stamp]
            if (
                not on
                or cs.steeringPressed
                or cs.leftBlinker
                or cs.rightBlinker
                or str(orig.meta.laneChangeState) != "off"
            ):
                if sec < 0:
                    data = []
                    base = Hybrid(None, route == "46b", route == "433")
                    freeze = True
                    continue
                raise ValueError((a, sec, "driver"))
            if stamp not in frames:
                frames[stamp] = simple(orig)
            r = (
                sec,
                t,
                stamp,
                on,
                w,
                u,
                i,
                NS(
                    vEgo=cs.vEgo,
                    steeringPressed=False,
                    leftBlinker=False,
                    rightBlinker=False,
                ),
                roll,
                delay,
                out,
                d,
            )
            val = base.step(r, frames[stamp], ex[t], freeze)[0]
            data.append((r, ex[t], freeze, val))
            freeze = abs(u - out / 350) > 0.01
        if not data:
            continue
        assert (
            data[0][0][0] < -0.2 and data[-1][0][0] > end - a + (10 if s else 0) - 0.04
        ), (a, data[0][0][0], data[-1][0][0])
        with open(str(int(a)) + ".pkl", "wb") as f:
            pickle.dump((route, a, end - a, s, frames, data), f)


def changed(m, x, h, q, v):
    out = copy.copy(m)
    out.laneLines = []
    for line in m.laneLines:
        p = copy.copy(line)
        p.y = line.y + x + h * line.x
        out.laneLines.append(p)
    out.action = NS(desiredCurvature=m.action.desiredCurvature - q / v**2)
    out.position = copy.copy(m.position)
    out.position.y = m.position.y - 0.5 * q * (m.position.x / v) ** 2
    return out


def simulate(job):
    filename, mode, lag, gain, feedback = job
    with open(filename, "rb") as f:
        route, a, length, s, frames, data = pickle.load(f)
    dec = route == "433"
    # 2.5 restores supplemental torque to strength 0.5. 3.5 tests the same-I selector.
    ctrl = Hybrid(
        0.5 if mode in (2.5, 3.5) else mode or None, mode in (-1, 2.5) and not dec, dec
    )
    if mode == 3.5:
        plain = Hybrid(None, False, dec)
    ctrl.accept_fade = True
    ctrl.fade_ticks = 0
    if mode == -1:
        ctrl.settings = None
    v0 = np.mean([r[7].vEgo for r, *_ in data])
    F, G = dynamics(v0, 0.27)
    state = np.zeros(7)
    dq = np.zeros(len(data) + 100)
    hist = np.zeros_like(dq)
    B = 0.0
    last = None
    out = []
    failed = ""
    for j, (r, ex, freeze, base) in enumerate(data, 100):
        sec, t, stamp, on, w, u, i, cs, roll, delay, sent, d = r
        v = cs.vEgo
        state = F @ state + G * gain * dq[j - lag - 1]
        x = hist[j] = state[6]
        yaw = state[1] * v
        if abs(x) > 0.75 or abs(yaw) > 0.75:
            failed = "offset" if abs(x) > 0.75 else "yaw"
            break
        # Static wheel-model acceleration from simulated front wheel angle.
        wheel = (
            state[2]
            * v
            * v
            / (
                3.88
                + 2629 * v * v / 3.88 * ((3.88 - 1.7072) / 322493 - 1.7072 / 400554)
            )
        )
        B += 0.01 / 3.01 * (wheel - yaw - B)
        sensed = wheel if dec else yaw + B
        if stamp != last:
            last = stamp
            source = frames[stamp]
            q = feedback * (
                -0.20852 * x - 0.92306 * (x - hist[j - 50]) / 0.5 + 0.27772 * yaw
            )
            m = changed(source, x, state[5], q, v)
        R = 1 + (5 / v) ** 2
        row = (sec, t, stamp, on, w - wheel, u, i, cs, roll, delay, sent, d - q)
        try:
            update = (row, m, (ex[0] + R * (sensed - q), ex[1]), freeze)
            val, same, target = ctrl.step(*update)
            if mode == 3.5:
                normal, plain_same, request = plain.step(*update)
                val = normal + trim_only(plain_same, same, request) - plain_same
        except ValueError as reason:
            failed = str(reason)
            break
        dq[j] = (val - base) / 350
        lane = sum(line.y[0] for line in source.laneLines[1:3]) * 50
        model35 = np.interp(35, source.position.x, source.position.y)
        mid35 = sum(np.interp(35, z.x, z.y) for z in source.laneLines[1:3]) / 2
        if sec >= 0:
            out.append(
                [
                    sec,
                    lane,
                    lane + 100 * x,
                    base,
                    val,
                    target + d,
                    s * (model35 - mid35) * 100,
                    ctrl.torque.pid.i,
                    ctrl.torque.pid.f,
                    ctrl.torque.pid.p,
                    u * 350,
                ]
            )
    result = dict(
        route=route,
        case=int(a),
        sign=s,
        mode=mode,
        lag=lag,
        gain=gain,
        feedback=feedback,
        fade=ctrl.fade_ticks,
        failed=failed,
        elapsed=round(sec, 2),
    )
    if failed:
        return result
    z = np.array(out)
    time, lane, alt, base, cmd, delta, path, I, ff, p, logged = z.T
    if mode == -1:
        assert np.max(abs(lane - alt)) < 0.001
    result.update(
        ref_rmse=np.mean((base - logged) ** 2) ** 0.5,
        span=np.ptp(lane),
        simspan=np.ptp(alt),
        jitter=band(base, 100, 0.75, 1.5),
        simjitter=band(cmd, 100, 0.75, 1.5),
    )
    if s:
        entry = time < 1.2
        inside = time < length
        result.update(
            peak=max(s * lane[inside]),
            simpeak=max(s * alt[inside]),
            wide=max(-s * lane[~inside]),
            simwide=max(-s * alt[~inside]),
            entryTorque=s * np.mean((cmd - base)[entry]),
            entryReq=s * delta[entry].mean(),
            plan35=path[entry].mean(),
            start=s * lane[0],
            warmup=path[:20].mean(),
        )
    else:
        result.update(
            slow=band(lane, 100, 0.06, 0.24), simslow=band(alt, 100, 0.06, 0.24)
        )
    if lag == 45 and s and gain > 0:
        np.save(f"case{int(a)}_{mode}.npy", z)
    return result


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=5) as pool:
        if sys.argv[1] == "prep":
            list(pool.map(prep, groups))
        else:
            files = sorted(Path(".").glob("*.pkl"))
            jobs = [
                (f, m, *par)
                for f in files
                for m in [-1, 0, 0.5, 1.5]
                for par in (
                    [(45, 0.075, 1)]
                    if m == -1
                    else [(30, 0.075, 1), (45, 0.075, 1), (65, 0.075, 1)]
                    + ([(45, 0, 0)] if int(f.stem) < 57000 else [])
                )
            ]
            if sys.argv[1] == "extra":
                jobs = [
                    (f, m, 45, 0.075, 1)
                    for f in files
                    for m in [2.5, 3.5]
                    if int(f.stem) < 100000 and int(f.stem) not in (77714, 77788, 78337)
                ]
            rows = list(pool.map(simulate, jobs))
            with open("extra.csv" if sys.argv[1] == "extra" else "loops.csv", "w") as f:
                wr = csv.DictWriter(
                    f, fieldnames=list(dict.fromkeys(k for r in rows for k in r))
                )
                wr.writeheader()
                for r in rows:
                    wr.writerow(
                        {
                            k: round(v, 5) if isinstance(v, float) else v
                            for k, v in r.items()
                        }
                    )
