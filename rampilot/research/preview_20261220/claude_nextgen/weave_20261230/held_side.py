import numpy as np
from base import mm
PRE = 60
def side(W, O):
  o = (W["off"][PRE:] - O["dy"])*100; q = np.apply_along_axis(lambda x: mm(x, 100), 0, W["des"][PRE:]); s = np.sign(np.where(np.abs(q) > .15, q, 0)); o = np.apply_along_axis(lambda x: mm(x, 30), 0, o)
  return np.nanmax(np.where(s != 0, o*s, np.nan), 0), np.nanmax(np.where(s != 0, -o*s, np.nan), 0)
