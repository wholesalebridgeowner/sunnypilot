"""Read-only trip summaries. No persistent state is updated."""

from pathlib import Path
import numpy as np
from shadow import History, review

last = None
for route in ("46f", "470", "471", "472"):
    x = np.load(Path("startup162") / (route + ".npz"))
    z = x["rows"]
    boot = x["cache"][0]
    assert np.all(z[0, 3:5] == boot[2:4])
    assert z[0, 2] == 1.0
    if last is not None:
        assert np.allclose(boot[1:4], last, rtol=0, atol=1e-5)
    last = z[-1, 2:5]
    highway = (z[:, 8] * 2.23694 >= 62) & (z[:, 8] * 2.23694 <= 81) & (z[:, 11] == 1)
    # Shadow reference for the next trip only. No inference of current grip.
    representative = float(np.median(z[highway, 2])) if highway.any() else None
    h = History(
        valid=bool(boot[5] and boot[6]), cache=float(last[0]), highway=representative
    )
    assert review(h) == "stock"
    print(route, "highway reference", representative, "terminal", last[0], review(h))
