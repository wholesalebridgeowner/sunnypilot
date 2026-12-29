"""Load the shipping files from the build's worktree and put them into the ramp loop, one LimitUnwind per fit."""
import sys, types, importlib.util, numpy as np
from loopfit import Ctl, HZ
REPO = sys.argv[-1] if sys.argv[-1].endswith("/lib/") else "selfdrive/controls/lib/"  # the lib folder of the build under test
def load(name):
  full = "ship." + name; spec = importlib.util.spec_from_file_location(full, REPO + name + ".py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
U, SP, PF = load("rampilot_limit_unwind"), load("rampilot_soft_pushback"), load("rampilot_pose_feedback")
class Ship(Ctl):
  """2346cfd's controller arithmetic with the shipping push and rule. rule/push False = 2346cfd's."""
  def __init__(s, rule=True, push=True, late=1., stock_push=False): super().__init__(); s.rule, s.push, s.late, s.u, s.full = rule, push, late, None, stock_push
  def __call__(s, plan, meas, rg, v, I, frz, sent):
    des = plan[1]; e = des - meas; lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; sh = 1. if s.full else PF.push_share(v); err = e*(1 + lsf/v**2)*sh; n = len(e)
    k = np.ones(n) if s.full else np.array([SP.p_scale(x, v) for x in e]) if s.push else .8 + .2*np.clip((np.abs(e) - .3)/.5, 0, 1)
    I = np.where(frz, I, np.clip(I + err*.3*.01, -2, 2)); fb = k*err; raw = (fb + I + des - rg)/s.f + np.clip(e/.3, -1, 1)*.05; out = np.clip(raw, -1, 1)
    if s.rule:
      if s.u is None: s.u = [U.LimitUnwind() for _ in range(n)]
      T = [t for _, t in U.AHEAD]; H = np.array(HZ); P = np.array(plan); q = np.array([[np.interp(t, H, P[:, j]) for t in T] for j in range(n)]); ch = s.late*(q - des[:, None])/s.f
      out = np.array([-s.u[j].update(True, v, -out[j], -sent[j], raw[j], fb[j]/s.f, 0., list(zip(T, ch[j]))) for j in range(n)])
    return out, I
