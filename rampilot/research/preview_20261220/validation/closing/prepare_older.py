import numpy as np, closed as c, inspect
from concurrent.futures import ProcessPoolExecutor
from extract_full import job


def prep(arg):
    seg, cases = arg
    src = inspect.getsource(c.prep).replace("if not s:", "if not s and not end:")
    env = vars(c).copy()
    exec(src, env)
    try:
        env["prep"](("45f", range(seg - 1, seg + 2), cases))
    except (AssertionError, ValueError) as exc:
        print("reject", exc, flush=True)


if __name__ == "__main__":
    g = {}
    for _, a, b in np.loadtxt("reverse118.txt"):
        seg = int((a - 160841.25) // 60)
        g.setdefault(seg, []).append((a, b, 0))
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(job, [("45f", i) for i in range(16, 31)]))
        list(pool.map(prep, g.items()))
