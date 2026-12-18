"""Use the exact Dec 7 BlockAverage class through AST extraction, offline only."""
import ast
from pathlib import Path
import sys
import numpy as np
from history import History

def reference(source):
    tree = ast.parse(Path(source).read_text())
    cls, = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "BlockAverage"]
    scope = {"np": np}
    exec(compile(ast.Module(body=[cls], type_ignores=[]), source, "exec"), scope)
    return scope["BlockAverage"]

if __name__ == "__main__":
    Ring = reference(sys.argv[1])
    uninterrupted = Ring(50,100,0,.2)
    legacy = Ring(50,100,0,.2)
    h = History("test")
    # Known history followed by 20 short trips with only 10 accepted updates each.
    for trip in range(21):
        for j in range(5000 if not trip else 10):
            x = (.28 if (j//100)%2 else .32) if not trip else .5
            uninterrupted.update(x)
            legacy.update(x)
            h = h.accept(x)
            if h.completed:
                mu, sd = uninterrupted.get()[:2]
                assert abs(h.summary()[1]-mu) < 1e-10
                if len(h.completed)>1:
                    assert abs(h.summary()[2]-sd)<1e-10
        legacy = Ring(50,100,legacy.valid_blocks,legacy.get()[2])
        h = History.restore(h.snapshot(),"test")
        if trip in (0,1,10,20):
            print(trip, 'legacy_mean_sd', np.round(legacy.get()[:2],6),
                  'continuous_mean_sd',np.round(uninterrupted.get()[:2],6),
                  'candidate_mean_sd', np.round(h.summary()[1:3],6))
