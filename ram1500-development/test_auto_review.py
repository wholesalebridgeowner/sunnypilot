"""Fixture-only tests: no Comma, credentials, Railway or real driver inputs."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
import json
from types import SimpleNamespace
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent))
from auto_review import RouteMetrics, compare, summarize_log_messages, SCHEMA_COMMIT, KNOWN_BUILDS
import auto_review_job
from auto_review_job import (group_routes, route_key, clock_audit_key, bounded_trial_key, read_json_or_none,
                             regression_origin_key, anonymous_clock_counts, MAX_COMPRESSED, MAX_SEGMENTS, pinned_qlog_messages,
                             SourcePinError, run, PREFIX, safe_trial_rejection_reason)
from auto_review_alerts import Phone, STATE_KEY
from auto_review_clock_audit import audit_clock_order, ClockAuditSourceError
from auto_review_bounded_order import source_pinned_bounded_messages, OrderingTrialError

T = datetime(2026, 11, 19, 15, 0, tzinfo=timezone.utc)

def obj(route, segment, hours_ago=12, size=100, etag="v1"):
    return {"Key": f"logs/{route}/{segment}/qlog.zst",
            "Size": size, "LastModified": T - timedelta(hours=hours_ago),
            "ETag": etag}

class AnalysisTests(unittest.TestCase):
    def test_measures_lane_change_headway_and_discrete_alert(self):
        a = RouteMetrics()
        a.ingest("carParams", 0, {"openpilotLongitudinalControl": False, "pcmCruise": True})
        a.ingest("carState", 1, {"vEgo": 20.0, "aEgo": 0.2,
                 "gasPressed": False, "brakePressed": False, "cruiseState": {"enabled": True},
                 "steeringRateDeg": 1.5})
        a.ingest("radarState", 1.1, {"leadOne": {"status": True, "dRel": 32}})
        a.ingest("drivingModelData", 1.15, {"meta": {"laneChangeState": "laneChangeStarting",
                                                      "laneChangeDirection": "left"}})
        a.ingest("carState", 1.2, {"vEgo": 20.0, "aEgo": 0.25, "gasPressed": False,
                 "brakePressed": False, "cruiseState": {"enabled": True},
                 "steeringRateDeg": 4.5})
        a.ingest("onroadEvents", 1.3, ["steerSaturated"])
        a.ingest("onroadEvents", 1.4, ["steerSaturated"])
        a.ingest("drivingModelData", 2.5, {"meta": {"laneChangeState": "laneChangeFinishing",
                                                      "laneChangeDirection": "left"}})
        # A new alert episode requires an observed published absence.
        a.ingest("onroadEvents", 2.6, [])
        a.ingest("onroadEvents", 3.1, ["steerSaturated"])
        result = a.report()
        self.assertEqual(result["leadHeadway"]["medianSeconds"], 1.6)
        self.assertEqual(result["laneChange"]["completeStartingWindows"], 1)
        self.assertEqual(result["laneChange"]["p90PeakSteeringRateDegPerSecond"], 4.5)
        self.assertEqual(result["steering"]["steerSaturatedEventEpisodes"], 2)
        self.assertFalse(result["cruiseOwnership"]["carParams"]["openpilotLongitudinalControl"])
        self.assertNotIn("route", result)

    def test_prevents_false_headway_when_driver_presses_pedal(self):
        a = RouteMetrics()
        a.ingest("carState", 1, {"vEgo": 20, "gasPressed": True,
                 "brakePressed": False, "cruiseState": {"enabled": True}})
        a.ingest("radarState", 1.1, {"leadOne": {"status": True, "dRel": 40}})
        self.assertEqual(a.report()["leadHeadway"]["eligibleCruiseSamples"], 0)

    def test_comparison_has_no_unsupported_causal_claim(self):
        current = {"laneChange": {"medianStartingSeconds": 2.4},
                   "steering": {"steerSaturatedEventEpisodes": 2}}
        previous = {"laneChange": {"medianStartingSeconds": 3.1},
                    "steering": {"steerSaturatedEventEpisodes": 4}}
        delta = compare(current, previous)
        self.assertTrue(delta["baselineAvailable"])
        self.assertEqual(delta["metrics"]["laneChange.medianStartingSeconds"]["delta"], -.7)
        self.assertIn("Observational", delta["interpretation"])
        self.assertFalse(compare(current, None)["baselineAvailable"])

    def test_route_gate_requires_contiguous_segs_and_30_minutes_quiet(self):
        route = "device|000003d8--abc"
        self.assertEqual(len(group_routes([obj(route, 0), obj(route, 1)], T)), 1)
        self.assertEqual(group_routes([obj(route, 0), obj(route, 2)], T), [])
        # Important: a fresh segment must not be discarded while earlier segments pass.
        self.assertEqual(group_routes([obj(route, 0), obj(route, 1, hours_ago=0.1)], T), [])
        self.assertEqual(len(group_routes([obj(route, 0, hours_ago=0.75)], T)), 1)
        self.assertEqual(group_routes([obj(route, 0, size=MAX_COMPRESSED+1)], T), [])
        self.assertEqual(group_routes([obj(route, 0, size=0)], T), [])
        self.assertEqual(group_routes([obj(route, 0, hours_ago=400)], T), [])

    def test_route_fingerprint_is_idempotent_and_private(self):
        route = "private-id|000003d8--abc"
        a = group_routes([obj(route, 0)], T)[0]
        b = group_routes([obj(route, 0)], T)[0]
        self.assertEqual(route_key(a), route_key(b))
        self.assertNotIn("private-id", route_key(a))
        changed = group_routes([obj(route, 0, etag="v2")], T)[0]
        self.assertNotEqual(route_key(a), route_key(changed))

    def test_out_of_order_route_fails(self):
        a = RouteMetrics()
        a.ingest("carState", 10, {})
        with self.assertRaisesRegex(ValueError, "non-monotonic"):
            a.ingest("carState", 8, {})

class FakeMessage:
    def __init__(self, kind, time, payload):
        self.kind = kind
        self.logMonoTime = int(time * 1_000_000_000)
        setattr(self, kind, payload)

    def which(self):
        return self.kind


def source_header(time=-900, commit=SCHEMA_COMMIT):
    return FakeMessage("initData", time, SimpleNamespace(gitCommit=commit))


def car_state(time):
    return FakeMessage("carState", time, {"vEgo": 20.0,
                       "aEgo": 0.0, "cruiseState": {"enabled": False}})


class MissingKey(Exception):
    response = {"Error": {"Code": "NoSuchKey"}}


class FixtureS3:
    def __init__(self, objects):
        self.objects = objects
        self.reports = {}

    def get_paginator(self, name):
        assert name == "list_objects_v2"
        return self

    def paginate(self, **_):
        return [{"Contents": self.objects}]

    def get_object(self, *, Key, **_):
        if Key not in self.reports:
            raise MissingKey()
        return {"Body": SimpleNamespace(read=lambda: json.dumps(self.reports[Key]).encode())}

    def put_object(self, *, Key, Body, **_):
        self.reports[Key] = json.loads(Body)

    def download_file(self, _bucket, _key, output):
        Path(output).write_bytes(b"synthetic")


class StorageError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


class FlakyStorageTests(unittest.TestCase):
    """The bucket sometimes answers a read of a missing record with RequestCanceled (12/1-12/2, a crashed run every
    few hours): the read is retried; a lasting failure still fails the run; other errors are not retried."""

    def storage(self, errors, record):
        calls = []

        class S3:
            def get_object(self, *, Bucket, Key):
                calls.append(Key)
                if len(calls) <= len(errors):
                    raise errors[len(calls) - 1]
                if record is None:
                    raise MissingKey()
                return {"Body": SimpleNamespace(read=lambda: json.dumps(record).encode())}
        return S3(), calls

    def test_canceled_read_of_a_missing_record_is_retried(self):
        s3, calls = self.storage([StorageError("RequestCanceled")], None)
        sleeps = []
        self.assertIsNone(read_json_or_none(s3, "bucket", "key", sleep=sleeps.append))
        self.assertEqual(2, len(calls))
        self.assertEqual([0.5], sleeps)

    def test_canceled_reads_then_the_record(self):
        s3, calls = self.storage([StorageError("RequestCanceled"), StorageError("503")], {"status": "quarantined"})
        sleeps = []
        self.assertEqual({"status": "quarantined"}, read_json_or_none(s3, "bucket", "key", sleep=sleeps.append))
        self.assertEqual(3, len(calls))
        self.assertEqual([0.5, 1.0], sleeps)

    def test_lasting_failure_still_fails_the_run(self):
        s3, calls = self.storage([StorageError("RequestCanceled")] * 4, None)
        sleeps = []
        with self.assertRaises(StorageError):
            read_json_or_none(s3, "bucket", "key", sleep=sleeps.append)
        self.assertEqual(4, len(calls))
        self.assertEqual([0.5, 1.0, 2.0], sleeps)

    def test_other_errors_are_not_retried(self):
        for err in (StorageError("AccessDenied"), ValueError("not a storage error")):
            s3, calls = self.storage([err], None)
            sleeps = []
            with self.assertRaises(type(err)):
                read_json_or_none(s3, "bucket", "key", sleep=sleeps.append)
            self.assertEqual((1, []), (len(calls), sleeps), err)

    def test_run_survives_a_canceled_bounded_trial_read(self):
        # The crashed runs' read: a quarantined route's missing bounded-trial record, canceled once
        objects = [obj("route-a", 0), obj("route-a", 1)]
        s3 = FixtureS3(objects)
        candidate = group_routes(objects, T)[0]
        s3.reports[route_key(candidate)] = {"status": "quarantined"}
        s3.reports[clock_audit_key(candidate)] = {"status": "clock_order_audited", "inversionsOverHalfSecond": 0}
        canceled = []
        real_get = s3.get_object

        def get_object(*, Key, **kw):
            if Key == bounded_trial_key(candidate) and not canceled:
                canceled.append(Key)
                raise StorageError("RequestCanceled")
            return real_get(Key=Key, **kw)
        s3.get_object = get_object
        with mock.patch.object(auto_review_job, "STORAGE_RETRY_DELAYS", (0, 0, 0)):
            result = run(s3, "bucket", T, reader=None)
        self.assertEqual([bounded_trial_key(candidate)], canceled)
        self.assertEqual({"status": "no_new_eligible_routes", "eligible": 1}, result)


class ContinuityTests(unittest.TestCase):
    def test_replayed_old_initdata_does_not_shift_or_reverse_route_clock(self):
        def read(path):
            segment = int(Path(path).parent.name)
            yield source_header(-900 if segment else 1)
            yield car_state(10 + 10 * segment)
        data = summarize_log_messages(
            pinned_qlog_messages([Path("0/qlog.zst"), Path("1/qlog.zst")], read))
        self.assertEqual(data["messageCounts"]["carState"], 2)
        self.assertEqual(data["durationSeconds"], 10.0)
        self.assertIn("Q-logs are sampled", " ".join(data["limitations"]))

    def test_missing_or_mismatched_per_segment_source_fails_closed(self):
        def wrong(path):
            if Path(path).parent.name == "1":
                yield source_header(commit="bad")
            else:
                yield source_header()
            yield car_state(10)
        with self.assertRaises(SourcePinError):
            list(pinned_qlog_messages([Path("0/qlog.zst"), Path("1/qlog.zst")], wrong))

        def missing(path):
            if Path(path).parent.name != "1":
                yield source_header()
            yield car_state(10)
        with self.assertRaises(SourcePinError):
            list(pinned_qlog_messages([Path("0/qlog.zst"), Path("1/qlog.zst")], missing))

    def test_real_out_of_order_motion_is_not_silently_sorted(self):
        def read(_):
            yield source_header()
            yield car_state(10)
            yield car_state(8)
        with self.assertRaisesRegex(ValueError, "non-monotonic"):
            summarize_log_messages(pinned_qlog_messages([Path("0/qlog.zst")], read))

    def test_heartbeat_is_not_a_second_alert_episode(self):
        review = RouteMetrics()
        review.ingest("onroadEvents", 1.0, ["steerSaturated"])
        review.ingest("onroadEvents", 2.002, ["steerSaturated"])
        self.assertEqual(review.report()["steering"]["steerSaturatedEventEpisodes"], 1)
        review.ingest("onroadEvents", 3.004, [])
        review.ingest("onroadEvents", 4.005, ["steerSaturated"])
        self.assertEqual(review.report()["steering"]["steerSaturatedEventEpisodes"], 2)

    def test_failed_route_written_private_then_skipped_on_next_cron(self):
        s3 = FixtureS3([obj("synthetic|000003d8--abc", 0)])
        def fail(_):
            yield source_header()
            raise ValueError("SENSITIVE_UNTRUSTED_EXCEPTION_MESSAGE")
        first = run(s3, "fake-bucket", T, fail)
        self.assertEqual(first["status"], "route_quarantined")
        self.assertEqual(first["reason"], "decode_or_order_invalid")
        self.assertEqual(len(s3.reports), 1)
        self.assertNotIn("SENSITIVE", json.dumps(s3.reports))
        self.assertNotIn("synthetic|", json.dumps(s3.reports))
        second = run(s3, "fake-bucket", T, fail)
        self.assertEqual(second["status"], "clock_diagnostic_saved")
        self.assertEqual(second["diagnostic"], "reader_or_clock_invalid")
        self.assertNotIn("SENSITIVE", json.dumps(s3.reports))
        third = run(s3, "fake-bucket", T, fail)
        self.assertEqual(third["status"], "no_new_eligible_routes")

    def test_same_route_reupload_is_not_an_independent_comparison(self):
        s3 = FixtureS3([obj("synthetic|000003d8--abc", 0, etag="v2")])
        candidate = group_routes(s3.objects, T)[0]
        s3.reports[PREFIX + "latest.json"] = {
            "routeHash": candidate["hash"],
            "metrics": {"steering": {"steerSaturatedEventEpisodes": 99}},
            "routeUpdatedAt": (T - timedelta(days=1)).isoformat(),
        }
        def read(_):
            yield source_header()
            yield car_state(10)
        result = run(s3, "fake-bucket", T, read)
        self.assertEqual(result["status"], "review_saved")
        self.assertFalse(result["comparisonBaseline"])
        self.assertEqual(s3.reports[route_key(candidate)]["sourceVerifiedSegments"], 1)
        self.assertNotIn("largeDifference", str(compare(
            {"steering": {"steerSaturatedEventEpisodes": 1}},
            {"steering": {"steerSaturatedEventEpisodes": 0}})))


class AnonymousClockAuditTests(unittest.TestCase):
    def test_old_clock_metadata_is_ignored_but_inversions_are_counted(self):
        def reader(path):
            seg = int(Path(path).parent.name)
            yield source_header(-900)
            if seg == 0:
                yield car_state(10)
                yield car_state(8)  # a within-segment reversal
            else:
                yield car_state(5)  # a cross-segment reversal
                yield car_state(6)
        result = audit_clock_order([Path("0/qlog.zst"),
                                    Path("1/qlog.zst")], reader)
        self.assertEqual(result["segmentsVerified"], 2)
        self.assertEqual(result["observations"], 4)
        self.assertEqual(result["inversionsOverHalfSecond"], 2)
        self.assertEqual(result["withinSegmentInversions"], 1)
        self.assertEqual(result["crossSegmentInversions"], 1)
        self.assertEqual(result["inversionSizeBands"]["twoToTenSeconds"], 2)
        self.assertNotIn("route", json.dumps(result).lower())
        self.assertNotIn("900", json.dumps(result))

    def test_console_allowlist_cannot_emit_private_payload(self):
        unsafe = {"status": "clock_order_audited", "route": "SECRET",
                  "driverNote": "SECRET", "routeHash": "SECRET",
                  "segmentsVerified": 2, "observations": 50,
                  "inversionsOverHalfSecond": 1,
                  "inversionSizeBands": {"underTwoSeconds": 1,
                                         "unknown": "SECRET"}}
        safe = anonymous_clock_counts(unsafe)
        self.assertEqual(safe["inversionsOverHalfSecond"], 1)
        self.assertNotIn("SECRET", json.dumps(safe))
        self.assertNotIn("route", json.dumps(safe).lower())
        self.assertIsNone(anonymous_clock_counts({"status": "quarantined"}))

    def test_clock_audit_source_pin_fails_closed(self):
        def read(_):
            yield source_header(commit="unverified")
            yield car_state(10)
        with self.assertRaises(ClockAuditSourceError):
            audit_clock_order([Path("0/qlog.zst")], read)

    def test_private_diagnostic_does_not_turn_quarantine_into_driving_report(self):
        s3 = FixtureS3([obj("secret-device|secret-route", 0)])
        def reversed_clock(_):
            yield source_header()
            yield car_state(10)
            yield car_state(8)
        # This is a pre-existing quarantine from the old arrival-order
        # implementation. The new cross-segment path can now safely sort
        # the bounded 2s inversion instead of quarantining a new upload.
        cand = group_routes(s3.objects, T)[0]
        s3.reports[route_key(cand)] = {
            "status": "quarantined", "reason": "historical_decode_or_order_invalid",
        }
        first = run(s3, "fake", T, reversed_clock)
        self.assertEqual(first["status"], "clock_diagnostic_saved")
        self.assertEqual(first["diagnostic"], "clock_order_audited")
        self.assertEqual(first["anonymousClockCounts"]["inversionsOverHalfSecond"], 1)
        self.assertEqual(s3.reports[route_key(cand)]["status"], "quarantined")
        self.assertEqual(s3.reports[clock_audit_key(cand)]["inversionsOverHalfSecond"], 1)
        self.assertNotIn("secret-", json.dumps(s3.reports))
        trial = run(s3, "fake", T, reversed_clock)
        self.assertEqual(trial["status"], "bounded_trial_saved")
        self.assertFalse(trial["releaseAuthorized"])
        self.assertEqual(s3.reports[route_key(cand)]["status"], "quarantined")
        self.assertEqual(s3.reports[bounded_trial_key(cand)]["status"],
                         "experimental_bounded_observation")
        self.assertNotIn("secret-", json.dumps(s3.reports))
        self.assertEqual(run(s3, "fake", T, reversed_clock)["status"], "no_new_eligible_routes")


class BoundedObservationTrialTests(unittest.TestCase):
    def test_stable_event_time_reordering_within_verified_segment(self):
        def reader(_):
            yield source_header(-900)
            yield car_state(10)
            yield car_state(11)
            yield car_state(10.25)
            yield car_state(12)
        counters = {}
        observed = list(source_pinned_bounded_messages(
            [Path("0/qlog.zst")], reader, counters))
        self.assertEqual([x.logMonoTime / 1e9 for x in observed],
                         [10, 10.25, 11, 12])
        self.assertEqual(counters["verifiedSegments"], 1)
        self.assertEqual(counters["arrivalInversionsOverHalfSecond"], 1)
        self.assertLessEqual(counters["maxBufferedEvents"], 10000)

    def test_rejects_late_outside_two_second_window(self):
        def reader(_):
            yield source_header()
            yield car_state(10)
            yield car_state(12.5)
            yield car_state(10)
        with self.assertRaises(OrderingTrialError):
            list(source_pinned_bounded_messages([Path("0/qlog.zst")], reader, {}))

    def test_rejects_even_small_cross_segment_clock_regression(self):
        def reader(path):
            yield source_header()
            yield car_state(10 if Path(path).parent.name == "0" else 9.9)
        with self.assertRaisesRegex(OrderingTrialError,
                                    "^cross-segment-clock-regression$"):
            list(source_pinned_bounded_messages(
                [Path("0/qlog.zst"), Path("1/qlog.zst")], reader, {}))

    def test_in_segment_bounded_inversion_still_succeeds_without_false_boundary(self):
        def reader(path):
            yield source_header()
            if Path(path).parent.name == "0":
                yield car_state(10)
                yield car_state(11)
                yield car_state(10.25)
            else:
                yield car_state(11.01)
                yield car_state(12)
        counts = {}
        ordered = list(source_pinned_bounded_messages(
            [Path("0/qlog.zst"), Path("1/qlog.zst")], reader, counts))
        self.assertEqual([m.logMonoTime / 1e9 for m in ordered],
                         [10, 10.25, 11, 11.01, 12])
        self.assertEqual(counts["verifiedSegments"], 2)

    def test_private_boundary_rejection_never_promotes_quarantine(self):
        s3 = FixtureS3([obj("SECRET_VEHICLE_AND_ROUTE", 0),
                        obj("SECRET_VEHICLE_AND_ROUTE", 1)])
        candidate = group_routes(s3.objects, T)[0]
        s3.reports[route_key(candidate)] = {"status": "quarantined"}
        s3.reports[clock_audit_key(candidate)] = {
            "status": "clock_order_audited", "inversionsOverHalfSecond": 1}
        def reader(path):
            yield source_header()
            yield car_state(11 if Path(path).parent.name == "0" else 10.99)
        outcome = run(s3, "private-synthetic", T, reader)
        self.assertEqual(outcome["status"], "bounded_trial_rejected")
        self.assertEqual(outcome["reason"], "segment_boundary_regression")
        self.assertEqual(s3.reports[bounded_trial_key(candidate)]["reason"],
                         "segment_boundary_regression")
        self.assertEqual(s3.reports[route_key(candidate)]["status"], "quarantined")
        self.assertNotIn(PREFIX + "latest.json", s3.reports)
        self.assertNotIn("SECRET_", json.dumps(s3.reports))

    def test_old_combined_regression_audit_is_private_and_immutable(self):
        s3 = FixtureS3([obj("SENSITIVE_DEVICE_ROUTE", 0),
                        obj("SENSITIVE_DEVICE_ROUTE", 1)])
        candidate = group_routes(s3.objects, T)[0]
        original = {"status": "trial_rejected", "reason": "event_clock_regression"}
        s3.reports[route_key(candidate)] = {"status": "quarantined"}
        s3.reports[clock_audit_key(candidate)] = {
            "status": "clock_order_audited", "inversionsOverHalfSecond": 1}
        s3.reports[bounded_trial_key(candidate)] = original.copy()
        def reader(path):
            yield source_header()
            yield car_state(12 if Path(path).parent.name == "0" else 11.99)
        result = run(s3, "private", T, reader)
        self.assertEqual(result["status"], "regression_origin_saved")
        self.assertEqual(result["reason"], "segment_boundary_regression")
        diagnostic = s3.reports[regression_origin_key(candidate)]
        self.assertEqual(diagnostic["status"], "diagnostic_only")
        self.assertFalse(diagnostic["releaseAuthorized"])
        self.assertEqual(s3.reports[bounded_trial_key(candidate)], original)
        self.assertEqual(s3.reports[route_key(candidate)]["status"], "quarantined")
        self.assertNotIn(PREFIX + "latest.json", s3.reports)
        self.assertNotIn("SENSITIVE_DEVICE_ROUTE", json.dumps(s3.reports))
        self.assertEqual(run(s3, "private", T, reader)["status"],
                         "no_new_eligible_routes")

    def test_origin_audit_does_not_echo_untrusted_decoder_errors(self):
        s3 = FixtureS3([obj("SENSITIVE_DEVICE_ROUTE", 0)])
        candidate = group_routes(s3.objects, T)[0]
        s3.reports[route_key(candidate)] = {"status": "quarantined"}
        s3.reports[bounded_trial_key(candidate)] = {
            "status": "trial_rejected", "reason": "event_clock_regression"}
        def reader(_):
            yield source_header()
            raise ValueError("SECRET_VIN_LOCATION_ERROR_SHOULD_NOT_BE_STORED")
        result = run(s3, "private", T, reader)
        self.assertEqual(result["reason"], "decode_or_metrics_invalid")
        self.assertNotIn("SECRET_VIN", json.dumps(s3.reports))
        self.assertNotIn(PREFIX + "latest.json", s3.reports)

    def test_rejects_source_mismatch_without_publishing_metrics(self):
        def reader(_):
            yield source_header(commit="unverified")
            yield car_state(10)
        with self.assertRaises(OrderingTrialError):
            list(source_pinned_bounded_messages([Path("0/qlog.zst")], reader, {}))


    def test_private_trial_rejection_categories_are_allowlisted(self):
        cases = {
            "late-event-beyond-window": "lateness_exceeds_window",
            "cross-segment-or-watermark-regression": "event_clock_regression",
            "cross-segment-clock-regression": "segment_boundary_regression",
            "emitted-watermark-regression": "emitted_order_regression",
            "missing-segment-source-header": "source_unverified",
            "recorded-source-not-verified": "source_unverified",
            "invalid-event-clock": "invalid_clock",
            "bounded-memory-ceiling": "bounded_memory_exceeded",
        }
        for code, category in cases.items():
            with self.subTest(code=code):
                self.assertEqual(safe_trial_rejection_reason(OrderingTrialError(code)),
                                 category)
        # An unexpected exception, even one raised by a decoder, must never
        # expose arbitrary text that might contain location or raw identifiers.
        secret = "SENSITIVE_ROUTE_OR_VIN_SHOULD_NEVER_LEAVE_PRIVATE_DECODER"
        self.assertEqual(safe_trial_rejection_reason(OrderingTrialError(secret)),
                         "bounded_order_or_source_invalid")
        self.assertEqual(safe_trial_rejection_reason(RuntimeError(secret)),
                         "decode_or_metrics_invalid")
        self.assertNotIn(secret, json.dumps([
            safe_trial_rejection_reason(OrderingTrialError(secret)),
            safe_trial_rejection_reason(RuntimeError(secret)),
        ]))

    def test_live_trial_failure_is_categorized_but_keeps_quarantine(self):
        s3 = FixtureS3([obj("SECRET_ORIGINAL_DEVICE_AND_ROUTE", 0)])
        candidate = group_routes(s3.objects, T)[0]
        s3.reports[route_key(candidate)] = {"status": "quarantined"}
        s3.reports[clock_audit_key(candidate)] = {
            "status": "clock_order_audited",
            "inversionsOverHalfSecond": 1,
        }
        def reader(_):
            yield source_header()
            yield car_state(10)
            yield car_state(13)
            yield car_state(10.1)  # >2s watermark lateness
        result = run(s3, "synthetic-bucket", T, reader)
        self.assertEqual(result["status"], "bounded_trial_rejected")
        self.assertEqual(result["reason"], "lateness_exceeds_window")
        self.assertEqual(s3.reports[bounded_trial_key(candidate)]["reason"],
                         "lateness_exceeds_window")
        self.assertEqual(s3.reports[route_key(candidate)]["status"], "quarantined")
        self.assertNotIn("SECRET_ORIGINAL_DEVICE_AND_ROUTE", json.dumps(s3.reports))
        self.assertNotIn("latest.json", json.dumps(s3.reports))


RAMPILOT = [commit for commit in KNOWN_BUILDS if commit != SCHEMA_COMMIT]
UNKNOWN = "0123456789abcdef0123456789abcdef01234567"


def active(time):
    return FakeMessage("carControl", time, {"latActive": True, "longActive": False})


def drive_on(*commits):
    """Reader for a drive whose segment N was recorded on commits[N] (the last one for all later segments)."""
    def read(path):
        segment = int(Path(path).parent.name)
        yield source_header(commit=commits[min(segment, len(commits) - 1)])
        yield car_state(10 + 10 * segment)
        yield active(11 + 10 * segment)
    return read


class KnownBuildTests(unittest.TestCase):
    def test_the_list_holds_exactly_the_installed_builds(self):
        self.assertEqual(
            {"1f7233cb983f3c13fdbba47a86f8fbc796ad9211", "8c0f838f3724bed2a161d0a9585658afe2837b63",
             "62b146e1e2b9bb223fdfb33ac2c098d18eea78db", "6e514bbb00b2f2a26e7fac0aeb480eed3ee3e797",
             "f445acc2c210334458ef502ce51853896ae22f56", "cce066c15afb5ed5ee65627c5dad19193e93e97b",
             "c4ef0cc35949b1ecde5c5864a71bb6c1a31a00ca", "ca3016336f136a90e83877ad98d05a9bdc9e25bd",
             "99fe323466b06f057089cbb824cd960d3d70c247", "48cb508a02174a7126f74e0874f848ccfd8853c7",
             "4fd26a0d210e934acc6f29d5cec4543aa30a8b2c", "59f3892f8c123ff8802d6dcf8021c9d079642085",
             "2346cfd65f828caf287fd917251b4058ddff7dfe"}, set(KNOWN_BUILDS))
        self.assertEqual(len(KNOWN_BUILDS), len(set(KNOWN_BUILDS.values())))

    def test_every_known_build_is_reviewed_and_named_in_its_report(self):
        for commit, name in KNOWN_BUILDS.items():
            with self.subTest(build=name):
                s3 = FixtureS3([obj("secret|00000454--abc", 0), obj("secret|00000454--abc", 1)])
                result = run(s3, "bucket", T, drive_on(commit))
                self.assertEqual("review_saved", result["status"])
                self.assertEqual(name, result["recordedBuild"])
                report = s3.reports[route_key(group_routes(s3.objects, T)[0])]
                self.assertEqual((commit, name), (report["recordedCommit"], report["recordedBuild"]))
                self.assertEqual(SCHEMA_COMMIT, report["schemaCommit"])
                self.assertEqual(2, report["sourceVerifiedSegments"])

    def test_unknown_build_is_rejected_under_its_own_reason(self):
        s3 = FixtureS3([obj("secret|00000454--abc", 0)])
        result = run(s3, "bucket", T, drive_on(UNKNOWN))
        self.assertEqual(("route_quarantined", "source_unverified", "recorded-source-not-verified", UNKNOWN),
                         (result["status"], result["reason"], result["sourceProblem"], result["rejectedCommit"]))
        saved = s3.reports[route_key(group_routes(s3.objects, T)[0])]
        self.assertEqual(("quarantined", "source_unverified", UNKNOWN),
                         (saved["status"], saved["reason"], saved["rejectedCommit"]))
        self.assertNotIn(PREFIX + "latest.json", s3.reports)

    def test_near_matches_of_a_known_build_are_rejected(self):
        known = RAMPILOT[0]
        for commit in (known[:9], known.upper(), known + "0", known + "-dirty", "", None, known.encode()):
            with self.subTest(commit=commit):
                s3 = FixtureS3([obj("secret|00000454--abc", 0)])
                self.assertEqual("source_unverified", run(s3, "bucket", T, drive_on(commit))["reason"])

    def test_text_that_is_not_a_commit_is_never_stored_or_printed(self):
        s3 = FixtureS3([obj("secret|00000454--abc", 0)])
        result = run(s3, "bucket", T, drive_on("PRIVATE_TEXT_IN_A_BROKEN_HEADER"))
        self.assertEqual("source_unverified", result["reason"])
        self.assertIsNone(result["rejectedCommit"])
        self.assertNotIn("PRIVATE_TEXT", json.dumps([result, s3.reports]))

    def test_a_drive_that_mixes_two_known_builds_is_rejected(self):
        s3 = FixtureS3([obj("secret|00000454--abc", n) for n in range(3)])
        result = run(s3, "bucket", T, drive_on(RAMPILOT[0], RAMPILOT[0], RAMPILOT[1]))
        self.assertEqual(("source_unverified", "mixed-recorded-source"), (result["reason"], result["sourceProblem"]))

    def test_a_segment_without_a_build_header_is_rejected_as_a_source_problem(self):
        def read(path):
            if Path(path).parent.name == "0":
                yield source_header(commit=RAMPILOT[0])
            yield car_state(10 + int(Path(path).parent.name))
        s3 = FixtureS3([obj("secret|00000454--abc", 0), obj("secret|00000454--abc", 1)])
        result = run(s3, "bucket", T, read)
        self.assertEqual(("source_unverified", "missing-source-header"), (result["reason"], result["sourceProblem"]))

    def test_the_other_checks_use_the_same_list(self):
        paths = [Path("0/qlog.zst"), Path("1/qlog.zst")]
        for commit in KNOWN_BUILDS:
            with self.subTest(commit=commit):
                counters = {}
                self.assertEqual(4, len(list(source_pinned_bounded_messages(paths, drive_on(commit), counters))))
                self.assertEqual(commit, counters["recordedCommit"])
                self.assertEqual(commit, audit_clock_order(paths, drive_on(commit))["recordedCommit"])
                self.assertEqual(4, len(list(pinned_qlog_messages(paths, drive_on(commit)))))
        for commits in ((UNKNOWN,), (RAMPILOT[0], RAMPILOT[1])):
            with self.subTest(commits=commits):
                with self.assertRaises(OrderingTrialError) as caught:
                    list(source_pinned_bounded_messages(paths, drive_on(*commits), {}))
                self.assertEqual("source_unverified", safe_trial_rejection_reason(caught.exception))
                with self.assertRaises(ClockAuditSourceError):
                    audit_clock_order(paths, drive_on(*commits))
                with self.assertRaises(SourcePinError):
                    list(pinned_qlog_messages(paths, drive_on(*commits)))


class BuildComparisonTests(unittest.TestCase):
    """latest.json is compared with the next drive only when both were recorded on the same build."""

    def review(self, latest, commit):
        s3 = FixtureS3([obj("secret|00000454--abc", 0)])
        s3.reports[PREFIX + "latest.json"] = {
            "routeHash": "another-drive", "routeUpdatedAt": (T - timedelta(days=1)).isoformat(),
            "metrics": {"cruiseOwnership": {"latActiveSamples": {"True": 5}},
                        "steering": {"steerSaturatedEventEpisodes": 3}}, **latest}
        result = run(s3, "bucket", T, drive_on(commit))
        self.assertEqual("review_saved", result["status"])
        self.assertEqual(commit, s3.reports[PREFIX + "latest.json"]["recordedCommit"])
        return result, s3.reports[route_key(group_routes(s3.objects, T)[0])]["comparison"]

    def test_same_build_is_compared(self):
        result, comparison = self.review({"recordedCommit": RAMPILOT[0]}, RAMPILOT[0])
        self.assertTrue(result["comparisonBaseline"])
        self.assertIn("steering.steerSaturatedEventEpisodes", comparison["metrics"])

    def test_another_build_is_not_compared(self):
        result, comparison = self.review({"recordedCommit": RAMPILOT[0]}, RAMPILOT[1])
        self.assertFalse(result["comparisonBaseline"])
        self.assertEqual(({}, "different_build"), (comparison["metrics"], comparison["baselineSkipped"]))

    def test_a_latest_report_from_before_builds_were_recorded_is_the_stock_build(self):
        self.assertTrue(self.review({"schemaCommit": SCHEMA_COMMIT}, SCHEMA_COMMIT)[0]["comparisonBaseline"])
        self.assertFalse(self.review({"schemaCommit": SCHEMA_COMMIT}, RAMPILOT[0])[0]["comparisonBaseline"])


class SecondReviewTests(unittest.TestCase):
    """Quarantines written while the job knew only the stock build are reviewed once more."""
    OLD = {"reportVersion": 1, "status": "quarantined", "reason": "decode_or_order_invalid",
           "schemaCommit": SCHEMA_COMMIT}

    def storage(self, *records):
        s3 = FixtureS3([obj(f"secret|{n:08x}--abc", segment, hours_ago=12 + n)
                        for n in range(len(records)) for segment in (0, 1)])
        candidates = group_routes(s3.objects, T)  # newest first, the order of records
        for candidate, record in zip(candidates, records):
            if record is not None:
                s3.reports[route_key(candidate)] = dict(record)
        return s3, candidates

    def test_old_quarantine_becomes_a_report_that_names_what_it_replaced(self):
        s3, (candidate,) = self.storage(self.OLD)
        result = run(s3, "bucket", T, drive_on(RAMPILOT[-1]))
        self.assertEqual(("review_saved", True), (result["status"], result["reviewedAgain"]))
        report = s3.reports[route_key(candidate)]
        self.assertNotIn("status", report)
        self.assertEqual({"reportVersion": 1, "reason": "decode_or_order_invalid"}, report["replacedQuarantine"])
        self.assertEqual("no_new_eligible_routes", run(s3, "bucket", T, drive_on(RAMPILOT[-1]))["status"])

    def test_new_upload_comes_first_then_the_oldest_quarantine(self):
        s3, (fresh, newer, older) = self.storage(None, self.OLD, self.OLD)
        reader = drive_on(RAMPILOT[-1])
        self.assertFalse(run(s3, "bucket", T, reader)["reviewedAgain"])
        self.assertIn("metrics", s3.reports[route_key(fresh)])
        run(s3, "bucket", T, reader)
        self.assertIn("metrics", s3.reports[route_key(older)])
        self.assertEqual("quarantined", s3.reports[route_key(newer)]["status"])
        run(s3, "bucket", T, reader)
        self.assertIn("metrics", s3.reports[route_key(newer)])

    def test_backlog_of_one_build_is_compared_drive_by_drive(self):
        s3, (newer, older) = self.storage(self.OLD, self.OLD)
        reader = drive_on(RAMPILOT[-1])
        self.assertFalse(run(s3, "bucket", T, reader)["comparisonBaseline"])
        self.assertTrue(run(s3, "bucket", T, reader)["comparisonBaseline"])

    def test_clock_audit_tells_a_build_rejection_from_a_real_clock_problem(self):
        for audit, again in (("source_unverified", True), ("clock_order_audited", False),
                             ("reader_or_clock_invalid", False)):
            with self.subTest(audit=audit):
                s3, (candidate,) = self.storage(self.OLD)
                s3.reports[clock_audit_key(candidate)] = {"status": audit, "auditVersion": 1}
                status = run(s3, "bucket", T, drive_on(RAMPILOT[-1]))["status"]
                self.assertEqual("review_saved" if again else "no_new_eligible_routes", status)

    def test_a_drive_that_fails_again_is_not_retried_forever(self):
        def broken(_):
            yield source_header(commit=RAMPILOT[0])
            raise ValueError("decoder")

        def late_then_unknown(path):  # an order problem first, an unknown build behind it
            if Path(path).parent.name == "0":
                yield source_header(commit=RAMPILOT[0])
                yield car_state(20)
                yield car_state(10)
            yield source_header(commit=UNKNOWN)
        for reader, reason in ((broken, "decode_or_order_invalid"), (drive_on(UNKNOWN), "source_unverified"),
                               (drive_on(RAMPILOT[0], RAMPILOT[1]), "source_unverified"),
                               (late_then_unknown, "decode_or_order_invalid")):
            for audit in (None, {"status": "source_unverified", "auditVersion": 1}):
                with self.subTest(reason=reason, audit=audit):
                    s3, (candidate,) = self.storage(self.OLD)
                    if audit:
                        s3.reports[clock_audit_key(candidate)] = audit
                    results = [run(s3, "bucket", T, reader) for _ in range(4)]
                    self.assertEqual((1, reason), (sum(r["status"] == "route_quarantined" for r in results),
                                                   s3.reports[route_key(candidate)]["reason"]))
                    self.assertEqual("no_new_eligible_routes", results[-1]["status"])
                    # an audit that stopped at the old build check is done again, so it is about the clock
                    self.assertEqual(2, s3.reports[clock_audit_key(candidate)]["auditVersion"])

    def test_an_unknown_build_is_reviewed_once_it_joins_the_list(self):
        s3, (candidate,) = self.storage(None)
        reader = drive_on(UNKNOWN)
        self.assertEqual("route_quarantined", run(s3, "bucket", T, reader)["status"])
        self.assertEqual("clock_diagnostic_saved", run(s3, "bucket", T, reader)["status"])
        self.assertEqual("no_new_eligible_routes", run(s3, "bucket", T, reader)["status"])
        with mock.patch.dict(KNOWN_BUILDS, {UNKNOWN: "next-build"}):
            result = run(s3, "bucket", T, reader)
        self.assertEqual(("review_saved", "next-build"), (result["status"], result["recordedBuild"]))
        self.assertEqual("source_unverified", s3.reports[route_key(candidate)]["replacedQuarantine"]["reason"])


def lane(time, state):
    return FakeMessage("drivingModelData", time, {"meta": {"laneChangeState": state, "laneChangeDirection": "left"}})


def steering(time, rate=1.0):
    return FakeMessage("carState", time, {"vEgo": 20.0, "aEgo": 0.0, "steeringRateDeg": rate,
                                          "cruiseState": {"enabled": True}})


class LongAndIncompleteDriveTests(unittest.TestCase):
    """Drives over 96 minutes, and drives whose missing minutes never came, are reviewed and say what is missing."""

    def drive(self, segments, hours_ago=30):
        return [obj("secret|0000041c--abc", n, hours_ago=hours_ago) for n in segments]

    def review(self, segments, reader=None, latest=None):
        s3 = FixtureS3(self.drive(segments))
        if latest is not None:
            s3.reports[PREFIX + "latest.json"] = latest
        def minute_by_minute(path):
            n = int(Path(path).parent.name)
            yield source_header()
            for step in range(60):
                yield steering(1000 + 60 * n + step)
            yield active(1059.5 + 60 * n)
        result = run(s3, "bucket", T, reader or minute_by_minute)
        self.assertEqual("review_saved", result["status"])
        return result, s3.reports[route_key(group_routes(s3.objects, T)[0])], s3

    def test_a_drive_of_hours_is_reviewed_up_to_the_limit(self):
        self.assertGreaterEqual(MAX_SEGMENTS, 332)  # the longest drive so far
        self.assertEqual(1, len(group_routes(self.drive(range(MAX_SEGMENTS)), T)))
        self.assertEqual([], group_routes(self.drive(range(MAX_SEGMENTS + 1)), T))
        result, report, s3 = self.review(range(200))
        self.assertEqual((200, 0), (report["sourceVerifiedSegments"], result["missingSegments"]))
        self.assertIn(PREFIX + "latest.json", s3.reports)

    def test_missing_minutes_get_a_day_to_arrive(self):
        for segments in ((0, 2), (12, 13), (5,)):
            with self.subTest(segments=segments):
                self.assertEqual([], group_routes(self.drive(segments, hours_ago=23), T))
                self.assertEqual(1, len(group_routes(self.drive(segments, hours_ago=25), T)))
        # the newest upload counts: one fresh part keeps the whole drive waiting
        self.assertEqual([], group_routes(self.drive((0, 2)) + [obj("secret|0000041c--abc", 3, hours_ago=2)], T))
        self.assertEqual(1, len(group_routes(self.drive((0, 1), hours_ago=1), T)))  # nothing missing: no day's wait

    def test_the_parts_that_arrive_later_make_it_a_new_drive_to_review(self):
        with_hole, full = group_routes(self.drive((0, 2)), T)[0], group_routes(self.drive((0, 1, 2)), T)[0]
        self.assertNotEqual(route_key(with_hole), route_key(full))

    def test_the_report_names_what_is_missing_and_counts_only_recorded_time(self):
        result, report, _ = self.review((3, 4, 7, 9))
        self.assertEqual([[0, 2], [5, 6], [8, 8]], report["missingSegments"])
        self.assertEqual(6, result["missingSegments"])
        self.assertTrue(report["completeness"].startswith("incomplete"))
        self.assertEqual(419.5, report["metrics"]["durationSeconds"])
        self.assertAlmostEqual(4 * 59.5 + 0.5, report["metrics"]["recordedSeconds"], delta=0.2)

    def test_a_full_drive_names_nothing_missing(self):
        _, report, _ = self.review((0, 1, 2))
        self.assertEqual([], report["missingSegments"])
        self.assertTrue(report["completeness"].startswith("contiguous-from-zero"))
        self.assertEqual(report["metrics"]["durationSeconds"], report["metrics"]["recordedSeconds"])

    def test_an_incomplete_drive_is_neither_compared_nor_a_baseline(self):
        latest = {"routeHash": "another-drive", "routeUpdatedAt": (T - timedelta(days=3)).isoformat(),
                  "recordedCommit": SCHEMA_COMMIT,
                  "metrics": {"cruiseOwnership": {"latActiveSamples": {"True": 5}},
                              "steering": {"steerSaturatedEventEpisodes": 3}}}
        result, report, s3 = self.review((0, 2), latest=latest)
        self.assertEqual((False, False), (result["comparisonBaseline"], result["becameLatest"]))
        self.assertEqual("incomplete_drive", report["comparison"]["baselineSkipped"])
        self.assertEqual(latest, s3.reports[PREFIX + "latest.json"])
        self.assertTrue(self.review((0, 1), latest=latest)[0]["comparisonBaseline"])

    def test_a_lane_change_cut_by_missing_minutes_is_not_measured(self):
        def lane_changes(*events):
            review = RouteMetrics()
            for time, state in events:
                review.ingest("carState", time - 0.01, {"steeringRateDeg": 2.0})
                review.ingest("drivingModelData", time, {"meta": {"laneChangeState": state}})
                review.ingest("carState", time + 0.01, {"steeringRateDeg": 2.0})
            return review.report()["laneChange"]
        starting, off = "laneChangeStarting", "off"
        whole = ((100, off), (101, starting), (104, off))
        self.assertEqual((1, 3.0), tuple(lane_changes(*whole)[k] for k in
                                         ("completeStartingWindows", "medianStartingSeconds")))
        # begun before the hole, or already under way after it: start or end unknown
        self.assertEqual(0, lane_changes((100, off), (101, starting), (120, starting), (121, off))["completeStartingWindows"])
        self.assertEqual(0, lane_changes((100, off), (101, starting), (120, off))["completeStartingWindows"])
        # the next whole one after the hole counts
        self.assertEqual(1, lane_changes((100, off), (101, starting), (120, starting), (121, off), (122, starting),
                                         (125, off))["completeStartingWindows"])

    def test_a_recording_that_begins_inside_a_lane_change_does_not_measure_it(self):
        def reader(path):
            yield source_header()
            for time, state in ((10, "laneChangeStarting"), (11, "off"), (12, "laneChangeStarting"), (15, "off")):
                yield steering(time - 0.01)
                yield lane(time, state)
                yield steering(time + 0.01)
        _, report, _ = self.review((12,), reader)
        self.assertEqual((1, 3.0), (report["metrics"]["laneChange"]["completeStartingWindows"],
                                    report["metrics"]["laneChange"]["medianStartingSeconds"]))



class FakePhone:
    """Keeps what would have been sent; `works` False is a phone channel that is down."""
    def __init__(self, works=True):
        self.works, self.sent = works, []

    def send(self, title, message):
        if self.works:
            self.sent.append((title, message))
        return self.works

    def told_recently(self, title):
        return any(sent == title for sent, _ in self.sent)


class FailureAlertTests(unittest.TestCase):
    SECRET = "secret|00000454--abc"

    def setUp(self):
        self.s3, self.phone, self.waits = FixtureS3([]), FakePhone(), []

    def one_run(self, reader=None, s3=None):
        def load_reader():
            if isinstance(reader, Exception):
                raise reader
            return reader or drive_on(RAMPILOT[-1])
        with mock.patch("builtins.print") as printed:
            try:
                return auto_review_job.review(s3 or self.s3, "bucket", T, load_reader, self.phone, sleep=self.waits.append)
            finally:
                self.printed = " ".join(str(call.args[0]) for call in printed.call_args_list)

    def crash(self, times):
        for _ in range(times):
            with self.assertRaises(MemoryError):
                self.one_run(MemoryError())

    def test_a_rejected_drive_is_told_once_with_its_build(self):
        self.s3.objects = [obj(self.SECRET, n) for n in range(40)]
        self.assertEqual("route_quarantined", self.one_run(drive_on(UNKNOWN))["status"])
        self.assertEqual(1, len(self.phone.sent))
        title, message = self.phone.sent[0]
        self.assertEqual("Drive not reviewed", title)
        self.assertIn("about 40 min", message)
        self.assertIn(UNKNOWN[:7], message)
        for _ in range(3):
            self.one_run(drive_on(UNKNOWN))
        self.assertEqual(1, len(self.phone.sent))

    def test_every_reason_for_a_rejection_has_its_own_words(self):
        def no_header(path):
            yield car_state(10)
        def unreadable(path):
            raise ValueError("PRIVATE_DECODER_TEXT")
        seen = set()
        for reader in (drive_on(UNKNOWN), drive_on("PRIVATE_TEXT_IN_A_BROKEN_HEADER"), drive_on(RAMPILOT[0], RAMPILOT[1]),
                       no_header, unreadable):
            self.setUp()
            self.s3.objects = [obj(self.SECRET, 0), obj(self.SECRET, 1)]
            self.assertEqual("route_quarantined", self.one_run(reader)["status"])
            (_, message), = self.phone.sent
            seen.add(message)
            for private in ("secret", "00000454", "PRIVATE", "http", "None", UNKNOWN):
                self.assertNotIn(private, message)
            drive = group_routes(self.s3.objects, T)[0]
            self.assertNotIn(drive["hash"], message + self.printed)
            self.assertNotIn(drive["fingerprint"], message + self.printed)
        self.assertEqual(5, len(seen))
        # only a named build can be added to the list, so only then is a later review promised
        self.assertEqual(1, sum("once the build is added" in message for message in seen))

    def test_more_uploads_of_a_told_drive_are_not_told_again_but_another_drive_is(self):
        self.s3.objects = [obj(self.SECRET, 0)]
        self.one_run(drive_on(UNKNOWN))
        self.s3.objects = [obj(self.SECRET, 0), obj(self.SECRET, 1)]
        self.assertEqual("route_quarantined", self.one_run(drive_on(UNKNOWN))["status"])
        self.assertEqual(1, len(self.phone.sent))
        self.s3.objects = [obj("secret|00000455--abd", 0)]
        self.one_run(drive_on(UNKNOWN))
        self.assertEqual(2, len(self.phone.sent))

    def test_good_drives_and_idle_runs_are_silent(self):
        self.s3.objects = [obj(self.SECRET, 0)]
        self.assertEqual("review_saved", self.one_run()["status"])
        self.assertEqual("no_new_eligible_routes", self.one_run()["status"])
        self.assertEqual([], self.phone.sent)

    def test_an_alert_the_phone_channel_refused_is_sent_by_a_later_run(self):
        self.s3.objects = [obj(self.SECRET, 0)]
        self.phone.works = False
        self.assertEqual("route_quarantined", self.one_run(drive_on(UNKNOWN))["status"])
        self.one_run()
        self.phone.works = True
        self.one_run()
        self.one_run()
        self.assertEqual(["Drive not reviewed"], [title for title, _ in self.phone.sent])

    def test_three_unfinished_runs_in_a_row_are_told_once(self):
        self.crash(3)
        self.assertEqual([], self.phone.sent)
        self.crash(5)
        self.assertEqual(["Drive reviewer keeps failing"], [title for title, _ in self.phone.sent])

    def test_a_run_that_finishes_starts_the_count_again_without_a_message(self):
        self.crash(2)
        self.one_run()
        self.crash(3)
        self.assertEqual([], self.phone.sent)
        self.crash(1)
        self.one_run()
        self.crash(4)
        self.assertEqual(2, len(self.phone.sent))

    def test_a_failing_run_still_fails_and_a_refused_failure_alert_is_tried_again(self):
        self.phone.works = False
        self.crash(5)
        self.phone.works = True
        self.crash(2)
        self.assertEqual(1, len(self.phone.sent))

    def test_a_run_killed_without_an_exception_counts(self):
        class Killed(BaseException):
            """Stands for the container being stopped, for example out of memory: nothing after it runs."""
        def killed(path):
            raise Killed()
        self.s3.objects = [obj(self.SECRET, 0)]
        for _ in range(4):
            with self.assertRaises(Killed):
                self.one_run(killed)
        self.assertEqual(["Drive reviewer keeps failing"], [title for title, _ in self.phone.sent])

    def test_storage_out_of_reach_is_told_after_ten_minutes_and_not_by_every_run(self):
        class NoStorage(FixtureS3):
            def get_object(self, **_):
                raise StorageError("AccessDenied")
        for _ in range(3):
            with self.assertRaises(StorageError):
                self.one_run(s3=NoStorage([]))
        self.assertEqual(["Drive reviewer has no storage"], [title for title, _ in self.phone.sent])
        self.assertEqual([300, 300] * 3, self.waits)

    def test_storage_that_only_refuses_writes_is_out_of_reach_too(self):
        class ReadOnly(FixtureS3):
            def put_object(self, **_):
                raise StorageError("AccessDenied")
        with self.assertRaises(StorageError):
            self.one_run(s3=ReadOnly([]))
        self.assertEqual(1, len(self.phone.sent))

    def test_storage_that_comes_back_within_the_wait_is_silent(self):
        class Back(FixtureS3):
            failures = 2
            def get_object(self, **kw):
                if self.failures:
                    self.failures -= 1
                    raise StorageError("AccessDenied")
                return super().get_object(**kw)
        self.assertEqual("no_new_eligible_routes", self.one_run(s3=Back([]))["status"])
        self.assertEqual(([], [300, 300]), (self.phone.sent, self.waits))

    def test_missing_storage_settings_are_told(self):
        with mock.patch.dict("os.environ", {"NTFY_TOPIC": "x"}, clear=True), \
                mock.patch.object(auto_review_job, "Phone", lambda topic: self.phone), \
                mock.patch("builtins.print"), self.assertRaisesRegex(RuntimeError, "Missing storage configuration"):
            auto_review_job.main()
        self.assertEqual(["Drive reviewer has no storage"], [title for title, _ in self.phone.sent])

    def test_a_damaged_alert_record_does_not_stop_the_reviews(self):
        self.s3.objects = [obj(self.SECRET, 0)]
        for damaged in ([], "text", {"unfinishedRuns": "3", "pending": [1, {"title": "a"}], "rejectedTold": 7}, None):
            self.s3.reports = {STATE_KEY: damaged}
            self.assertEqual("review_saved", self.one_run()["status"])
        class NotJson(FixtureS3):
            def get_object(self, *, Key, **kw):
                if Key == STATE_KEY and Key not in self.reports:
                    return {"Body": SimpleNamespace(read=lambda: b"{cut off")}
                return super().get_object(Key=Key, **kw)
        self.assertEqual("review_saved", self.one_run(s3=NotJson(self.s3.objects))["status"])
        self.assertEqual(([], []), (self.phone.sent, self.waits))


class PhoneTests(unittest.TestCase):
    TOPIC = "synthetic-topic"

    def phone(self, answer, topic=TOPIC):
        self.requests = []
        def fetch(request):
            self.requests.append(request)
            if isinstance(answer, Exception):
                raise answer
            return answer
        return Phone(topic, fetch=fetch)

    def printed(self, call):
        with mock.patch("builtins.print") as printed:
            result = call()
        return result, " ".join(str(c.args[0]) for c in printed.call_args_list)

    def test_it_sends_the_title_and_the_text_and_never_prints_the_topic(self):
        phone = self.phone(b"{}")
        sent, log = self.printed(lambda: phone.send("Title", "Text"))
        self.assertTrue(sent)
        self.assertEqual("https://ntfy.sh", self.requests[0].full_url)
        self.assertEqual({"topic": self.TOPIC, "title": "Title", "message": "Text"}, json.loads(self.requests[0].data))
        self.assertIn('"sent":true', log)
        self.assertNotIn(self.TOPIC, log)

    def test_a_failure_to_send_is_reported_back_and_never_raised(self):
        phone = self.phone(OSError("https://ntfy.sh/" + self.TOPIC))
        sent, log = self.printed(lambda: phone.send("Title", "Text"))
        self.assertFalse(sent)
        self.assertIn('"sent":false', log)
        self.assertNotIn(self.TOPIC, log)
        self.assertFalse(phone.told_recently("Title"))

    def test_without_a_topic_nothing_is_sent(self):
        phone = self.phone(b"{}", topic=None)
        self.assertFalse(self.printed(lambda: phone.send("Title", "Text"))[0])
        self.assertFalse(phone.told_recently("Title"))
        self.assertEqual([], self.requests)

    def test_it_finds_its_own_earlier_message(self):
        lines = b'{"event":"message","title":"Other"}\n{"event":"message","title":"Title"}\n'
        self.assertTrue(self.phone(lines).told_recently("Title"))
        self.assertIn("poll=1&since=12h", self.requests[0].full_url)
        self.assertFalse(self.phone(lines).told_recently("Titl"))
        self.assertFalse(self.phone(b"not json").told_recently("Title"))


if __name__ == "__main__":
    unittest.main()
