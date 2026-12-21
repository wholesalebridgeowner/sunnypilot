"""Factorial entry resets holding recorded sensor input fixed. Not a driving simulation."""

import copy
import pickle
from itertools import product
from pathlib import Path

import numpy as np
from closed import Hybrid
from identify import emit


def check(case):
    with open(f"{case}.pkl", "rb") as f:
        _route, _a, _length, s, frames, data = pickle.load(f)
    ctrl = Hybrid(1.5, False)
    ref = Hybrid(None, False)
    arms = {}
    values = []
    for row, ex, freeze, _ in data:
        t = row[0]
        if t >= 1.2:
            break
        m = frames[row[2]]
        if t >= 0 and not arms:
            for factors in product([0, 1], repeat=3):
                I, centering, curvature = factors
                arm = copy.deepcopy(ctrl)
                if I:
                    arm.torque.pid.i = ref.torque.pid.i
                if centering:
                    arm.center.reset()
                if curvature:
                    arm.prev = ref.prev
                arms[factors] = arm
        cut = ref.step(row, m, ex, freeze)[0]
        ctrl.step(row, m, ex, freeze)
        if arms:
            values.append(
                [s * (arm.step(row, m, ex, freeze)[0] - cut) for arm in arms.values()]
            )
    for flags, avg in zip(arms, np.mean(values, axis=0)):
        yield {
            "case": case,
            "copy_I": flags[0],
            "reset_center": flags[1],
            "copy_curvature": flags[2],
            "inward": round(avg, 4),
        }


if __name__ == "__main__":
    emit("history", [z for k in (56226, 56256, 56308) for z in check(k)])
    age = []
    for p in Path(".").glob("*.pkl"):
        with open(p, "rb") as f:
            data = pickle.load(f)[5]
        age.extend((r[1] - r[2]) * 1e-6 for r, *_ in data)
    print("plan stamp age in ms", len(age), np.percentile(age, [0, 50, 95, 100]))
