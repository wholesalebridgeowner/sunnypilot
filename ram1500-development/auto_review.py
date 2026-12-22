#!/usr/bin/env python3
"""Incremental, read-only route metrics for the recorded Comma 3 build.

No CAN writes, settings writes, device SSH or upload instructions. The caller
must decode logs with the exact installed-build Cap'n Proto schema.
"""
from collections import Counter
import math
import re

# The build whose Cap'n Proto schema decodes every log.
SCHEMA_COMMIT = "1f7233cb983f3c13fdbba47a86f8fbc796ad9211"

# Every build installed on the Comma whose drives are reviewed: recorded commit -> name in the reports. A drive on any
# other build is quarantined as source_unverified, and is reviewed once its commit is added here. Before adding one,
# check that cereal/log.capnp, cereal/legacy.capnp and car.capnp are identical to SCHEMA_COMMIT's and that
# cereal/custom.capnp only adds lines (true for all of these); otherwise its logs need their own schema.
KNOWN_BUILDS = {
    SCHEMA_COMMIT: "stock-0.10.1",
    "8c0f838f3724bed2a161d0a9585658afe2837b63": "rampilot-8c0f838",  # lane change: releases the steer back faster
    "62b146e1e2b9bb223fdfb33ac2c098d18eea78db": "rampilot-62b146e",  # lane change: waits at the entry of a curve
    "6e514bbb00b2f2a26e7fac0aeb480eed3ee3e797": "rampilot-6e514bb",  # learned torque factor in curves
    "f445acc2c210334458ef502ce51853896ae22f56": "rampilot-f445acc",  # gas and brake support added, switched off
    "cce066c15afb5ed5ee65627c5dad19193e93e97b": "rampilot-cce066c",  # gas and brake fallback fixes
    "c4ef0cc35949b1ecde5c5864a71bb6c1a31a00ca": "rampilot-c4ef0cc",  # learned torque factor taken out
    "ca3016336f136a90e83877ad98d05a9bdc9e25bd": "rampilot-ca30163",  # more torque in real bends only
    "99fe323466b06f057089cbb824cd960d3d70c247": "rampilot-99fe323",  # steering gives way to the driver's hands
    "48cb508a02174a7126f74e0874f848ccfd8853c7": "rampilot-48cb508",  # softer push back on small errors, lane-change push limit
    "4fd26a0d210e934acc6f29d5cec4543aa30a8b2c": "rampilot-4fd26a0",  # quick part of the turn from the motion sensor, push back matched to the truck
    "59f3892f8c123ff8802d6dcf8021c9d079642085": "rampilot-59f3892",  # soft push back at 70 % instead of half on small errors
    "2346cfd65f828caf287fd917251b4058ddff7dfe": "rampilot-2346cfd",  # soft push back at 80 % from 45 to 55 mph, 70 % from 65 mph
}

def source_problem(commit, drive_commit):
    """What is wrong with the commit in a segment's header, as a fixed token, or None when it can be used.

    drive_commit is the commit of the drive's earlier headers (None at the first one).
    """
    if type(commit) is not str or commit not in KNOWN_BUILDS:
        return "recorded-source-not-verified"
    if drive_commit is not None and commit != drive_commit:
        return "mixed-recorded-source"
    return None

def commit_or_none(value):
    """A full commit hash as it is; anything else a broken header may hold must not reach a report or the console."""
    return value if type(value) is str and re.fullmatch(r"[0-9a-f]{40}", value) else None

def get(o, *names):
    for name in names:
        try:
            o = o[name] if isinstance(o, dict) else getattr(o, name)
        except (AttributeError, KeyError, TypeError, ValueError):
            return None
    return o

def number(value):
    return (isinstance(value, (float, int)) and not isinstance(value, bool)
            and math.isfinite(value))

def percentile(values, frac):
    if not values:
        return None
    values = sorted(values)
    i = (len(values) - 1) * frac
    lower = int(i)
    upper = min(lower + 1, len(values) - 1)
    if lower == upper:
        return round(values[lower], 4)
    return round(values[lower] * (upper - i) + values[upper] * (i - lower), 4)

# Longer than any pause between two messages of one recording, shorter than one missing segment (60 s).
HOLE_SECONDS = 5.0

