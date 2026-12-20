"""Offline classification of repeated request reversals opposed by observed yaw and lane drift."""

from collections import deque
from math import isfinite


class WeaveDetector:
    def __init__(self):
        self.reset()

    def reset(self):
        self.history = deque()
        self.events = deque()
        self.last = None
        self.sign = 0
        self.strength = 0.0
        self.pending = 0
        self.count = 0

    def step(self, t, desired, yaw, lane, valid):
        if (
            not valid
            or not all(map(isfinite, [t, desired, yaw, lane]))
            or abs(yaw) > 1.5
            or abs(desired) > 0.55
            or (self.last is not None and not 0.06 < t - self.last < 0.14)
        ):
            self.reset()
            return 0.0
        self.last = t
        self.history.append((t, lane, yaw))
        while t - self.history[0][0] > 0.81:
            self.history.popleft()
        while self.events and t - self.events[0][0] > 16:
            self.events.popleft()
        sign = 1 if desired > 0.05 else -1 if desired < -0.05 else 0
        self.count = self.count + 1 if sign == self.pending else 1
        self.pending = sign
        if sign and sign != self.sign and self.count >= 3:
            if self.sign and t - self.history[0][0] > 0.65:
                drift = sign * (lane - self.history[0][1])
                turning = sign * self.history[-3][2]
                if drift < -2 and turning < -0.065:
                    if self.events and (
                        self.events[-1][1] == sign
                        or not 1.2 < t - self.events[-1][0] < 7
                    ):
                        self.events.clear()
                    self.events.append((t, sign))
            self.sign = sign
        active = len(self.events) >= 3 and t - self.events[-1][0] < 6
        self.strength += 0.12 * (float(active) - self.strength)
        return self.strength


def detect(x, lanes):
    import numpy as np

    state = WeaveDetector()
    result = []
    for row in x:
        t = row[0]
        j = np.searchsorted(lanes[:, 0], t, side="right") - 1
        if j < 0:
            state.reset()
            result.append(0.0)
            continue
        stamp, lane, conf, _, width, off = lanes[j]
        good = (
            row[8]
            and 58 <= row[11] <= 67
            and t - stamp <= 0.6
            and conf > 0.65
            and off
            and 2.7 < width < 4.6
        )
        result.append(state.step(t, row[3], row[12], lane, good))
    return np.array(result)
