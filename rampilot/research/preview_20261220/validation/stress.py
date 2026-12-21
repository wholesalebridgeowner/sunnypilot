"""Paired offline sensitivity tests. Only consume locally generated prep files."""

import copy
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace as NS

import closed as c
import numpy as np
from identify import emit, rms


@lru_cache(None)
def params():
    return c.sp.load("46b", [85])[0]


def limited(want, prev):
    return max(-350, min(350, max(prev - 6, min(prev + 6, round(want)))))


def controller(mode):
    if mode == "star":
        cp = params()
        return c.sp.GenericTorquePolicy(c.sp.Parent(cp), cp)
    ctrl = c.Hybrid(
        {"half": 0.5, "full": 1.5}.get(mode),
        mode in ("current", "v4", "dec18", "ifc"),
        mode == "dec7",
    )
    ctrl.accept_fade = True
    ctrl.fade_ticks = 0
    if mode in ("dec18", "v4"):
        step = ctrl.torque.update

        def update(*args):
            ctrl.torque.rampilot_push_share = 1 - 0.22 * ctrl.weight
            return step(*args)

        ctrl.torque.update = update
    return ctrl


@lru_cache(None)
def recorded(r):
    a = np.load(r + ".npz")
    return a["t"], a["yaw"] * a["v"]


def trial(job):
    case, mode, stress = job
    with open(str(case) + ".pkl", "rb") as cache:
        route, _a, length, s, frames, data = pickle.load(cache)
    nominal = {"433": "dec7", "46b": "current", "462": "dec18"}[route]
    weights = (
        np.loadtxt(
            Path(__file__).resolve().parents[1] / "earlier/ifc/weights.csv",
            delimiter=",",
            skiprows=1,
        )[:, 0]
        * 0.25
    )
    ctrl = controller(mode)
    ref = controller(nominal)
    lag, gain, stiff, tau, feedback = conditions[stress]
    F, G = c.dynamics(data[0][0][7].vEgo, tau, stiff)
    state = np.zeros(7)
    diff = np.zeros(len(data) + 120)
    hist = np.zeros_like(diff)
    ts, ya = recorded(route)
    last = None
    bias = B = q = 0.0
    z = []
    error = ""
    dt = []
    prev_t = None
    queue = []
    val = orig_prev = 0.0
    for j, (r, ex, freeze, _) in enumerate(data, 120):
        sec, t, stamp, on, w, u, i, cs, roll, delay, sent, d = r
        v = cs.vEgo
        R = 1 + (np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5]) / v) ** 2
        if prev_t is not None:
            dt.append((t - prev_t) / 1e6)
        prev_t = t
        if j == 120:
            prior = d / v**2
            alt = base = sent
            frozen = True
            weight = np.clip((34.9 - v) / 3.6, 0, 1)
            if mode == "star":
                ctrl.parent.pid.i = i
        state = F @ state + G * gain * diff[j - lag - 1]
        if stress == "gust" and 1 <= sec < 2:
            state[0] += 0.0015
        if stress == "road" and 1 <= sec < 1.3:
            state[1] += 0.000045
        x = hist[j] = state[6]
        yaw = state[1] * v
        if abs(x) > 0.75 or abs(yaw) > 0.75:
            error = "offset" if abs(x) > 0.75 else "yaw"
            break
        wheel = (
            state[2]
            * v
            * v
            / (
                3.88
                + 2629 * v * v / 3.88 * ((3.88 - 1.7072) / 322493 - 1.7072 / 400554)
            )
        )
        B += (wheel - yaw - B) * 0.01 / 3.01
        if stamp != last:
            last = stamp
            source = frames[stamp]
            k = j - max(0, min(20, round((t - stamp) * 1e-7) + 6))
            q = feedback * (
                -0.20852 * hist[k]
                - 0.92306 * (hist[k] - hist[k - 50]) / 0.5
                + 0.27772 * yaw
            )
            m = c.changed(source, x, state[5], q, v)
            m.roadEdges = []
            for edge in source.roadEdges:
                e = copy.copy(edge)
                e.y = edge.y + x + state[5] * edge.x
                m.roadEdges.append(e)
        ref.weight = 0
        ref_ex = (R * (d - w), ex[1]) if route == "462" else ex
        orig = ref.step(r, frames[stamp], ref_ex, freeze)[0]
        if route == "46b":
            shift = d - ex[0] / R - w
        else:
            idx = np.searchsorted(ts, t / 1e9, "right") - 1
            if idx < 0:
                raise ValueError("no pose")
            delta = -ya[idx] - w
            if j == 120:
                bias = delta
            bias += (delta - bias) * 0.01 / 3.01
            shift = np.clip(delta - bias, -0.5, 0.5)
        if mode == "v4":
            weight += np.clip(np.clip((34.9 - v) / 3.6, 0, 1) - weight, -0.02, 0.02)
        else:
            weight = float(mode not in ("dec7", "dec18", "star"))
        ctrl.weight = weight
        err = R * (
            d - q - w + wheel - weight * (shift + np.clip(wheel - yaw - B, -0.5, 0.5))
        )
        if mode == "ifc" and j >= 181:
            err += R * (np.diff(queue[-61::10])[::-1] @ weights) / 350
        if j == 120 or (alt == base and abs(val - orig_prev) < 0.000001):
            frozen = freeze
        row = (sec, t, stamp, on, w - wheel, u, i, cs, roll, delay, sent, d - q)
        try:
            if mode == "star":
                curved, clipped = c.sp.clip_curvature(
                    v, prior, m.action.desiredCurvature, roll
                )
                prior = curved
                cs.steeringAngleDeg = 1.0
                cs.brakePressed = False
                vm = NS(
                    calc_curvature=lambda angle, speed, bank, wheel=wheel, w=w: (
                        (wheel - w) / speed**2 if angle else 0.0
                    )
                )
                val = (
                    350
                    * ctrl.update(
                        on,
                        cs,
                        vm,
                        NS(roll=roll, angleOffsetDeg=0.0),
                        frozen,
                        curved,
                        clipped,
                        delay,
                    )[0]
                )
                I = ctrl.parent.pid.i
            else:
                val = ctrl.step(row, m, (err, ex[1]), frozen)[0]
                I = ctrl.torque.pid.i
                if mode == "trim":
                    # Diagnostic causal trim: recent commands still queued vs older input.
                    pending = (
                        np.mean(queue[-35:]) - np.mean(queue[-60:-35])
                        if j > 180
                        else 0.0
                    )
                    val -= np.clip(0.18 * pending, -12, 12)
        except ValueError as why:
            error = str(why)
            break
        orig_prev = orig
        if j == 120:
            queue = []
        if j % 2 == 0:
            alt = limited(val, alt)
            base = limited(orig, base)
        queue.append(alt)
        frozen = abs(val - alt) > 3.5
        diff[j] = (alt - base) / 350
        lane = sum(p.y[0] for p in source.laneLines[1:3]) / 2
        if sec >= 0:
            z.append(
                [
                    sec,
                    lane + x,
                    val,
                    I,
                    state[5],
                    orig - u * 350,
                    lane,
                    x,
                    abs(val - alt) > 3.5,
                ]
            )
    result = {
        "route": route,
        "case": case,
        "mode": mode,
        "stress": stress,
        "failed": error,
        "elapsed": round(sec, 2),
        "max_tick_ms": round(max(dt), 2),
    }
    if error:
        return result
    time, y, cmd, I, h, mis, raw, delta, lim = np.array(z).T
    signs = np.sign(cmd[abs(cmd) > 10])
    end = np.flatnonzero((time >= length) & (abs(delta) > 0.05))
    result.update(
        rms_cm=100 * rms(y),
        max_cm=100 * max(abs(y)),
        raw_cm=100 * rms(raw),
        slow_cm=c.band(y * 100, 100, 0.06, 0.24),
        jitter=c.band(cmd, 100, 0.75, 1.5),
        heading_delta_deg=rms(np.rad2deg(h)),
        reversals=np.sum(np.diff(signs) != 0),
        integral_peak=max(abs(I)),
        limited=lim.mean(),
        sat=np.mean(abs(cmd) >= 349),
        ref_error=rms(mis),
        entry_cm=100 * s * np.mean(y[time < 2]) if s else "",
        mid_cm=100 * s * np.mean(y[(time >= 2) & (time < length)]) if s else "",
        exit_out_cm=100 * max(-s * y[time >= length]) if s else "",
        settle_delta_s=(0 if not len(end) else round(time[end[-1]] - length + 0.01, 2))
        if s
        else "",
    )
    return result


