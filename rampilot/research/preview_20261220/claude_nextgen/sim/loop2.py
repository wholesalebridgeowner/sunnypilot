from loop import *
def soft(f=2., k0=.4, e0=.1, e1=.4, ki=.3, fric=.05, fr0=None, df=1., dtau=0., d0=.1, d1=.4, meas="angle"):
  """Push-back at k0 strength for small errors, full strength from e1 on. fr0: stick help for small errors. dtau: the small fast part of the request followed slower."""
  def c(st, des, act, g, rg, v, I, frz, k):
    m = act
    if meas == "mix":
      b = st.get("b"); b = (act - g) if b is None else b + DT/(3. + DT)*((act - g) - b); st["b"] = b; m = g + b
    lsf = np.interp(v, [0, 10, 20, 30], [15, 13, 10, 5])**2; dd = des
    if dtau: q = st.get("d", des); q = q + DT/(dtau + DT)*(des - q); st["d"] = q; w = np.clip((np.abs(des - q) - d0)/(d1 - d0), 0, 1); dd = q + (des - q)*w
    e = dd - m; w = np.clip((np.abs(e) - e0)/(e1 - e0), 0, 1); kk = k0 + (1 - k0)*w; err = e*(1 + lsf/v**2); ff = fric if fr0 is None else fr0 + (fric - fr0)*w
    I = np.where(frz, I, I + err*ki*DT); return (kk*err + I + dd - rg)/f + np.clip(e/.3, -1, 1)*ff, I
  return c
def still(): return lambda st, des, act, g, rg, v, I, frz, k: ((lambda q: (st.__setitem__("q", q), (q - st.setdefault("r0", rg*0) - rg)/2. + I/2.)[1])(st.get("q", des) + DT/(3.)*(des - st.get("q", des))), I)
if __name__ == "__main__":
  V = [("current strength 2.0, as on the truck", base_ctrl()), ("older build's strength 1.5", base_ctrl(f=1.5)), ("push-back x.5", base_ctrl(kp=.5)), ("push-back x.25", base_ctrl(kp=.25)), ("no push-back (slow trim only)", base_ctrl(kp=0.)), ("no push-back, no stick help", base_ctrl(kp=0., fric=0.)),
    ("soft on small errors: .4 below .1, full at .4", soft()), ("same, .2", soft(k0=.2)), ("same, .2 and no stick help when small", soft(k0=.2, fr0=0.)), ("same, 0 and no stick help when small", soft(k0=0., fr0=0.)), (".2, none, full only from .6", soft(k0=.2, fr0=0., e1=.6)),
    (".2, none + small fast request .3 s slower", soft(k0=.2, fr0=0., dtau=.3)), (".2, none + small fast request .15 s slower", soft(k0=.2, fr0=0., dtau=.15)), ("motion sensor + .5 push-back", base_ctrl(kp=.5, meas="mix")), ("motion sensor + .2 soft, none", soft(k0=.2, fr0=0., meas="mix")), ("everything at 2.5", base_ctrl(f=2.5)), ("request only, followed over 3 s (floor)", still())]
  for lab, f, lo, hi, sets in (("62-86 mph", "plant_62.npz", 62, 86, (("current-strength drives", ("00000456", "00000458", "00000459")), ("older-strength drives", ("0000044d", "00000454")))), ("45-62 mph", "plant_45.npz", 45, 62, (("all drives", ("00000456", "00000458", "00000459", "0000044d", "00000454", "00000453")),))):
    for sl, rs in sets:
      z = np.load(f); W = prep(rs, lo, hi, (z["p"], float(z["w"])), N=2500, straight=.5); print("\n## %s, %s: %d pieces of 25 s\n%-44s %s" % (lab, sl, W["res"].shape[1], "", HEAD)); L = dict(ay=W["ays"][PRE:], u=W["u"][PRE:], des=W["des"][PRE:], dy=np.zeros_like(W["res"]), act=W["act"][PRE:]); line("recorded", score(W, L))
      for n, c in V: line(n, score(W, run(W, c)))
