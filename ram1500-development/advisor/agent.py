#!/usr/bin/env python3
"""Drive Advisor agent on the Comma.

Listens to existing sunnypilot messages (never publishes, never sends CAN) and
measures: on every drive it sends the settings in force, one summary per
minute, one record per event and a drive-end record. A separate receiver
handles signed, owner-initiated setting requests while parked or switched off.
The advisor's automatic suggestion path remains locked (applier.py).

The agent only builds batches from its sockets: the newest message of each
stream since the previous tick. Everything after the batch happens in the
per-drive Pipeline (pipeline.py), which the replay tool uses too. The one
exception: the carState messages a tick skips are read for their button events
only, because a button press is in a single carState message (samples.SKIPPED_BUTTONS).

A drive, in order:

    drive_start    at once: settings snapshot and the learner's persisted delay
    (30 s wait, so that sunnypilot's own programs get their listener slots first)
    slot check, eight new sockets, the delay probe, then drive_ready
    summary, brake, lane_change, limit_event    from the pipeline, as they come
    settings_change    when a watched setting differs from the last snapshot sent
    listening_disabled when the slots were full, or the agent used too much CPU or memory
    drive_end      after the last, partial window

Nothing crosses drives: every drive gets its own Pipeline, its own sockets,
its own slot check and its own listening state. All device imports are inside
main(), so Agent is testable off the Comma with fakes.
"""
from __future__ import annotations

import os
import time
import uuid
from pathlib import Path

import applier as apply_lock
from applier import Applier, VehicleState
from dash_relay import DashboardRelay, MAX_AGE_NS as DASH_STREAMS
from delay_probe import UNKNOWN, DelayProbe
from device_params import (DeviceParams, base_actuator_delay_s, blind_spot_enabled, cache_delay_s, nnlc_match,
                           persisted_live_delay)
from journal import Journal, NonceLedger
from measure_delay import delay_record, trusted_delay_s
from messages import drive_end_data, drive_ready_data, drive_start_data, envelope, fit
from owner_apply import OwnerApplier
from owner_receiver import OwnerReceiver
import parking_live
from pipeline import STREAMS, Pipeline, PipelineConfig
from samples import SKIPPED_BUTTONS, event_payload, get, observed_buttons
from settings_snapshot import changed_keys, nnlc_model_token, read_settings, reread_watched
from uplink import Uplink

AGENT_VERSION = "2.0"
TICK_S = 0.1                  # sleep between two ticks
ERROR_BACKOFF_S = 1.0         # extra sleep after a tick that raised
SUBSCRIBE_DELAY_S = 30.0      # let sunnypilot's own programs subscribe first
STATE_FRESH_S = 1.0           # carState/carControl older than this = unknown
APPLY_RETRY_S = 1.0
HEALTH_WINDOW_S = 10.0        # the agent reads its own CPU time and memory this often
CPU_LIMIT_PCT = 15.0          # of one core, for two readings in a row
RSS_LIMIT_MB = 150.0
PROBE_NOT_AVAILABLE = {"result": UNKNOWN, "helperSha": None, "probeMs": 0}
# The device type, read as the build itself reads it (system/hardware/tici/hardware.py get_device_type): "tici" is
# the comma three, "tizi" the comma 3X, "mici" the comma four.
DEVICE_MODEL = Path("/sys/firmware/devicetree/base/model")
# Owner-signed setting requests (owner_receiver.py) are fetched and applied only on these devices. The request
# domains (owner_settings.py) are pinned to the settings of the comma three's build (sunnypilot 0.10.1, 1f7233cb).
# The comma four runs sunnypilot 0.11 with another settings screen (LanguageSetting values differ, for one), so on
# it, and on any device that cannot be read, no owner request is fetched or applied until the domains are pinned
# to its build. Everything the agent measures and sends is the same on every device.
OWNER_APPLY_DEVICES = frozenset({"tici", "tizi"})


