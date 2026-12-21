"""Offline hybrid. Reads local rlogs only. No CAN, vehicle or deployment interface."""

import os, sys, copy, csv
from pathlib import Path
from types import SimpleNamespace as NS
import numpy as np
from diagnostic import trim_only

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ["STAR_SRC"] = str(HERE / "upstream")
from star_review import run as sp

sys.path.insert(0, str(HERE.parent / "controller"))
cwd = Path.cwd()
try:
    os.chdir(HERE.parent / "controller")
    import compare as ram
finally:
    os.chdir(cwd)

ENDS = {
    56226: 56241,
    56255: 56265,
    56308: 56335,
    77715: 77768,
    77788: 77825,
    78132: 78136,
    78247: 78254,
    78338: 78351,
    78453: 78459,
    78482: 78488,
    78531: 78541,
}


def extras(route, ids):
    factor = None
    for n in ids:
        for ev in sp.reader.read(str(sp.root / f"r{route}_{n}")):
            if not ev.valid:
                continue
            if ev.which() == "liveTorqueParameters":
                factor = ev.liveTorqueParameters.latAccelFactorFiltered
            if (
                ev.which() == "controlsState"
                and ev.controlsState.lateralControlState.which() == "torqueState"
            ):
                yield ev.logMonoTime, (
                    ev.controlsState.lateralControlState.torqueState.error,
                    factor,
                )


class Hybrid:
    """One instance per alternative. Curvature right positive, torque left positive."""

    def __init__(self, strength, boost, dec=False):
        self.center = sp.LaneCenteringController()
        self.settings = (
            sp.LaneCenteringSettings(enabled=True, strength=strength)
            if strength
            else None
        )
        self.torque = copy.deepcopy(ram.old if dec else ram.new)
        self.bend = ram.BendStrength(2.0)
        self.boost = boost
        self.dec = dec
        self.prev = None

    def step(self, row, model, extra, freeze):
        time, t, stamp, on, w, logged, i, cs, roll, delay, out, d = row
        err, fac = extra
        v = cs.vEgo
        if self.prev is None:
            self.prev = d / v**2
            self.torque.pid.i = i
            freeze = True
        base = d / v**2
        target = base
        if self.settings:
            raw = model.action.desiredCurvature
            inp = sp.LaneCenteringInput(
                model,
                int(stamp),
                0 <= t - stamp < 125000000,
                raw,
                v,
                sp.ControlMode.LATERAL_ONLY,
                bool(on),
                self.settings,
                0.01,
                bool(cs.leftBlinker or cs.rightBlinker),
                bool(cs.steeringPressed),
                False,
                w / v**2,
                delay,
            )
            result = self.center.update(inp)
            if result.reason == "unqualified_model" and getattr(self, "accept_fade", False):
                self.fade_ticks += 1  # Use upstream release behavior for missing geometry.
            elif result.reason != "qualified":
                raise ValueError((time, result.reason))
            nominal = sp.clip_curvature(v, self.prev, raw, roll)[0]
            candidate = sp.clip_curvature(
                v, self.prev, result.candidate_curvature, roll
            )[0]
            target = self.center.guard_applied(
                model, nominal, candidate, w / v**2, v, delay
            )
        self.prev = target
        ctrl = self.torque
        if not self.dec:
            R = 1 + (np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5]) / v) ** 2
            # Infer the recorded measurement shift once, independently of candidate demand.
            ctrl.rampilot_curvature_shift = (d - err / R - w) / v**2
            ctrl.rampilot_push_share = 0.78
            ctrl.rampilot_soft = True
            ctrl.rampilot_bend_ff = (
                self.bend.update(on, v, target * v * v, roll * 9.81, fac, False)
                if self.boost
                else 0.0
            )
        vm = NS(
            calc_curvature=lambda angle, speed, bank: -w / speed**2 if angle else 0.0
        )
        state = NS(vEgo=v, steeringAngleDeg=1.0, steeringPressed=False)
        params = NS(roll=roll, angleOffsetDeg=0.0)
        val = ctrl.update(on, state, vm, params, freeze, target, None, False)[0]
        # Isolate demand change at the same logged integral, alongside the accumulated run.
        same = -175 * np.clip(ctrl.pid.p + i + ctrl.pid.d + ctrl.pid.f, -2.0, 2.0)
        return [350 * val, same, -target * v * v]


