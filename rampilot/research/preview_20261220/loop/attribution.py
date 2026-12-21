from closed import *
from diagnostic import trim_only


def check(file):
    with open(file, "rb") as f:
        route, a, length, s, frames, data = pickle.load(f)
    ctrl = Hybrid(1.5, False)
    ref = Hybrid(None, False)
    fresh = None
    info = []
    for r, ex, freeze, _ in data:
        sec, t, stamp, on, w, u, i, cs, roll, delay, sent, d = r
        if sec >= 1.2:
            break
        m = frames[stamp]
        if sec >= 0 and fresh is None:
            fresh = Hybrid(1.5, False)
            fresh.prev = ref.prev
            fresh.torque.pid.i = ref.torque.pid.i
        cut = ref.step(r, m, ex, freeze)[0]
        val = ctrl.step(r, m, ex, freeze)[0]
        reset = fresh.step(r, m, ex, freeze)[0] if fresh else np.nan
        lane = s * sum(line.y[0] for line in m.laneLines[1:3]) * 50
        model35 = np.interp(35, m.position.x, m.position.y)
        mid35 = sum(np.interp(35, z.x, z.y) for z in m.laneLines[1:3]) / 2
        diff = [
            -s * 175 * (getattr(ctrl.torque.pid, k) - getattr(ref.torque.pid, k))
            for k in ("p", "i", "f")
        ]
        info.append(
            [
                sec,
                lane,
                s * (model35 - mid35) * 100,
                s * (val - cut),
                s * (reset - cut),
                *diff,
            ]
        )
    z = np.array(info)
    for start, end in [
        (-4, -2),
        (-2, -1),
        (-1, 0),
        (0, 0.2),
        (0.2, 0.6),
        (0.6, 1.2),
        (0, 1.2),
    ]:
        q = z[(z[:, 0] >= start) & (z[:, 0] < end), 1:]
        yield [int(a), start, end, *np.round(q.mean(axis=0), 4)]


with open("attribution.csv", "w") as f:
    wr = csv.writer(f)
    wr.writerow(
        "anchor from to lane_inside_cm plan_outside_cm added_inward reset_at_entry P I F".split()
    )
    for file in sorted(Path(".").glob("56*.pkl")):
        wr.writerows(check(file))
