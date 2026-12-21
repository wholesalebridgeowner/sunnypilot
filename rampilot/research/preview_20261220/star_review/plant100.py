import numpy as np
from scipy.linalg import expm
from functools import lru_cache


@lru_cache(None)
def dynamics(speed, tau, stiff=1.0, ratio=14.66, relax=0.6):
    # State: lateral velocity, yaw rate, front wheel angle, front/rear forces, heading, offset
    m = 2629.0
    I = 9283.659
    a = 1.7072
    b = 3.88 - a
    cf = 322493.0 * stiff
    cr = 400554.0 * stiff
    v = speed
    k = v / relax
    A = np.zeros((8, 8))
    A[0, [1, 3, 4]] = [-v, 1 / m, 1 / m]
    A[1, [3, 4]] = [a / I, -b / I]
    A[2, [2, 7]] = [-1 / tau, 1 / (tau * ratio)]
    A[3, [0, 1, 2, 3]] = k * np.array([-cf / v, -cf * a / v, cf, -1])
    A[4, [0, 1, 4]] = k * np.array([-cr / v, cr * b / v, -1])
    A[5, 1] = 1
    A[6, [0, 5]] = [1, v]
    F = expm(A * 0.01)
    return F[:7, :7], F[:7, 7]