class Agent:
    def __init__(self, *, params, applier, uplink, socket_factory, decode, slot_check,
                 car_params_decode=None, car_params_sp_decode=None, live_delay_decode=None, delay_probe=None,
                 wall_clock=time.time, monotonic=time.monotonic, resource_probe=None,
                 subscribe_delay_s=SUBSCRIBE_DELAY_S, on_tick_error=None, can_decode=None, can_slot_check=None,
                 dash_relay=None, owner_receiver=None):
        self.params = params
        self.applier = applier
        self.uplink = uplink
        self.socket_factory = socket_factory
        self.decode = decode
        self.slot_check = slot_check
        self.can_slot_check = can_slot_check if can_slot_check is not None else slot_check
        # Decoders of stored messages; None = the Comma's own (device_params.py).
        self._decoders = {"car": car_params_decode, "car_sp": car_params_sp_decode, "delay": live_delay_decode}
        self.delay_probe = delay_probe
        self.wall_clock = wall_clock
        self.monotonic = monotonic
        self.resource_probe = resource_probe
        self.subscribe_delay_s = subscribe_delay_s
        self.on_tick_error = on_tick_error
        self.can_decode = can_decode    # raw `can` message -> (t_ns, frames); used only if parking_live is on
        self.dash_relay = dash_relay
        self.owner_receiver = owner_receiver
        self.boot_id = uuid.uuid4().hex[:12]
        self.seq = 0
        self.onroad = False
        self.tick_errors = 0            # ticks that raised, since the agent started
        self.probe = None               # newest result of the delay probe; None = it has not run
        self.pending = {}
        self.next_apply_try = 0.0
        self._ticked = False
        self._clear_drive()

    def _clear_drive(self) -> None:
        """The state of one drive. Nothing of it crosses into the next."""
        self.drive_relay = self.dash_relay
        self.next_dash_send = 0.0
        self.drive_id = None
        self.onroad_since = None
        self.pipeline = None
        self.socks = None
        self.can_sock = None            # experimental parking telemetry (parking_live.py); None while it is off
        self.parking = None
        self.listening = True
        self.health = None              # (time, CPU seconds) of the newest reading
        self.cpu_breach = False
        self.settings = None            # the snapshot sent last
        self.drive_probe = None         # the probe result of this drive; None = the drive never reached it
        self.latest_state = {}
        self._cpu_window = [0.0, 0.0]   # CPU seconds and elapsed seconds of the readings since the last summary
        self._cpu_peak = None           # highest reading since the last summary
        self._rss_mb = None             # newest reading
        self._window_tick_errors = 0

    # --- events -------------------------------------------------------------
    def _event(self, kind: str, data: dict) -> None:
        self.seq += 1
        self.uplink.send(fit(envelope(kind, self.drive_id, f"{self.boot_id}-{self.seq}", data)))

    def _send(self, messages: list, watch: bool = True) -> None:
        """Send what the pipeline handed back. A closed window is also the moment to look at the settings again."""
        window_closed = False
        for kind, data in messages:
            self._event(kind, data)
            window_closed = window_closed or kind == "summary"
        if window_closed and watch:
            self._settings_changed(reread_watched(self.params, self.settings))

    def _settings_changed(self, now: dict) -> None:
        changed = changed_keys(self.settings, now)
        if changed:
            self.settings = now
            self._event("settings_change", {"settings": now, "changed": changed})

    # --- stored values (read-only) ----------------------------------------------
    def _decoded(self, reader, which: str):
        decode = self._decoders[which]
        return reader(self.params) if decode is None else reader(self.params, decode)

    def _with_stored_delays(self, delay: dict) -> dict:
        """A delay record with the two fields that do not come from the learner's message read in."""
        stored = delay_record(None, cache_s=cache_delay_s(self.params),
                              base_actuator_s=self._decoded(base_actuator_delay_s, "car"))
        return dict(delay, cacheS=stored["cacheS"], baseActuatorS=stored["baseActuatorS"])

    # --- lifecycle ----------------------------------------------------------
    def start(self) -> None:
        status = self.applier.restore(onroad=self.params.onroad())
        self._event("agent_start", {"restore": status})

    def step(self) -> float:
        """One tick that cannot stop the agent. Returns how long to sleep before the next one."""
        try:
            self.tick()
        except Exception as error:      # never die on one bad tick; restore runs at drive end and at the next start
            self.tick_errors += 1
            self._window_tick_errors += 1
            if self.on_tick_error is not None:
                try:
                    self.on_tick_error(error)
                except Exception:
                    pass
            return TICK_S + ERROR_BACKOFF_S
        return TICK_S

    def tick(self) -> None:
        now = self.monotonic()
        onroad = self.params.onroad()
        first_tick, self._ticked = not self._ticked, True
        if onroad and not self.onroad:
            self._drive_start(now, resumed=first_tick)
        elif not onroad and self.onroad:
            self._drive_end()
        self.onroad = onroad
        if onroad:
            self._maybe_subscribe(now)
            if self.listening and self.socks:
                self._drain(now)
            self._check_health(now)
        if self.owner_receiver is not None:
            self.owner_receiver.tick(self, now)
        if apply_lock.APPLY_ENABLED:
            self._handle_approvals(now)
            ended = self.applier.check_owner_override()
            if ended:
                self._event("trial_ended", {"reason": ended})

    def _drive_start(self, now: float, resumed: bool) -> None:
        self._clear_drive()
        self.drive_id = uuid.uuid4().hex
        self.onroad_since = now
        self.applier.new_drive()
        self.pipeline = Pipeline(PipelineConfig(health_source=self._health_values))
        self.uplink.set_onroad(True)
        self.settings = read_settings(self.params)
        delay = self._with_stored_delays(delay_record(self._decoded(persisted_live_delay, "delay")))
        self._event("drive_start", drive_start_data(
            resumed=resumed, settings=self.settings, delay=delay, version=AGENT_VERSION,
            measures=self.pipeline.measure_names, apply_enabled=apply_lock.APPLY_ENABLED))

    def _drive_end(self) -> None:
        self._send(self.pipeline.end(), watch=False)        # what waits is evaluated; the last, partial window
        status = self.applier.restore(onroad=False)
        self._settings_changed(read_settings(self.params))  # the full snapshot, model bundle included
        fields = self.pipeline.drive_end_fields()
        # The delay record comes from the learner's newest message of the drive (the pipeline holds it).
        delay = self._with_stored_delays(fields.get("delay") or delay_record(None))
        self._send_parking()
        self._event("drive_end", drive_end_data(fields, listening=self.listening, restore=status,
                                                settings=self.settings, delay=delay, probe=self.drive_probe))
        self._close_sockets()
        self._clear_drive()
        self.uplink.set_onroad(False)

    # --- listening ----------------------------------------------------------
    def _maybe_subscribe(self, now: float) -> None:
        if self.socks is not None or not self.listening:
            return
        if now - self.onroad_since < self.subscribe_delay_s:
            return
        if not self.slot_check():
            self._stop_listening("subscriber_slots_full")
            return
        self.socks = {stream: self.socket_factory(stream) for stream in STREAMS}
        if parking_live.PARKING_LIVE_ENABLED and self.can_decode is not None:
            # No `can` socket yet: it is opened only while the parking gate is open (_parking_tick).
            self.parking = parking_live.ParkingLive(self.can_decode, monotonic=self.monotonic)
        self.drive_probe = self.probe = dict(self.delay_probe()) if self.delay_probe else dict(PROBE_NOT_AVAILABLE)
        name, fuzzy = self._decoded(nnlc_match, "car_sp")
        self._event("drive_ready", drive_ready_data(probe=self.drive_probe, nnlc_model=nnlc_model_token(name),
                                                    nnlc_fuzzy=fuzzy,
                                                    blind_spot=self._decoded(blind_spot_enabled, "car")))

    def _skipped_buttons(self, raws) -> frozenset:
        """Button types in the carState messages this tick skipped (all but the newest). A press or release is
        in one carState message only, so the newest alone would miss most of them. Same rules as a Sample: a
        valid event with canValid True. A message that cannot be decoded is passed over. About 7 us a message
        on a desktop (route 402 messages, 2026-11-25); measured agent CPU before this: 3.9% mean, 6.2% peak."""
        names = set()
        for raw in raws:
            try:
                decoded = self.decode("carState", raw)
            except Exception:
                continue
            if len(decoded) > 2 and decoded[2] is False:
                continue
            names |= observed_buttons(decoded[1])
        return frozenset(names)

    def _drain(self, now: float) -> None:
        """Empty every socket, decode the newest message of each stream, and hand the batch to the pipeline."""
        batch = {}
        dash_samples = {} if self.drive_relay is not None and now >= self.next_dash_send else None
        car_state_valid = None
        car_state_unreadable = False
        for stream, sock in self.socks.items():
            newest = None
            skipped = [] if stream == "carState" else None
            while (raw := sock.receive(non_blocking=True)) is not None:
                if skipped is not None and newest is not None:
                    skipped.append(newest)
                newest = raw
            if newest is None:
                continue
            try:
                decoded = self.decode(stream, newest)
            except Exception:
                if stream == "carControl":
                    self.pipeline.control_decode_failed()
                    self.latest_state.pop(stream, None)
                if stream == "carState":
                    car_state_unreadable = True
                    self.latest_state.pop(stream, None)
                continue                # this stream is missing for this tick
            # The device decoder also returns the event's validity; test decoders may return only two values.
            t_ns, msg = decoded[0], decoded[1]
            valid = decoded[2] if len(decoded) > 2 else None
            if dash_samples is not None and stream in DASH_STREAMS and valid is True:
                dash_samples[stream] = (t_ns, msg)
            batch[stream] = (t_ns, msg)
            if stream in ("carState", "carControl"):
                self.latest_state[stream] = (now, msg, t_ns, valid)
            if stream == "carState":
                car_state_valid = valid
                buttons = self._skipped_buttons(skipped)
                if buttons:
                    batch[SKIPPED_BUTTONS] = (t_ns, buttons)
        if batch:
            self._send(self.pipeline.ingest_tick(batch))
        if self.parking is not None:
            self._parking_tick(batch.get("carState"), car_state_valid, car_state_unreadable)
        if dash_samples is not None:
            self.next_dash_send = now + 0.5
            try:
                self.drive_relay.send(dash_samples, self.monotonic(), self.onroad_since)
            except Exception:
                # An unexpected optional display failure must not interrupt the advisor.
                self.drive_relay = None

    def _parking_tick(self, car_state, valid, unreadable):
        parking = self.parking
        if parking.disabled_reason is not None:
            return
        # carState.logMonoTime in the installed build uses Python's monotonic clock.
        now = self.monotonic()
        try:
            with parking.measure_tick(now):
                if unreadable:
                    parking.context(now, None, None, None, False)
                elif car_state is not None:
                    stamp, msg = car_state
                    parking.context(now, stamp, get(msg, "vEgo"), get(msg, "gearShifter"), valid)
                if parking.want_open(now):
                    if self.can_sock is None and parking.can_try_slot(now):
                        if self.can_slot_check():
                            self.can_sock = self.socket_factory(parking_live.STREAM)
                            parking.on_open(self.monotonic())
                        else:
                            parking.note_slot_refusal(now)
                    if self.can_sock is not None:
                        parking.collect(self.monotonic(), self.can_sock)
                elif self.can_sock is not None:
                    self._close_can_sock()
                    parking.on_close(self.monotonic())
        except Exception:
            # Optional CAN transport failure must not consume the ordinary driving records.
            parking.disabled_reason = "socket_error"
        if parking.disabled_reason is not None and self.can_sock is not None:
            with parking.measure_tick(self.monotonic()):
                self._close_can_sock()
                parking.on_close(self.monotonic())

    def _close_can_sock(self) -> None:
        sock, self.can_sock = self.can_sock, None
        close = getattr(sock, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass

    def _send_parking(self) -> None:
        if self.parking is not None:
            parking, self.parking = self.parking, None
            with parking.measure_tick(self.monotonic()):
                self._close_can_sock()
                parking.on_close(self.monotonic())
            self._event("parking_raw", parking.record())

    def _stop_listening(self, reason: str, cpu_pct=None, rss_mb=None) -> None:
        """No further samples on this drive. What was measured so far is sent at once."""
        self.listening = False
        self._send(self.pipeline.end())
        self._send_parking()
        self._close_sockets()
        self._event("listening_disabled", {"reason": reason, "cpuPct": _round1(cpu_pct), "rssMb": _round1(rss_mb)})

    def _close_sockets(self) -> None:
        socks, self.socks = self.socks, None
        can_sock, self.can_sock = self.can_sock, None
        for sock in list((socks or {}).values()) + ([can_sock] if can_sock is not None else []):
            close = getattr(sock, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass                # dropping the socket frees its listener slot either way

    # --- the agent's own cost -------------------------------------------------
    def _check_health(self, now: float) -> None:
        if self.resource_probe is None or not self.listening:
            return
        if self.health is not None and now - self.health[0] < HEALTH_WINDOW_S:
            return
        cpu_s, rss_mb = self.resource_probe()
        self._rss_mb = rss_mb
        if self.health is None:
            self.health = (now, cpu_s)
            return
        elapsed, used = now - self.health[0], cpu_s - self.health[1]
        self.health = (now, cpu_s)
        cpu_pct = 100.0 * used / elapsed
        self._cpu_window[0] += used
        self._cpu_window[1] += elapsed
        if self._cpu_peak is None or cpu_pct > self._cpu_peak:
            self._cpu_peak = cpu_pct
        breach = cpu_pct > CPU_LIMIT_PCT
        if (breach and self.cpu_breach) or rss_mb > RSS_LIMIT_MB:
            self._stop_listening("self_limit", cpu_pct, rss_mb)
        self.cpu_breach = breach

    def _health_values(self) -> dict:
        """The agent's own values for the window that is closing (asked for by the pipeline)."""
        used, elapsed = self._cpu_window
        values = {"cpuPct": _round1(100.0 * used / elapsed) if elapsed > 0 else None,
                  "cpuPeakPct": _round1(self._cpu_peak), "rssMb": _round1(self._rss_mb),
                  "queue": self.uplink.queue_len(), "dropped": self.uplink.take_dropped(),
                  "tickErrors": self._window_tick_errors}
        self._cpu_window = [0.0, 0.0]
        self._cpu_peak = None
        self._window_tick_errors = 0
        return values

    # --- approvals (locked on this build) ------------------------------------------
    def vehicle_state(self) -> VehicleState:
        if not self.onroad:
            return VehicleState(in_park=True, speed_ms=0.0, engaged=False)   # ignition off
        now = self.monotonic()
        car = self.latest_state.get("carState")
        control = self.latest_state.get("carControl")
        if car is None or now - car[0] > STATE_FRESH_S:
            return VehicleState(in_park=False, speed_ms=99.0, engaged=True)  # unknown = not parked
        speed = get(car[1], "vEgo")
        engaged = control is None or now - control[0] > STATE_FRESH_S or get(control[1], "enabled") is not False
        return VehicleState(in_park=str(get(car[1], "gearShifter")) == "park",
                            speed_ms=float(speed) if isinstance(speed, (int, float)) else 99.0,
                            engaged=engaged)

    def _handle_approvals(self, now: float) -> None:
        if not apply_lock.APPLY_ENABLED:
            return
        for approval in self.uplink.approvals():
            if isinstance(approval, dict) and isinstance(approval.get("nonce"), str):
                self.pending[approval["nonce"]] = approval
        if not self.pending or now < self.next_apply_try:
            return
        self.next_apply_try = now + APPLY_RETRY_S
        # The learned delay comes from the learner's own message, never from the cached total.
        learned = trusted_delay_s(self._decoded(persisted_live_delay, "delay"))
        base = self._decoded(base_actuator_delay_s, "car")
        state = self.vehicle_state()
        for nonce, approval in list(self.pending.items()):
            result = self.applier.apply(approval, state, now=self.wall_clock(),
                                        learned_delay_s=learned, base_actuator_delay_s=base,
                                        delay_probe=(self.probe or {}).get("result", UNKNOWN))
            if result == "refused:not_parked":
                continue   # retried until parked or expired
            del self.pending[nonce]
            self._event("apply_result", {"suggestionId": approval.get("suggestion_id"), "status": result})


def _round1(value):
    return None if value is None else round(value, 1)


def message_decoder(messaging):
    def decode(service, raw):
        event = messaging.log_from_bytes(raw)
        return event.logMonoTime, event_payload(event, service), bool(event.valid)
    return decode


def device_type(path=DEVICE_MODEL):
    """"tici", "tizi", "mici", ... from the device tree's model name ("comma tici"); None when it cannot be read."""
    try:
        with open(path, "rb") as handle:
            model = handle.read().decode("ascii", "replace").strip("\x00").strip()
    except OSError:
        return None
    return model.split("comma ")[-1] or None


def owner_apply_allowed(kind) -> bool:
    """True only on a device whose build the owner-request domains are pinned to (OWNER_APPLY_DEVICES)."""
    return kind in OWNER_APPLY_DEVICES


def _resource_probe():
    rss_kib = 0
    try:
        with open("/proc/self/status", encoding="ascii") as handle:
            for line in handle:
                if line.startswith("RssAnon:"):
                    rss_kib = int(line.split()[1])
    except OSError:
        pass
    return time.process_time(), rss_kib / 1024.0


def main() -> None:  # pragma: no cover - runs on the Comma
    import sys

    # Before anything is imported from the build: the agent leaves no file under /data/openpilot.
    sys.dont_write_bytecode = True

    import fcntl

    home = Path(os.environ.get("ADVISOR_HOME", "/data/ram-diag/advisor"))
    lock = open(home / "agent.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return   # another agent is already running this boot
    sys.path.insert(0, str(home.parent))   # device_telemetry.py (subscriber-slot reader)
    import device_telemetry
    from cereal import messaging

    key = bytes.fromhex((home / "advisor.key").read_text().strip())
    params = DeviceParams()
    applier = Applier(params, Journal(home / "trial.json"), NonceLedger(home / "nonces.json"), key)
    uplink = Uplink((home / "advisor.url").read_text().strip(), key)
    uplink.start()

    def slot_check(streams=STREAMS):
        return not device_telemetry.slot_problems(device_telemetry.msgq_reader_counts(streams))

    owner_receiver = None
    if owner_apply_allowed(device_type()):
        owner_receiver = OwnerReceiver(
            OwnerApplier(params, home / "owner-history", key, applier.journal),
            control_clock_ns=time.monotonic_ns,
            board_clock_ns=lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME),
            ignition_socket=lambda: messaging.sub_sock("pandaStates", conflate=True) if slot_check(("pandaStates",)) else None)

    def can_decode(raw):
        event = messaging.log_from_bytes(raw)
        if not event.valid:
            raise ValueError("invalid CAN event")
        return event.logMonoTime, event.can

    log_path = home / "agent.log"

    def log_error(error):
        if not log_path.exists() or log_path.stat().st_size < 1_000_000:
            with open(log_path, "a", encoding="utf-8") as handle:
                handle.write(f"{time.time():.0f} tick_error {type(error).__name__}\n")

    agent = Agent(params=params, applier=applier, uplink=uplink, socket_factory=messaging.sub_sock,
                  decode=message_decoder(messaging), slot_check=slot_check, delay_probe=DelayProbe().run,
                  resource_probe=_resource_probe, on_tick_error=log_error, can_decode=can_decode,
                  can_slot_check=lambda: slot_check((parking_live.STREAM,)), dash_relay=DashboardRelay(),
                  owner_receiver=owner_receiver)
    agent.start()
    while True:
        time.sleep(agent.step())


if __name__ == "__main__":
    main()
