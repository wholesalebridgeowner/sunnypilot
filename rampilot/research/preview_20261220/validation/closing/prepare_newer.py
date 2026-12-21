import inspect, numpy as np, closed as c
from pathlib import Path


def prepare():
    text = (
        inspect.getsource(c.prep)
        .replace("if not s:", "if not s and not end:")
        .replace('route == "46b"', 'route in ("46b","46d")')
    )
    assert "if not s and not end:" in text
    env = vars(c).copy()
    exec(text, env)
    for a, b, *_ in np.loadtxt("road118.txt"):
        if Path(str(int(a)) + ".pkl").exists():
            continue
        seg = int((a - 152712.09) // 60)
        try:
            env["prep"](("46d", range(seg - 1, seg + 2), [(a, b, 0)]))
        except (AssertionError, ValueError) as exc:
            print("reject", int(a), exc, flush=True)


if __name__ == "__main__":
    prepare()
