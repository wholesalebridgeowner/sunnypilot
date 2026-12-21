"""Paired offline sensitivity tests. Only consume locally generated prep files."""

import copy
import pickle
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


def gate_torque():
    import ast, replay, rampilot_closing_pushback as gate

    env = vars(replay.ram).copy()
    env.update(
        RampilotClosingGate=gate.ClosingGate, rampilot_closing_share=gate.p_share
    )
    tree = ast.parse(
        Path(gate.__file__).with_name("latcontrol_torque.py").read_text("utf-8")
    )
    tree.body = [
        x for x in tree.body if not isinstance(x, (ast.Import, ast.ImportFrom))
    ]
    exec(compile(tree, "candidate", "exec"), env)
    return env["LatControlTorque"](env["cp"], None, env["ci"])


def controller(mode):
    if mode == "star":
        cp = params()
        return c.sp.GenericTorquePolicy(c.sp.Parent(cp), cp)
    gate = mode in ("next", "gate")
    mode = {"next": "v4", "gate": "current"}.get(mode, mode)
    ctrl = c.Hybrid(
        {"half": 0.5, "full": 1.5}.get(mode),
        mode in ("current", "v4", "dec18", "ifc"),
        mode == "dec7",
    )
    if gate:
        ctrl.torque = gate_torque()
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


from bisect import bisect_right


@lru_cache(None)
def predata(route):
    files = list(Path(".").glob(f"full_{route}_*.npz"))

    def get(k):
        a = np.concatenate([np.load(f)[k] for f in files])
        return a[a[:, 0].argsort()]

    return get("sendcan"), get("liveParameters"), get("controlsState")


def arm(mode):
    ctrl = controller("current" if mode == "prior" else mode)
    if mode == "prior":
        step_prior = ctrl.torque.update

        def prior_update(*args):
            ctrl.torque.rampilot_push_share = 1.0
            ctrl.torque.rampilot_soft = False
            return step_prior(*args)

        ctrl.torque.update = prior_update
    return ctrl


@lru_cache(None)
def pose_rows(route):
    rows = np.concatenate(
        [np.load(p)["livePose"] for p in Path(".").glob(f"full_{route}_*.npz")]
    )
    return rows[rows[:, 0].argsort()]


def set_floor(ctrl, floor):
    import ast, types, math

    env = {"math": math}
    import subprocess

    raw = subprocess.check_output(
        [
            "git",
            "show",
            "59f3892f8c123ff8802d6dcf8021c9d079642085:selfdrive/controls/lib/rampilot_soft_pushback.py",
        ],
        cwd=Path(__file__).parent,
    )
    tree = ast.parse(raw)
    tree.body = [v for v in tree.body if isinstance(v, (ast.Assign, ast.FunctionDef))]
    exec(compile(tree, "soft", "exec"), env)
    assert env["K0"] == 0.7
    env["K0"] = floor
    fn = ctrl.torque.update.__func__
    ctrl.torque.update = types.MethodType(
        types.FunctionType(
            fn.__code__,
            dict(fn.__globals__, rampilot_p_scale=env["p_scale"]),
            fn.__name__,
            fn.__defaults__,
            fn.__closure__,
        ),
        ctrl.torque,
    )