class RouteMetrics:
    def __init__(self, starts_mid_drive=False):
        self.counts = Counter()
        self.events = Counter()
        self.event_episodes = Counter()
        self.last_onroad_events = set()
        self.long = Counter()
        self.lat = Counter()
        self.car_params = {}
        self.first = None
        self.last = None
        self.last_car = None
        self.last_accel = None
        self.active_lane = None
        # False until a state other than "starting" is seen: a lane change under way there has an unknown start.
        self.lane_start_visible = not starts_mid_drive
        self.hole_seconds = 0.0
        self.lanes = []
        self.headway = []
        self.jerk = []
        self.lateral_rates = []
        self.steering_saturated_samples = 0
        self.steering_activity_samples = 0

    def ingest(self, kind, t, data):
        """Process one message in log-monotonic order, including boundaries."""
        if not number(t):
            return
        if self.last is not None and t < self.last - 0.5:
            raise ValueError("non-monotonic route: inspect route ordering/schema")
        if self.last is not None and t - self.last > HOLE_SECONDS:
            self.hole_seconds += t - self.last
            self.active_lane = None
            self.lane_start_visible = False
        self.first = t if self.first is None else min(self.first, t)
        self.last = t if self.last is None else max(self.last, t)
        self.counts[kind] += 1
        if kind == "carState":
            self.last_car = {"t": t,
                 "speed": get(data, "vEgo"),
                 "accel": get(data, "aEgo"),
                 "cruise": get(data, "cruiseState", "enabled"),
                 "gas": get(data, "gasPressed"),
                 "brake": get(data, "brakePressed")}
            a = self.last_car["accel"]
            if number(a):
                if self.last_accel is not None:
                    delta = t - self.last_accel[0]
                    if 0.03 <= delta <= 0.3:
                        j = (a - self.last_accel[1]) / delta
                        if number(j):
                            self.jerk.append(abs(j))
                self.last_accel = (t, a)
            rate = get(data, "steeringRateDeg")
            if number(rate):
                self.lateral_rates.append(abs(rate))
                if self.active_lane is not None:
                    self.active_lane["peakSteeringRate"] = max(
                        self.active_lane["peakSteeringRate"], abs(rate))
                    self.active_lane["steeringSamples"] += 1
        elif kind == "carControl":
            self.long[str(get(data, "longActive"))] += 1
            self.lat[str(get(data, "latActive"))] += 1
        elif kind == "carParams":
            self.car_params["openpilotLongitudinalControl"] = get(data, "openpilotLongitudinalControl")
            self.car_params["pcmCruise"] = get(data, "pcmCruise")
        elif kind == "radarState":
            lead = get(data, "leadOne")
            car = self.last_car
            d = get(lead, "dRel")
            if (get(lead, "status") is True and car is not None
                    and 0 <= t - car["t"] <= .35
                    and number(d) and d > 0
                    and number(car["speed"]) and car["speed"] > 2
                    and car["cruise"] is True
                    and car["gas"] is not True and car["brake"] is not True):
                gap = d / car["speed"]
                if number(gap) and 0 <= gap <= 20:
                    self.headway.append(gap)
        elif kind == "drivingModelData":
            state = str(get(data, "meta", "laneChangeState"))
            direction = str(get(data, "meta", "laneChangeDirection"))
            if state == "laneChangeStarting":
                if self.active_lane is None and self.lane_start_visible:
                    self.active_lane = {"start": t, "direction": direction,
                                        "peakSteeringRate": 0.0, "steeringSamples": 0}
            else:
                self.lane_start_visible = True
                if self.active_lane is not None:
                    duration = t - self.active_lane["start"]
                    if 0 < duration <= 30 and self.active_lane["steeringSamples"]:
                        self.lanes.append({"duration": duration,
                                           "direction": self.active_lane["direction"],
                                           "peakSteeringRate": self.active_lane["peakSteeringRate"]})
                    self.active_lane = None
        elif kind == "onroadEvents":
            events = get(data, "onroadEvents") or data
            if isinstance(events, (str, bytes)):
                events = [events]
            observed = set()
            for e in events:
                name = str(e if isinstance(e, str) else get(e, "name"))
                if name == "None":
                    continue
                observed.add(name)
            for name in observed:
                self.events[name] += 1
                if name not in self.last_onroad_events:
                    self.event_episodes[name] += 1
            # A published empty event set is necessary to establish clearance.
            # An approximately 1 Hz heartbeat is not a new alert episode.
            self.last_onroad_events = observed
        elif kind == "controlsState":
            lateral = get(data, "lateralControlState")
            try:
                which = lateral.which()
                state = getattr(lateral, which)
            except (AttributeError, TypeError, ValueError):
                state = None
            if get(state, "saturated") is True:
                self.steering_saturated_samples += 1
            if get(state, "active") is True:
                self.steering_activity_samples += 1

    def report(self):
        durations = [a["duration"] for a in self.lanes]
        lane_rates = [a["peakSteeringRate"] for a in self.lanes]
        return {
            "schemaCommit": SCHEMA_COMMIT,
            "durationSeconds": round(self.last - self.first, 1) if self.first is not None else None,
            "recordedSeconds": (round(self.last - self.first - self.hole_seconds, 1)
                                if self.first is not None else None),
            "messageCounts": dict(self.counts),
            "coverage": {
                "carStateSamples": self.counts["carState"],
                "controlsStateSamples": self.counts["controlsState"],
                "radarStateSamples": self.counts["radarState"],
                "laneModelSamples": self.counts["drivingModelData"],
            },
            "cruiseOwnership": {
                "carParams": self.car_params,
                "longActiveSamples": dict(self.long),
                "latActiveSamples": dict(self.lat),
                "caution": "Factory ACC may control braking/throttle; model plan does not prove actuation",
            },
            "laneChange": {
                "completeStartingWindows": len(durations),
                "medianStartingSeconds": percentile(durations, .5),
                "p90StartingSeconds": percentile(durations, .9),
                "p90PeakSteeringRateDegPerSecond": percentile(lane_rates, .9),
            },
            "leadHeadway": {
                "eligibleCruiseSamples": len(self.headway),
                "medianSeconds": percentile(self.headway, .5),
                "p10Seconds": percentile(self.headway, .1),
                "p90Seconds": percentile(self.headway, .9),
                "caution": "May be model-derived lead, not factory ACC gap target",
            },
            "comfort": {
                "observedAccelerationJerkSamples": len(self.jerk),
                "p90AbsJerkMps3": percentile(self.jerk, .9),
                "caution": "Unfiltered acceleration differencing is noisy; trend-only",
            },
            "steering": {
                "lateralSaturationStateSamples": self.steering_saturated_samples,
                "lateralActiveSamples": self.steering_activity_samples,
                "p90AbsSteeringRateDegPerSecond": percentile(self.lateral_rates, .9),
                "steerSaturatedEventEpisodes": self.event_episodes["steerSaturated"],
            },
            "eventEpisodes": dict(self.event_episodes),
            "limitations": [
                "Counts of samples are not independent failure episodes",
                "Drive routes, speed, weather and traffic must be matched before causal conclusions",
                "A trend report is not controller-release evidence",
                "Q-logs are sampled and do not resolve R-log lane timing, peak steering rates or actuator ownership",
                "Alert episode counts are observed absent-to-present transitions; missing event messages leave continuity unverified",
            ],
        }

def summarize_log_messages(messages, starts_mid_drive=False):
    acc = RouteMetrics(starts_mid_drive)
    for msg in messages:
        kind = str(msg.which())
        data = getattr(msg, kind)
        acc.ingest(kind, int(msg.logMonoTime) / 1e9,
                   list(data) if kind == "onroadEvents" else data)
    return acc.report()

def compare(current, previous):
    """Conservative observational comparison, not an auto-tuner."""
    if not previous:
        return {"baselineAvailable": False, "metrics": {}}
    specs = [
        ("laneChange", "medianStartingSeconds"),
        ("laneChange", "p90PeakSteeringRateDegPerSecond"),
        ("leadHeadway", "medianSeconds"),
        ("comfort", "p90AbsJerkMps3"),
        ("steering", "steerSaturatedEventEpisodes"),
    ]
    result = {}
    for section, name in specs:
        a, b = current.get(section, {}).get(name), previous.get(section, {}).get(name)
        if number(a) and number(b):
            result[f"{section}.{name}"] = {
                "previous": b, "current": a, "delta": round(a - b, 4),
            }
    return {"baselineAvailable": True, "metrics": result,
            "interpretation": "Observational route-to-route comparison; do not infer improvement without matched conditions and validation."}
