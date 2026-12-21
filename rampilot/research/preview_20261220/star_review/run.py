"""Offline diagnostic using trusted, pinned StarPilot source and Ram rlogs."""

import ast, os, sys, csv, hashlib, importlib
from types import SimpleNamespace as NS
from pathlib import Path
import numpy as np
import capnp

here = Path(__file__).resolve().parent
reader = importlib.import_module(os.getenv("RAM_LOG_READER", "read"))
root = Path(os.getenv("RAM_LOG_DIR", "."))
log = NS(
    LaneChangeState=reader.log.LaneChangeState,
    ControlsState=NS(LateralTorqueState=NS(new_message=NS)),
)
DT_CTRL = 0.01
DT_MDL = 0.05
ACCELERATION_DUE_TO_GRAVITY = 9.81
CHRYSLER = NS(RAM_1500_5TH_GEN="RAM_1500_5TH_GEN")
TOYOTA = NS(TOYOTA_SIENNA="SIENNA", TOYOTA_PRIUS_TSS2="PRIUS")
crosstrek_oscillation_eps = lambda *a: False
generic_torque_supported = (
    lambda cp: cp.carFingerprint == CHRYSLER.RAM_1500_5TH_GEN
    and cp.brand == "chrysler"
    and cp.lateralTuning.which() == "torque"
)
apply_turn_assist = lambda *a: a[-1]
auto_stages = NS(
    apply_selected_deadzone=lambda *a, **kw: a[3],
    apply_stages=lambda *a, **kw: a[4:6],
    apply_selected_friction=lambda *a, **kw: a[3],
)
checks = {
    line.split()[1]: line.split()[0]
    for line in (here / "SHA256SUMS").read_text().splitlines()
}
for (
    name
) in "scalar_clip pid filter_simple drive_helpers lane_tracking lane_clearance lane_centering torque_shaping hkg_torque_policy generic_torque_policy".split():
    fn = name + ".py"
    data = (Path(os.environ["STAR_SRC"]) / fn).read_text().rstrip() + "\n"
    if hashlib.sha256(data.encode()).hexdigest() != checks[fn]:
        raise ValueError(fn)
    tree = ast.parse(data)
    tree.body = [
        node
        for node in tree.body
        if not (
            isinstance(node, ast.ImportFrom)
            and node.module.startswith(("openpilot", "opendbc"))
        )
    ]
    exec(compile(tree, fn, "exec"), globals())


class Parent:
    dt = 0.01
    accord_center_friction = False
    steering_angle_deadzone_deg = 0.0
    steer_max = 1.0

    def __init__(self, cp):
        p = cp.lateralTuning.torque
        self.torque_params = NS(
            latAccelFactor=p.latAccelFactor,
            latAccelOffset=p.latAccelOffset,
            friction=p.friction,
        )

    def update_limits(self):
        a = self.torque_params.latAccelFactor
        self.pid.set_limits(a, -a)

    def friction(self, err, dz, threshold, *args):
        assert dz == 0
        return (
            np.clip(err / threshold, -1.0, 1.0)
            * self.torque_params.friction
            * self.torque_params.latAccelFactor
        )

    def torque_from_lateral_accel(self, val, p):
        return val / p.latAccelFactor

    def _check_saturation(self, sat, *args):
        return sat