def trial(job):
    case, mode, stress = job[:3]
    mask = job[3] if len(job) > 3 else 0
    planner = mask - 32 if mask >= 32 else None
    if planner is not None:
        mask = 0
    held = len(job) > 5 and job[5] == "held"
    directory = Path("floor120") if held else Path(".")
    with (directory / (str(case) + ".pkl")).open("rb") as cache:
        route, _a, length, s, frames, data = pickle.load(cache)
    if route not in ("46b", "46d", "45f", "462"):
        raise ValueError("requires 46b, 46d, 462 or 45f")
    nominal = "dec18" if route == "462" else ("prior" if route == "45f" else "current")
    weights = (
        np.loadtxt(
            Path(c.__file__).resolve().parents[1] / "earlier/ifc/weights.csv",
            delimiter=",",
            skiprows=1,
        )[:, 0]
        * 0.25
    )
    trial_mode = mode
    variant = mode in (
        "slow",
        "fraction",
        "drift",
        "smooth",
        "ease",
        "lead",
        "decay",
        "rate",
    )
    if variant:
        mode = "current"
    floor = float(job[4]) if len(job) > 4 else None
    ctrl = arm(mode)
    if floor is not None:
        set_floor(ctrl, floor)
    lpf = avg = 0.0
    turn = 0.0
    lateral = 0.0

    trim_extra = 0.0
    ref = arm(nominal)
    gyro_bias = None
    lag, gain, stiff, tau, feedback = conditions["dahl"]
    cfg, lag = stress.split("_")
    lag = int(lag)
    send, lp, control = predata(route)
    T = data[0][0][1] * 1e-9
    start = T - (0 if cfg == "cold" else 20)
    window = control[(control[:, 0] >= start) & (control[:, 0] < T)]
    assert not len(window) or (
        len(window) > 1900 and np.max(np.diff(window[:, 0])) < 0.04
    )
    bank0 = lp[np.searchsorted(lp[:, 0], start, "right") - 1, 1]
    trim = send[np.searchsorted(send[:, 0], start, "right") - 1, 1]
    init = {"plus": 0.23, "minus": -0.23}.get(cfg, 0.0)

    def evolve(k, cmd, bank, dt):
        for _ in range(3):
            f = gain * (cmd - trim) - X[k] - 9.81 * (bank - bank0) - friction[k]
            dx = f * dt / (3 * tau)
            friction[k] += (
                3.8
                * dx
                * (1 - max(-1, min(1, friction[k] * (1 if dx > 0 else -1) / 0.23)))
            )
            X[k] += dx
            sensor[k] = max(X[k] - 0.1, min(X[k] + 0.1, sensor[k]))

    F, G = c.dynamics(data[0][0][7].vEgo, tau, stiff)
    state = np.zeros(7)
    diff = np.zeros(len(data) + 120)
    hist = np.zeros_like(diff)
    last = None
    B = q = 0.0
    z = []
    aux = []
    error = ""
    dt = []
    prev_t = None
    play = True
    U = []
    X = [0.0, 0.0]
    friction = [init, init]
    sensor = [0.0, 0.0]
    laststep = start
    for time in window[:, 0]:
        cmd = send[np.searchsorted(send[:, 0], time - lag / 100, "right") - 1, 1]
        bank = lp[np.searchsorted(lp[:, 0], time, "right") - 1, 1]
        evolve(0, cmd, bank, time - laststep)
        laststep = time
    X[1] = X[0]
    sensor[1] = sensor[0]
    friction[1] = friction[0]
    startF = friction[0]
    stamps = []
    hg = 0.0
    dxlane = 0.0
    velhist = np.zeros_like(hist)
    gyhist = np.zeros_like(hist)
    if mask & 2:
        if route != "46b":
            raise ValueError("play swap only validated on 46b")
        ts, ya = recorded(route)
        at = np.searchsorted(ts, T)
        if at < 5:
            raise ValueError("short")
        tracks = [ya[at - 1]] * 2
    queue = []
    oldstamp = None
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
        time = t * 1e-9
        step = time - laststep
        laststep = time
        assert 0 <= step < 0.04
        ix = bisect_right(stamps, time - lag / 100) - 1
        if ix < 0:
            zcmd = send[np.searchsorted(send[:, 0], time - lag / 100, "right") - 1, 1]
            cmds = (zcmd, zcmd)
        else:
            cmds = U[ix]
        for k, cmd in enumerate(cmds):
            evolve(k, cmd, roll, step)
        state[1] = (X[0] - X[1]) / v
        hg += state[1] * step
        dxlane += v * hg * step
        state[5:7] = hg, dxlane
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
        if play:
            wheel = sensor[0] - sensor[1]
        velhist[j] = hg * v
        gyhist[j] = yaw
        sense = gyhist[j - 5] if mask & 4 else yaw
        if mask & 2:
            assert route != "46d"
            bg = ya[np.searchsorted(ts, time, "right") - 1]
            for idx, a in enumerate([bg + yaw, bg]):
                tracks[idx] = max(a - 0.10, min(tracks[idx], a + 0.10))
            wheel = tracks[0] - tracks[1]
        B += (wheel - sense - B) * 0.01 / 3.01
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
        if mask & 1:
            q = -1.1 * velhist[j - 6] - 0.5 * hist[j - 6]
        if planner is not None:
            if planner & 8 or stamp != oldstamp:
                oldstamp = stamp
                ix = (
                    j - 6
                    if planner & 8
                    else j - max(0, min(20, round((t - stamp) * 1e-7) + 6))
                )
                rate = velhist[ix] if planner & 2 else (hist[ix] - hist[ix - 50]) / 0.5
                pq = (
                    -(0.5 if planner & 1 else 0.20852) * hist[ix]
                    - (1.1 if planner & 16 else 0.92306) * rate
                    + (0 if planner & 4 else 0.27772 * yaw)
                )
            q = pq
        ref.weight = 0
        ref_ex = (R * (d - w), ex[1]) if route in ("45f", "462") else ex
        orig = ref.step(r, frames[stamp], ref_ex, freeze)[0]
        shift = d - ex[0] / R - w
        if route in ("45f", "462"):
            poses = pose_rows(route)
            idx = np.searchsorted(poses[:, 0], time, "right") - 1
            if idx < 0 or time - poses[idx, 0] > 0.15 or not poses[idx, 4]:
                gyro_bias = None
                shift = 0.0
            else:
                gap = w / v**2 + poses[idx, 1] / v
                if gyro_bias is None:
                    gyro_bias = gap
                gyro_bias += (gap - gyro_bias) * 0.01 / 3.01
                shift = np.clip((gyro_bias - gap) * v**2, -0.5, 0.5)
        if mode in ("v4", "next"):
            weight += np.clip(np.clip((34.9 - v) / 3.6, 0, 1) - weight, -0.02, 0.02)
        else:
            weight = float(mode not in ("dec7", "dec18", "star", "prior"))
        ctrl.weight = weight
        err = R * (
            d - q - w + wheel - weight * (shift + np.clip(wheel - sense - B, -0.5, 0.5))
        )
        if mode == "ifc" and j >= 181:
            err += R * (np.diff(queue[-61::10])[::-1] @ weights) / 350
        if j == 120 or (alt == base and abs(val - orig_prev) < 0.000001):
            frozen = freeze
        if mask & 8 and j > 120:
            frozen = abs(val - alt) > 3.5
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
                if variant:
                    # Offline ablation: keep original pose/feedback, separate slow drift from rapid errors.
                    lane_est = (
                        source.laneLines[1].y[0] + source.laneLines[2].y[0]
                    ) * 0.5 + x
                    lateral += (lane_est - lateral) * 0.01 / 0.66
                    turn = max(abs(d - q), abs(w - wheel), turn * 0.995)
                    allowed = max(0.0, min(1.0, (0.32 - turn) / 0.17))
                    e_norm = err / R
                    extra = -175 * 0.78 * err * max(0.0, min(0.5, 0.8 - abs(e_norm)))
                    lpf += (extra - lpf) * 0.01 / 0.40
                    avg += (lpf - avg) * 0.01 / 0.40
                    if trial_mode == "ease":
                        cmd = -0.5 * avg
                    if trial_mode == "lead":
                        cmd = -20 * (lane_est - lateral)
                    if trial_mode == "rate":
                        cmd = -45 * (lane_est - lateral)
                    if trial_mode == "decay":
                        cmd = 0.5 * (avg - lpf)
                    if trial_mode == "slow":
                        cmd = 0.5 * avg
                    if trial_mode == "fraction":
                        cmd = 0.25 * extra
                    if trial_mode == "drift":
                        cmd = -12 * lateral
                    if trial_mode == "smooth":
                        cmd = 0.6 * lpf
                    trim_extra += max(-0.08, min(0.08, allowed * cmd - trim_extra))
                    val += max(-5.0, min(5.0, trim_extra))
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
        stamps.append(time)
        U.append((alt / 350, base / 350))
        queue.append(alt)
        frozen = abs(val - alt) > 3.5
        diff[j] = (alt - base) / 350
        lane = sum(p.y[0] for p in source.laneLines[1:3]) / 2
        if sec >= 0:
            if floor is not None:
                aux.append(
                    (
                        alt,
                        d - q,
                        yaw,
                        cs.vEgo,
                        source.laneLines[2].y[0] - source.laneLines[1].y[0],
                        d,
                    )
                )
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
        **({"mask": job[3]} if len(job) > 3 else {}),
        "route": route,
        "case": case,
        "mode": trial_mode,
        **({"floor": floor} if floor is not None else {}),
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
    result.update(startF=startF)
    if floor is not None:
        label = "held" if held else "trace"
        transmitted, target, ya_delta, speed, width, rawtarget = np.array(aux).T
        result.update(
            startF=startF,
            limited_jit=c.band(transmitted, 100, 0.75, 1.5),
            mph=speed.mean() * 2.23694,
            minline_cm=min(width * 0.5 - abs(y)) * 100,
        )
        np.save(
            f"floor120/{label}_{case}_{job[3]}_{floor}_{lag}.npy",
            np.array(
                [
                    time,
                    y,
                    cmd,
                    transmitted,
                    target,
                    ya_delta,
                    speed,
                    width,
                    rawtarget,
                    raw,
                ]
            ).T,
        )
    if route in ("45f", "46d"):
        grid = np.arange(_a, _a + length, 0.5) - _a
        samples = sorted(
            (t * 1e-9 - _a, 50 * (m.laneLines[1].y[0] + m.laneLines[2].y[0]))
            for t, m in frames.items()
        )
        tt, ll = np.array(samples).T
        if grid[0] < tt[0] or grid[-1] > tt[-1] + 0.10 or np.max(np.diff(tt)) > 0.10:
            raise ValueError("coverage")
        result["slow2"] = c.band(
            np.interp(grid, tt, ll) + 100 * np.interp(grid, time, delta), 2, 0.06, 0.24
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

conditions.update(
    dahl=(22, 1.86, 1, 0.05, 1),
    dahl_noplay=(22, 1.86, 1, 0.05, 1),
    dahl_late=(45, 1.86, 1, 0.05, 1),
    dahl_slow=(65, 1.86, 1, 0.05, 1),
)


def batch(name, jobs):
    with ProcessPoolExecutor(3) as pool:
        rows = list(pool.map(trial, jobs))
    emit(name, [{**{k: "" for k in max(rows, key=len)}, **r} for r in rows])


if __name__ == "__main__":
    cases = [89734, 89764, 91114, 91300, 91360, 91087, 56256]
    jobs = [
        (case, m, p + "_" + str(l))
        for case in cases
        for p in ["cold", "warm", "plus", "minus"]
        for l in (22, 45)
        for m in ("current", "next")
    ]
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(trial, jobs))
    emit("paired", [{**{k: "" for k in max(rows, key=len)}, **r} for r in rows])
