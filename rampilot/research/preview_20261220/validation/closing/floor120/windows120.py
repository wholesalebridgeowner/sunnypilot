import os, ast
from pathlib import Path

p = Path(os.environ["SIM"])
src = (
    (p / "base.py")
    .read_text()
    .replace("../q/", Path(os.environ["QB"]).as_posix() + "/")
)
exec(
    src[: src.index("  return out", src.index("def windows"))] + "  return out",
    globals(),
)
tree = ast.parse((p / "nextgen5.py").read_text())
tree.body = [
    x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name == "bend_windows"
]
exec(compile(tree, "windows", "exec"), globals())
D, windows, bend_windows = (globals()[key] for key in ("D", "windows", "bend_windows"))
with open("floor120/list.txt", "w") as f:
    for route in ("46d", "462"):
        d = D("00000" + route)
        for tag, lo, hi in [("fast", 62, 86), ("mid", 45, 62), ("bend", 55, 86)]:
            fn = bend_windows if tag == "bend" else windows
            ids = fn(d, "ram", 0, 86400, lo / 2.237, hi / 2.237, 3060, 3000, 0.6)
            print(route, tag, len(ids), [int(d.t[i + 60]) for i in ids])
            for i in ids:
                print(route, tag, d.t[i + 60], d.t[i + 3059] + 0.005, i, file=f)
