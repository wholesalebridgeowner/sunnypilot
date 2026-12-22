"""Offline classification only. No writes to vehicle state or notifications."""

from dataclasses import dataclass, replace
from math import isfinite
from typing import Optional
import unittest


@dataclass(frozen=True)
class History:
    compatible: bool = False
    recent: bool = False
    valid: bool = False
    same_vehicle_configuration: bool = False
    qualified_history: bool = False
    independent_grip_evidence: bool = False
    adverse_or_uncertain: bool = True
    cache: Optional[float] = None
    highway: Optional[float] = None


def review(h):
    if (
        not all(
            v is True
            for v in (
                h.compatible,
                h.recent,
                h.valid,
                h.same_vehicle_configuration,
                h.qualified_history,
                h.independent_grip_evidence,
            )
        )
        or h.adverse_or_uncertain is not False
    ):
        return "stock"
    if any(
        type(x) not in (int, float) or not isfinite(x) or not 0.2 <= x <= 5
        for x in (h.cache, h.highway)
    ):
        return "stock"
    return "manual review only"


def annotate(h, notice):
    # No notification supplies evidence of grip. No authorization path.
    return (
        replace(h, adverse_or_uncertain=True) if notice in ("wet", "uncertain") else h
    )


class Check(unittest.TestCase):
    def setUp(self):
        self.d = History(True, True, True, True, True, True, False, 1.12, 1.11)

    def test_no_evidence(self):
        self.assertEqual(review(History()), "stock")
        self.assertEqual(review(self.d), "manual review only")

    def test_each_missing_gate(self):
        for key in list(vars(self.d))[:6]:
            for v in (False, None):
                self.assertEqual(review(replace(self.d, **{key: v})), "stock")

    def test_bad_values(self):
        for key in ("cache", "highway"):
            for v in (None, True, 0, 10, float("nan"), float("inf")):
                self.assertEqual(review(replace(self.d, **{key: v})), "stock")

    def test_never_upgrade(self):
        h = replace(self.d, independent_grip_evidence=False)
        for notice in (None, "wet", "dry", "stale", "uncertain", "offline"):
            h = annotate(h, notice)
            self.assertEqual(review(h), "stock")
        self.assertEqual(review(annotate(annotate(self.d, "wet"), "dry")), "stock")

    def test_short_trip_or_restart(self):
        for k in ("qualified_history", "recent", "valid", "same_vehicle_configuration"):
            self.assertEqual(review(replace(self.d, **{k: False})), "stock")


if __name__ == "__main__":
    unittest.main()