def process(route, ids, cases):
    cp, models, rows = sp.load(route, ids)
    assert sp.generic_torque_supported(cp)
    ext = dict(extras(route, ids))
    dec = route == "433"
    for case in cases:
        anchor = int(case["anchor"])
        s = case["sign"]
        start = anchor + case["trigger"]
        end = ENDS[anchor]
        laws = {"reference": Hybrid(None, not dec, dec)}
        if not dec:
            laws["no_boost"] = Hybrid(None, False)
        for strength in (0.5, 1.5):
            for b in ([False] if dec else [False, True]):
                laws[f"center_{strength}_boost_{int(b)}"] = Hybrid(strength, b, dec)
        names = list(laws) + ["trim_diagnostic"]
        samples = []
        freeze = True
        for row in rows:
            time, t, stamp, on, w, u, i, cs, roll, delay, out, d = row
            if not start - (2 if anchor == 78132 else 4) <= time < end + 5:
                continue
            m = models[stamp]
            assert (
                on
                and not (cs.steeringPressed or cs.leftBlinker or cs.rightBlinker)
                and str(m.meta.laneChangeState) == "off"
            )
            result = [law.step(row, m, ext[t], freeze) for law in laws.values()]
            baseline = result[0 if dec else 1]
            proposal = result[list(laws).index("center_0.5_boost_0")]
            # Evaluate only with recorded integral history. Never feed the result back.
            trim = trim_only(baseline[1], proposal[1], baseline[2])
            result.append([trim, trim, baseline[2]])
            freeze = abs(u - out / 350) > 0.01
            if time >= start:
                samples.append([time, u * 350, *np.ravel(result)])
        z = np.array(samples)
        assert np.isfinite(z).all() and np.max(np.diff(z[:, 0])) < 0.03
        entry = np.arange(len(z)) < 120
        for phase, q in [
            ("entry", entry),
            ("bend", ~entry & (z[:, 0] < end)),
            ("exit", z[:, 0] >= end),
        ]:
            data = s * z[q, 2:].reshape(q.sum(), len(names), 3)
            recorded = s * z[q, 1]
            for j, name in enumerate(names):
                run, same, req = data[:, j].T
                yield dict(
                    anchor=anchor,
                    phase=phase,
                    mode=name,
                    count=len(run),
                    recorded=recorded.mean(),
                    request=req.mean(),
                    same_i=same.mean(),
                    replay=run.mean() if name != "trim_diagnostic" else None,
                    delta_same=(same - data[:, 0, 1]).mean(),
                    delta_run=(
                        (run - data[:, 0, 0]).mean()
                        if name != "trim_diagnostic"
                        else None
                    ),
                    rmse=np.mean((run - recorded) ** 2) ** 0.5,
                    at_limit=int(sum(abs(run) >= 349.999)),
                    step=np.mean(abs(np.diff(run))),
                )


def batch(args):
    return list(process(*args))


if __name__ == "__main__":
    cases = np.genfromtxt(
        HERE.parent / "entry" / "summary.csv", delimiter=",", names=True
    )
    from concurrent.futures import ProcessPoolExecutor

    group_jobs = []
    for route, ids, subset in [
        ("46b", range(84, 89), cases[:3]),
        ("433", range(192, 195), cases[3:5]),
        ("433", range(199, 207), cases[5:]),
    ]:
        group_jobs.append((route, ids, subset))
    with ProcessPoolExecutor(max_workers=3) as pool:
        table = [item for part in pool.map(batch, group_jobs) for item in part]
    with open("hybrid.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=table[0])
        wr.writeheader()
        for r in table:
            wr.writerow(
                {k: round(v, 5) if isinstance(v, float) else v for k, v in r.items()}
            )
