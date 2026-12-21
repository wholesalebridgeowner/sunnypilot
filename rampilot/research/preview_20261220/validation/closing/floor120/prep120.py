import inspect, closed as c
from concurrent.futures import ProcessPoolExecutor


def run(job):
    (route, seg), cases = job
    src = (
        inspect.getsource(c.prep)
        .replace("if not s:", "if not s and not end:")
        .replace('route == "46b"', 'route in ("46b","46d")')
        .replace("sec < -(4 if s else 2)", "sec < -.605")
        .replace("with open(str(int(a))", 'with open("floor120/"+str(int(a))')
    )
    env = vars(c).copy()
    exec(src, env)
    try:
        env["prep"](
            (route, range(max(29 if route == "462" else 0, seg - 1), seg + 2), cases)
        )
    except (AssertionError, ValueError) as e:
        print("reject", job, e, flush=True)


if __name__ == "__main__":
    groups = {}
    for line in open("floor120/list.txt"):
        route, tag, t, e, i = line.split()
        a = float(t)
        seg = (
            int((a - 152712.09) // 60)
            if route == "46d"
            else 29 + int((a - 15379.8) // 60)
        )
        groups.setdefault((route, seg), []).append((a, float(e), 0))
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(run, groups.items()))
