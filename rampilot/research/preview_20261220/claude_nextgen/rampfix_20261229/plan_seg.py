"""One segment's plan for the replay: t, plan curvature at 0.3..2.5 s, action curvature, lane-change state."""
import sys, numpy as np
from pathlib import Path
# observations.messages: this project's rlog reader (yields cereal events)
from observations import messages
f = Path(sys.argv[1]); o = Path("plans") / (f.parent.name[5:8] + "_" + f.parent.name.rsplit("--", 1)[1].zfill(3) + ".npz")
if not o.exists():
  T, K, A = [], [], []
  for e in messages(f):
    if e is None: break
    if e.which() != "modelV2": continue
    m = e.modelV2; v = np.array(m.velocity.x); w = np.array(m.orientationRate.z)
    if len(v) == 33 and len(w) == 33: T.append(e.logMonoTime/1e9); K.append((w/np.maximum(v, 1))[:20]); A.append(m.action.desiredCurvature)
  np.savez(o, t=np.array(T), k=np.array(K, dtype=np.float32), a=np.array(A))
