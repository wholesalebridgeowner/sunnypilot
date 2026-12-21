"""Codex #7916340169: split the same-road straight comparison into steady bias, slow weave, rapid command jitter and
lane-line quality. Wraps qx_sameroad.metrics; prints metres/cm and counts only, never positions."""
import sys, numpy as np
import qx_sameroad as S
from qx_common import at, lane_cm
base = S.metrics
def metrics(d, t0, t1, mode):
  r = base(d, t0, t1, mode)
  if not isinstance(r, dict): return r
  tg = np.arange(t0, t1, 0.5)
  lt, lane, conf, width = lane_cm(d)
  L = at(np.c_[lt, lane], 1, tg, 0.85)
  r["rms"] = float(np.sqrt(np.mean(L ** 2))); r["std"] = float(np.std(L))
  k = (lt >= t0) & (lt <= t1)
  r["lq"] = float(np.median(conf[k])); r["wstd"] = float(100 * np.std(width[k]))
  r["lfast"] = S.band(L, 2, 0.25, 0.95)                         # lane offset 0.25-0.95 Hz (camera + truck)
  CT = d["CT"]; kc = (CT[:, 0] >= t0) & (CT[:, 0] <= t1); r["ct_hz"] = float(1 / np.median(np.diff(CT[kc, 0]))) if kc.sum() > 3 else np.nan
  if mode == "auto" and r["ct_hz"] >= 4.5:
    tf = np.arange(t0, t1, 0.2); dsd = at(CT, 4, tf, 0.45)
    r["cjit"] = S.band(dsd, 5, 0.75, 1.5) if not np.isnan(dsd).any() else np.nan
  else: r["cjit"] = np.nan
  return r
S.metrics = metrics
if __name__ == "__main__":
  sys.argv = [sys.argv[0]] + sys.argv[1:]
  exec(compile(open(S.__file__).read().split('if __name__ == "__main__":')[1].replace("\n  ", "\n"), S.__file__, "exec"), vars(S))
