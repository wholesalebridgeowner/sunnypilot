import numpy as np
from qx_common import *
dA, dB = load("0000046b"), load("00000433"); P = np.load("bendpairs_0000046b_00000433.npy")
for t0, t1, sg, u0, u1 in P:
  print("46b %s-%s %s  <->  433 Dec 7 %s-%s" % (central(dA, t0), central(dA, t1), "R" if sg > 0 else "L", central(dB, u0), central(dB, u1)))