def load(key, ids):
    models = {}
    rows = []
    clock = []
    cp = cs = roll = delay = out = None
    for n in ids:
        for ev in reader.read(str(root / f"r{key}_{n}")):
            if not ev.valid:
                continue
            k = ev.which()
            t = ev.logMonoTime
            if k == "modelV2":
                models[t] = ev.modelV2
            elif k == "carParams":
                cp = ev.carParams
            elif k == "clocks":
                clock.append(ev.clocks.wallTimeNanos / 1e9 - t / 1e9 - 21600)
            elif k == "liveParameters":
                roll = ev.liveParameters.roll
            elif k == "liveDelay":
                delay = ev.liveDelay.lateralDelay
            elif k == "carOutput":
                out = ev.carOutput.actuatorsOutput.torqueOutputCan
            elif k == "carState":
                cs = ev.carState
            elif (
                k == "controlsState"
                and ev.controlsState.lateralControlState.which() == "torqueState"
            ):
                b = ev.controlsState.lateralControlState.torqueState
                rows.append(
                    (
                        t,
                        ev.controlsState.lateralPlanMonoTime,
                        b.active,
                        b.actualLateralAccel,
                        b.output,
                        b.i,
                        cs,
                        roll,
                        delay,
                        out,
                        b.desiredLateralAccel,
                    )
                )
    return cp, models, [((r[0] / 1e9 + np.median(clock)) % 86400, *r) for r in rows]


def replay(cp, models, rows, start, end):
    ctrl = LaneCenteringController()
    laws = [GenericTorquePolicy(Parent(cp), cp) for _ in range(2)]
    prev = None
    limited = False
    reset = False
    for time, t, stamp, on, measured, u, i, cs, roll, delay, out, d in rows:
        if not start - 4 <= time < end:
            continue
        m = models[stamp]
        v = cs.vEgo
        if prev is None:
            prev = [d / v**2] * 2
            for law in laws:
                law.parent.pid.i = i
        if time >= start and not reset:
            # Identical histories into the trigger for the paired-start check.
            if os.getenv("PAIRED") == "1":
                import copy

                laws[1] = copy.deepcopy(laws[0])
                prev[1] = prev[0]
                ctrl.reset()
            reset = True
        raw = m.action.desiredCurvature
        ok = 0 <= t - stamp < 125000000
        ob = LaneCenteringInput(
            m,
            int(stamp),
            bool(ok),
            raw,
            v,
            ControlMode.LATERAL_ONLY,
            bool(on),
            LaneCenteringSettings(enabled=True),
            0.01,
            bool(cs.leftBlinker or cs.rightBlinker),
            bool(cs.steeringPressed),
            False,
            measured / v**2,
            delay,
        )
        res = ctrl.update(ob)
        vm = NS(
            calc_curvature=lambda angle, speed, bank: (
                -measured / speed**2 if angle else 0.0
            )
        )
        params = NS(roll=roll, angleOffsetDeg=0.0)
        cmd = []
        for j, desired in enumerate([raw, res.candidate_curvature]):
            curv, clipped = clip_curvature(v, prev[j], desired, roll)
            if j and res.correction:
                base = clip_curvature(v, prev[j], raw, roll)[0]
                curv = ctrl.guard_applied(m, base, curv, measured / v**2, v, delay)
            prev[j] = curv
            val = laws[j].update(on, cs, vm, params, limited, curv, clipped, delay)[0]
            cmd.append(val * 350)
        limited = abs(u - out / 350) > 0.01
        if time >= start:
            assert on and not cs.steeringPressed and not ob.turn_signal_active and ok
            lane = sum(m.laneLines[k].y[0] for k in [1, 2]) * 50
            yield [
                time,
                u * 350,
                *cmd,
                -d,
                -prev[0] * v * v,
                -prev[1] * v * v,
                lane,
                delay,
                float(res.reason == "qualified"),
                v,
                measured,
            ]


if __name__ == "__main__":
    cases = np.genfromtxt(
        here.parent / "entry" / "summary.csv", delimiter=",", names=True
    )
    for key, ids, group in [
        ("46b", range(84, 89), cases[:3]),
        ("433", range(192, 195), cases[3:5]),
        ("433", range(199, 207), cases[5:]),
    ]:
        cp, models, rows = load(key, ids)
        for case in group:
            anchor = int(case["anchor"])
            start = anchor + case["trigger"]
            end = {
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
            }[anchor]
            z = np.array(list(replay(cp, models, rows, start, end + 5)))
            print(anchor, len(z), z[:, 9].mean(), flush=True)
            np.save(
                ("pair" if os.getenv("PAIRED") == "1" else "") + str(anchor) + ".npy", z
            )
