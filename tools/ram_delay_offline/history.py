"""Offline candidate for preserving lagd history. Does not connect to a device."""
from dataclasses import dataclass
import json
import math
from statistics import fmean, pstdev

CAPACITY = 50
BLOCK = 100
VERSION = 1


def validate(value):
    if type(value) not in (float, int) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("invalid delay in seconds")
    return float(value)


@dataclass(frozen=True)
class History:
    """FIFO of completed means plus the exact running mean of one partial block.

    context must identify the vehicle, estimator configuration and timing source.
    No legacy scalar is expanded into synthetic blocks. No steering output.
    """
    context: str
    completed: tuple = ()
    count: int = 0
    partial: float = 0.0

    def __post_init__(self):
        if type(self.context) is not str or not self.context:
            raise ValueError("missing context")
        if type(self.completed) is not tuple or len(self.completed) > CAPACITY - 1:
            raise ValueError("bad completed history")
        if type(self.count) is not int or not 0 <= self.count < BLOCK:
            raise ValueError("bad count")
        for delay in (*self.completed, self.partial):
            validate(delay)
        if not self.count and self.partial != 0:
            raise ValueError("unexpected partial mean")

    def accept(self, seconds):
        # Caller supplies only updates accepted by the original quality gates.
        n = self.count + 1
        mean = (self.partial * self.count + validate(seconds)) / n
        if n == BLOCK:
            return History(self.context, (*self.completed, mean)[1-CAPACITY:])
        return History(self.context, self.completed, n, mean)

    def summary(self):
        n = len(self.completed)
        return (n, fmean(self.completed) if n else None,
                pstdev(self.completed) if n >= 2 else None, self.count)

    def snapshot(self):
        return json.dumps([VERSION, self.context, self.completed, self.count, self.partial],
                          allow_nan=False, separators=(",", ":"))

    @classmethod
    def restore(cls, payload, context):
        if type(payload) is not str or len(payload) > 4096:
            raise ValueError("bad snapshot")
        obj = json.loads(payload)
        if type(obj) is not list or len(obj) != 5:
            raise ValueError("expected versioned history")
        version, key, values, count, partial = obj
        if type(version) is not int or version != VERSION or key != context or type(values) is not list:
            raise ValueError("incompatible history")
        return cls(key, tuple(values), count, partial)
