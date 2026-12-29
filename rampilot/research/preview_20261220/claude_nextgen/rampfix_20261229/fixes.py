"""Fix candidates. Every one may only make the request smaller, never larger, never past zero."""
import numpy as np
from free2 import HZ, DT
RATE = 300/350.   # full torque per s: 6 units per 50 Hz send
def preview(r=RATE, decay=.6, hmax=2.5):
  """Never ask for more than can still be unwound in time for what the plan needs later."""
  def f(st, out, raw, fb, plan, sent, F):
    s = np.sign(out); b = np.full_like(out, 9.)
    for i, h in enumerate(HZ):
      if h <= .5 or h > hmax: continue
      Rh = raw + (plan[i] - plan[1])/F - fb*(1 - np.exp(-(h - .5)/decay)); b = np.minimum(b, np.maximum(s*Rh + r*(h - .5), 0))
    return s*np.minimum(np.abs(out), b)
  return f
def arrive(r=RATE, lagmax=1.5, gap=.06, decay=None):
  """Aim for what the plan needs when the steering arrives: look ahead by the time the step limit needs to close the gap."""
  def f(st, out, raw, fb, plan, sent, F):
    s = np.sign(out); lag = np.clip((np.abs(out - sent) - gap)/r, 0, lagmax); H = np.array(HZ); Pm = np.array(plan); x = .5 + lag; j = np.clip(np.searchsorted(H, x) - 1, 0, len(H)-2); J = np.arange(len(out)); w = (x - H[j])/(H[j+1] - H[j]); p = Pm[j, J]*(1-w) + Pm[j+1, J]*w
    Rl = raw + (p - plan[1])/F - (fb*(1 - np.exp(-lag/decay)) if decay else 0); return s*np.clip(s*Rl, 0, np.abs(out))
  return f
def turnback(tau=.05, thr=1.0, gap=.06):
  """Turn back when the request turns back, instead of still chasing the old peak."""
  def f(st, out, raw, fb, plan, sent, F):
    a = np.abs(raw)*np.sign(out)*np.sign(raw); q = st.get("tb", a); nq = q + DT/(tau + DT)*(a - q); rate = (nq - q)/DT; st["tb"] = nq; s = np.sign(out)
    chase = (s*sent > 0) & (np.abs(out) - s*sent > gap) & (rate < -thr); return np.where(chase, s*np.maximum(s*sent - .02, 0), out)
  return f
def both(*fs):
  def f(st, out, raw, fb, plan, sent, F):
    o = out
    for g in fs: o = g(st, o, raw, fb, plan, sent, F)
    return o
  return f
def preview2(hold=1.0, chase=1.0, decay=.6, hmax=2.5, gap=.08, tau=.0, cut=None):
  """preview() with two paces: `hold` while the steering is where it was asked to be (inf = never let go early), `chase` while the step limit has it behind."""
  def f(st, out, raw, fb, plan, sent, F):
    s = np.sign(out); behind = np.abs(out - sent) > gap; b = np.full_like(out, 9.); r = np.where(behind, chase, hold)*RATE
    if np.isinf(hold): r = np.where(behind, chase*RATE, 99.)
    for i, h in enumerate(HZ):
      if h <= .5 or h > hmax: continue
      Rh = raw + (plan[i] - plan[1])/F - fb*(1 - np.exp(-(h - .5)/decay)); b = np.minimum(b, np.maximum(s*Rh + r*(h - .5), 0))
    return s*np.minimum(np.abs(out), b)
  return f

def turnback2(tau=.05, thr=.7, gap=.06, reach=.6):
  """turnback() only when the request, falling as it does now, gets down to the torque sent within `reach` s."""
  def f(st, out, raw, fb, plan, sent, F):
    a = raw*np.sign(out)*np.sign(raw)*np.sign(raw); q = st.get("tb", raw); nq = q + DT/(tau + DT)*(raw - q); rate = (nq - q)/DT; st["tb"] = nq; s = np.sign(out); r = s*rate
    chase = (s*sent > 0) & (np.abs(out) - s*sent > gap) & (r < -thr) & (s*nq + r*reach < s*sent); return np.where(chase, s*np.maximum(s*sent - .02, 0), out)
  return f