conditions = {
    "nominal": (45, 0.075, 1, 0.27, 1),
    "fit433": (10, 0.087, 1, 0.6, 1),
    "short": (30, 0.06, 1.15, 0.2, 1),
    "late": (65, 0.09, 0.85, 0.35, 1),
    "slow": (80, 0.09, 0.8, 0.4, 1),
    "gust": (45, 0.075, 1, 0.27, 1),
    "road": (45, 0.075, 1, 0.27, 1),
    "weak_plan": (45, 0.075, 1, 0.27, 0.6),
}
modes = ["dec7", "dec18", "current", "v4", "star", "half", "full", "ifc", "trim"]
if __name__ == "__main__":
    cases = [
        56226,
        56256,
        56308,
        56905,
        55158,
        15842,
        91087,
        89734,
        89764,
        91114,
        91300,
        91360,
        77714,
        77788,
        78337,
        581019,
    ]
    jobs = [
        (k, m, p)
        for p in conditions
        for k in (cases if p == "nominal" else cases[3:7])
        for m in modes
    ]
    if "test" in sys.argv:
        for m in modes:
            print(trial((56256, m, "nominal")))
    else:
        with ProcessPoolExecutor(5) as pool:
            rows = list(pool.map(trial, jobs))
        emit("stress", [{**{k: "" for k in max(rows, key=len)}, **r} for r in rows])
