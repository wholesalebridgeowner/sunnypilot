"""Offline comparison rule. Inputs are same-state command estimates, left positive."""

from math import isfinite


def trim_only(reference, proposal, demand):
    if not all(isfinite(x) for x in (reference, proposal, demand)):
        raise ValueError("missing replay input")
    if (
        reference * demand <= 0
        or proposal * reference <= 0
        or abs(proposal) >= abs(reference)
    ):
        return reference
    return proposal
