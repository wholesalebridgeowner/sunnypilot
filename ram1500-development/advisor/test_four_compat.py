"""The agent on the real message formats of a build: the comma three's (sunnypilot 0.10.1, RamPilot 8c0f838) or the
comma four's (sunnypilot 0.11 release-mici c000673 plus the staged four port).

Skipped unless ADVISOR_COMPAT_TREE names a sunnypilot source tree; its cereal package (pure Python plus the .capnp
schema files) is imported from there. pycapnp holds one copy of a schema per process, so each tree runs in its own
process:

    ADVISOR_COMPAT_TREE=<tree> ADVISOR_COMPAT_EXPECT=three|four|four-stock ADVISOR_COMPAT_PROBE=effective|inert \\
    ADVISOR_DEVICE_TELEMETRY=<device_telemetry.py> ADVISOR_COMPAT_OUT=<file> python -m pytest test_four_compat.py

Messages are built and serialized with the tree's own schema and read back through the agent's own decoder, as on
the Comma. Every expected value below is the same for both trees, so a run that passes on both shows the agent
reads both alike; ADVISOR_COMPAT_OUT receives everything the synthetic drive sent (records and dashboard
datagrams) for a byte comparison of the two runs. The build's msgq socket library is not loaded (it is native
code of the Comma); the message reader is the build's own two lines, checked against its source below.
"""
import hashlib
import importlib.util
import json
import os
import re
import socket
import sys
import tempfile
import types
import unittest
import uuid
from pathlib import Path
from unittest import mock

import agent as agent_module
import measure_delay
from agent import Agent, message_decoder
from applier import Applier
from dash_relay import DashboardRelay
from delay_probe import DelayProbe
from device_params import base_actuator_delay_s, blind_spot_enabled, nnlc_match, persisted_live_delay
from journal import Journal, NonceLedger
from owner_receiver import OwnerReceiver
from pipeline import STREAMS
from samples import ModelMsg, StreamJoiner, _InvalidMeasurement, get, observed_buttons
from test_agent import Clock, FakeParams, FakeUplink

TREE = os.environ.get("ADVISOR_COMPAT_TREE")
EXPECT = os.environ.get("ADVISOR_COMPAT_EXPECT")
SEC = 1_000_000_000
MS = 1_000_000
NO_TRAVERSAL_LIMIT = 2 ** 64 - 1
# The message reader of both builds (cereal/messaging/__init__.py), checked against the tree's source.
READER_SOURCE = ("def log_from_bytes(dat: bytes, struct: capnp.lib.capnp._StructModule = log.Event)"
                 " -> capnp.lib.capnp._DynamicStructReader:\n"
                 "  with struct.from_bytes(dat, traversal_limit_in_words=NO_TRAVERSAL_LIMIT) as msg:\n"
                 "    return msg\n")
log = car = custom = messaging = None


def setUpModule():
    global log, car, custom, messaging
    if not TREE:
        raise unittest.SkipTest("ADVISOR_COMPAT_TREE is not set: no sunnypilot tree to read the message formats from")
    if TREE not in sys.path:
        sys.path.insert(0, TREE)
    import cereal
    if Path(cereal.__file__).resolve().parent != (Path(TREE) / "cereal").resolve():
        raise AssertionError(f"cereal comes from {cereal.__file__}, not from {TREE}")
    log, car, custom = cereal.log, cereal.car, cereal.custom
    shim = types.ModuleType("cereal.messaging")
    shim.NO_TRAVERSAL_LIMIT = NO_TRAVERSAL_LIMIT

    def log_from_bytes(dat, struct=log.Event):
        with struct.from_bytes(dat, traversal_limit_in_words=NO_TRAVERSAL_LIMIT) as msg:
            return msg
    shim.log_from_bytes = log_from_bytes
    sys.modules["cereal.messaging"] = shim
    cereal.messaging = shim
    messaging = shim


# --- building messages with the tree's schema -------------------------------------------------------------------
def event(kind, t_ns, fill=None, *, valid=True, size=None):
    ev = log.Event.new_message()
    ev.logMonoTime = t_ns
    ev.valid = valid
    body = ev.init(kind, size) if size is not None else ev.init(kind)
    if fill is not None:
        fill(body)
    return ev.to_bytes()


def car_state(t_ns, *, v=25.0, buttons=(), can_valid=True, gear="drive", enabled=True, available=True, brake=False,
              gas=False, pressed=False, blinker=False, valid=True):
    def fill(cs):
        cs.vEgo = v
        cs.canValid = can_valid
        cs.gearShifter = gear
        cs.cruiseState.enabled = enabled
        cs.cruiseState.available = available
        cs.cruiseState.speed = 26.0
        cs.brakePressed = brake
        cs.gasPressed = gas
        cs.steeringPressed = pressed
        cs.steeringAngleDeg = 1.5
        cs.steeringTorque = 12.0
        cs.steeringTorqueEps = 50.0
        cs.leftBlinker = blinker
        cs.rightBlinker = False
        cs.steerFaultTemporary = False
        cs.steerFaultPermanent = False
        events = cs.init("buttonEvents", len(buttons))
        for i, (kind, down) in enumerate(buttons):
            events[i].type = kind
            events[i].pressed = down
    return event("carState", t_ns, fill, valid=valid)


def car_control(t_ns, *, lat=True, valid=True):
    def fill(cc):
        cc.latActive = lat
        cc.enabled = True
        cc.longActive = False
        cc.actuators.torque = 0.25
        cc.cruiseControl.cancel = False
    return event("carControl", t_ns, fill, valid=valid)


def controls_state(t_ns, *, active=True, saturated=False):
    def fill(cs):
        cs.desiredCurvature = 0.0005
        cs.curvature = 0.00025
        torque = cs.lateralControlState.init("torqueState")
        torque.active = active
        torque.saturated = saturated
    return event("controlsState", t_ns, fill)


def car_output(t_ns, torque=100.0):
    def fill(co):
        co.actuatorsOutput.torqueOutputCan = torque
    return event("carOutput", t_ns, fill)


def radar_state(t_ns):
    def fill(rs):
        rs.leadOne.status = True
        rs.leadOne.dRel = 40.0
    return event("radarState", t_ns, fill)


def model_data(t_ns, state="off", direction="none"):
    def fill(dmd):
        dmd.meta.laneChangeState = state
        dmd.meta.laneChangeDirection = direction
        dmd.laneLineMeta.leftY = -1.75
        dmd.laneLineMeta.rightY = 1.75
        dmd.laneLineMeta.leftProb = 0.875
        dmd.laneLineMeta.rightProb = 0.5
    return event("drivingModelData", t_ns, fill)


def onroad_events(t_ns, names=()):
    def fill(events):
        for i, name in enumerate(names):
            events[i].name = name
    return event("onroadEvents", t_ns, fill, size=len(names))


def live_delay(t_ns):
    def fill(ld):
        ld.lateralDelay = 0.3125
        ld.lateralDelayEstimate = 0.3125
        ld.lateralDelayEstimateStd = 0.015625
        ld.validBlocks = 30
        ld.status = "estimated"
    return event("liveDelay", t_ns, fill)


def panda_states(t_ns, *, kind="tres", ignition=False):
    def fill(boards):
        boards[0].pandaType = kind
        boards[0].ignitionLine = ignition
        boards[0].ignitionCan = ignition
    return event("pandaStates", t_ns, fill, size=1)


class SchemaTests(unittest.TestCase):
    def test_the_schema_is_the_one_asked_for(self):
        services = (Path(TREE) / "cereal" / "services.py").read_text(encoding="utf-8")
        schema = (Path(TREE) / "cereal" / "custom.capnp").read_text(encoding="utf-8")
        generation = {(False, False): "three", (True, True): "four", (True, False): "four-stock"}.get(
            ('"lateralManeuverPlan"' in services, "ramHudSpeedLimit" in schema))
        self.assertIn(EXPECT, ("three", "four", "four-stock"))      # four-stock: release-mici c000673 without the port
        self.assertEqual(generation, EXPECT)

    def test_the_message_reader_is_the_builds_own(self):
        source = (Path(TREE) / "cereal" / "messaging" / "__init__.py").read_text(encoding="utf-8")
        self.assertIn(READER_SOURCE, source)
        self.assertIn("NO_TRAVERSAL_LIMIT = 2**64-1", source)

    def test_every_stream_the_agent_reads_is_a_service_of_the_build(self):
        from cereal.services import SERVICE_LIST
        for stream in (*STREAMS, "pandaStates", "can"):
            with self.subTest(stream=stream):
                self.assertIn(stream, SERVICE_LIST)
        rates = {s: SERVICE_LIST[s].frequency for s in STREAMS}
        self.assertEqual(rates, {"carState": 100., "carControl": 100., "controlsState": 100., "carOutput": 100.,
                                 "radarState": 20., "drivingModelData": 20., "onroadEvents": 1., "liveDelay": 4.})

    def test_the_settings_the_agent_reads_are_registered_with_the_type_it_reads(self):
        text = (Path(TREE) / "common" / "params_keys.h").read_text(encoding="utf-8")
        registered = dict(re.findall(r'\{"(\w+)", \{[^,]+, (\w+)', text))
        wanted = {"IsOnroad": "BOOL", "IsOffroad": "BOOL", "LagdValueCache": "FLOAT", "LiveDelay": "BYTES",
                  "CarParamsSP": "BYTES", "CarParamsSPPersistent": "BYTES", "CarParams": "BYTES",
                  "CarParamsPersistent": "BYTES", "LagdToggle": "BOOL", "LagdToggleDelay": "FLOAT",
                  "NeuralNetworkLateralControl": "BOOL", "AutoLaneChangeTimer": "INT",
                  "ModelManager_ActiveBundle": "JSON", "GitCommit": "STRING"}
        self.assertEqual({key: registered.get(key) for key in wanted}, wanted)


class DecodeTests(unittest.TestCase):
    def decode(self, stream, raw):
        return message_decoder(messaging)(stream, raw)

    def test_a_vehicle_state_reads_as_the_agent_expects(self):
        t, msg, valid = self.decode("carState", car_state(5 * SEC, buttons=(("lkas", True),), gear="drive"))
        self.assertEqual((t, valid), (5 * SEC, True))
        self.assertEqual(get(msg, "vEgo"), 25.0)
        self.assertIs(get(msg, "canValid"), True)
        self.assertEqual(str(get(msg, "gearShifter")), "drive")
        self.assertEqual(get(msg, "cruiseState", "speed"), 26.0)
        self.assertEqual(observed_buttons(msg), frozenset({"lkas"}))
        _, parked, _ = self.decode("carState", car_state(6 * SEC, gear="park", v=0.0,
                                                         buttons=(("cancel", True), ("mainCruise", False))))
        self.assertEqual(str(get(parked, "gearShifter")), "park")
        self.assertEqual(observed_buttons(parked), frozenset({"cancel", "mainCruise"}))

    def test_an_invalid_event_is_kept_apart(self):
        _, msg, valid = self.decode("carState", car_state(5 * SEC, valid=False))
        self.assertIs(valid, False)
        self.assertIsInstance(msg, _InvalidMeasurement)
        self.assertEqual(observed_buttons(msg), frozenset())
        self.assertEqual(self.decode("carControl", car_control(5 * SEC, valid=False))[1], None)

    def test_a_sample_joins_every_stream(self):
        joiner = StreamJoiner()
        t = 10 * SEC
        for stream, raw in (("carControl", car_control(t - 5 * MS)), ("controlsState", controls_state(t - 5 * MS)),
                            ("carOutput", car_output(t - 5 * MS)), ("radarState", radar_state(t - 20 * MS)),
                            ("drivingModelData", model_data(t - 30 * MS, "laneChangeStarting", "left")),
                            ("onroadEvents", onroad_events(t - 400 * MS, ("steerSaturated", "belowSteerSpeed")))):
            stamp, msg, _ = self.decode(stream, raw)
            self.assertTrue(joiner.offer(stream, stamp, msg))
        stamp, msg, _ = self.decode("carState", car_state(t, buttons=(("lkas", False),), blinker=True))
        s = joiner.sample(stamp, msg)
        self.assertEqual((s.v_ego, s.steering_angle_deg, s.steering_torque, s.steering_torque_eps), (25.0, 1.5, 12.0, 50.0))
        self.assertEqual((s.gear_drive, s.blinker, s.cruise_enabled, s.brake_pressed, s.gas_pressed, s.steer_fault),
                         (True, True, True, False, False, False))
        self.assertEqual((s.lat_active, s.actuators_torque, s.torque_output), (True, 0.25, 100.0))
        self.assertAlmostEqual(s.desired_curvature, 0.0005, places=9)
        self.assertAlmostEqual(s.actual_curvature, 0.00025, places=9)
        self.assertEqual((s.lead_present, s.lead_distance_m, s.lane_change_state), (True, 40.0, 2))
        self.assertEqual(s.alerts, frozenset({"steerSaturated", "belowSteerSpeed"}))
        self.assertEqual(s.missing, ())
        self.assertIs(s.lkas_button, True)
        self.assertEqual(s.cruise_observation, (True, True, False, False, False, False))
        models = joiner.models_after(stamp)
        self.assertEqual(models, [ModelMsg(t_m=(t - 30 * MS) / 1e9, left_y=-1.75, right_y=1.75, left_prob=0.875,
                                           right_prob=0.5, lane_change_state=2, lane_change_direction=1)])

    def test_the_stored_values_read_with_the_builds_own_decoders(self):
        cp = car.CarParams.new_message()
        cp.enableBsm = True
        cp.steerActuatorDelay = 0.125
        sp = custom.CarParamsSP.new_message()
        sp.neuralNetworkLateralControl.model.name = "RAM_1500_5TH_GEN"
        sp.neuralNetworkLateralControl.fuzzyFingerprint = False
        params = FakeParams({"CarParams": cp.to_bytes(), "CarParamsSP": sp.to_bytes(), "LiveDelay": live_delay(3 * SEC)})
        self.assertIs(blind_spot_enabled(params), True)
        self.assertEqual(base_actuator_delay_s(params), 0.125)
        self.assertEqual(nnlc_match(params), ("RAM_1500_5TH_GEN", False))
        record = measure_delay.delay_record(persisted_live_delay(params))
        self.assertEqual({k: record[k] for k in ("learnedS", "estimateS", "estimateStdS", "validBlocks", "status")},
                         {"learnedS": 0.3125, "estimateS": 0.3125, "estimateStdS": 0.0156, "validBlocks": 30,
                          "status": "estimated"})

    def test_the_ignition_reading_of_the_owner_path_reads_alike(self):
        # The owner path is built only on the comma three (agent.OWNER_APPLY_DEVICES); its message reading is the same.
        clock = Clock(0)
        board_clock = lambda: 7 * SEC + 10 * MS
        receiver = OwnerReceiver(writer=None, control_clock_ns=clock, board_clock_ns=board_clock,
                                 ignition_socket=lambda: None)
        fake_agent = types.SimpleNamespace(decode=self.decode)
        for kind, ignition, expected in (("tres", False, True), ("cuatro", False, True), ("tres", True, False),
                                         ("unknown", False, False)):
            with self.subTest(kind=kind, ignition=ignition):
                receiver.socket = types.SimpleNamespace(queue=[panda_states(7 * SEC, kind=kind, ignition=ignition)])
                receiver.socket.receive = lambda non_blocking=True, q=receiver.socket.queue: q.pop(0) if q else None
                receiver.ignition_off_ns = None
                self.assertIs(receiver._off(fake_agent), expected)


@unittest.skipUnless(hasattr(os, "geteuid") and Path("/proc/self/fd").is_dir(), "Linux Unix-domain IPC")
class DashboardTests(unittest.TestCase):
    def test_the_datagram_is_byte_for_byte_the_comma_threes_format(self):
        decode = message_decoder(messaging)
        t = 50 * SEC
        samples = {stream: decode(stream, raw)[:2] for stream, raw in (
            ("carState", car_state(t - 10 * MS)), ("carControl", car_control(t - 10 * MS)),
            ("controlsState", controls_state(t - 10 * MS, saturated=True)),
            ("drivingModelData", model_data(t - 40 * MS, "preLaneChange")))}
        data = DashboardRelay._encode(samples, t / 1e9, 1.0)
        self.assertEqual(data, b'{"v":1,"source":"advisor","at_us":50000000,"fields":{"carState":[49990000,25.0,26.0],'
                               b'"carControl":[49990000,true],"controlsState":[49990000,true],'
                               b'"drivingModelData":[49960000,"preLaneChange"]}}')
        with tempfile.TemporaryDirectory() as folder:
            receiver = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            self.addCleanup(receiver.close)
            receiver.bind(str(Path(folder) / "advisor.sock"))
            receiver.setblocking(False)
            DashboardRelay(folder).send(samples, t / 1e9, 1.0)
            self.assertEqual(receiver.recv(8192), data)


class DriveTests(unittest.TestCase):
    """A 75 s synthetic drive at 100 Hz through the whole agent, its sockets fed the build's serialized messages."""

    T0 = 1000 * SEC
    END = 1075 * SEC

    def build_bus(self):
        bus = {stream: [] for stream in STREAMS}
        lat_off = 1060 * SEC
        for t in range(self.T0 + 10 * MS, self.END + 1, 10 * MS):
            buttons = ()
            if t == lat_off - 5 * MS:
                buttons = (("lkas", True),)          # skipped by the agent's tick: only the tick's newest is kept
            elif t == lat_off + 70 * MS:
                buttons = (("lkas", False),)
            bus["carState"].append((t, car_state(t, buttons=buttons)))
            bus["carControl"].append((t, car_control(t, lat=t < lat_off)))
            bus["controlsState"].append((t, controls_state(t, active=t < lat_off)))
            bus["carOutput"].append((t, car_output(t, 100.0 if t < lat_off else 0.0)))
            if t % (50 * MS) == 0:
                bus["radarState"].append((t, radar_state(t)))
                bus["drivingModelData"].append((t, model_data(t)))
            if t % (250 * MS) == 0:
                bus["liveDelay"].append((t, live_delay(t)))
            if t % SEC == 0:
                names = ("steerSaturated",) if 1030 * SEC <= t <= 1032 * SEC else ()
                bus["onroadEvents"].append((t, onroad_events(t, names)))
        return bus

    def test_a_drive(self):
        bus = self.build_bus()
        now = {"ns": self.T0}
        monotonic = lambda: now["ns"] / 1e9

        class Sock:
            def __init__(self, stream):
                self.items = [raw for t, raw in bus[stream] if t > now["ns"]]
                self.times = [t for t, _ in bus[stream] if t > now["ns"]]

            def receive(self, non_blocking=True):
                if self.times and self.times[0] <= now["ns"]:
                    self.times.pop(0)
                    return self.items.pop(0)
                return None

        cp = car.CarParams.new_message()
        cp.enableBsm = True
        cp.steerActuatorDelay = 0.125
        sp = custom.CarParamsSP.new_message()
        sp.neuralNetworkLateralControl.model.name = "MOCK"
        params = FakeParams({"IsOnroad": True, "LagdToggle": True, "LagdToggleDelay": 0.2, "LagdValueCache": 0.3,
                             "NeuralNetworkLateralControl": False, "AutoLaneChangeTimer": 2,
                             "ModelManager_ActiveBundle": None, "GitCommit": "0123456789abcdef",
                             "CarParams": cp.to_bytes(), "CarParamsSP": sp.to_bytes(),
                             "LiveDelay": live_delay(self.T0 - SEC)})
        params.stored = params.get
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        applier = Applier(params, Journal(Path(folder.name) / "trial.json"), NonceLedger(Path(folder.name) / "n.json"),
                          b"k" * 32)
        uplink = FakeUplink()
        dash = Path(folder.name) / "dash"
        dash.mkdir(mode=0o700)
        receiver = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.addCleanup(receiver.close)
        receiver.bind(str(dash / "advisor.sock"))
        receiver.setblocking(False)
        datagrams = []
        ids = iter(uuid.UUID(int=i) for i in range(1, 100))
        with mock.patch.object(agent_module.uuid, "uuid4", lambda: next(ids)):
            agent = Agent(params=params, applier=applier, uplink=uplink, socket_factory=Sock,
                          decode=message_decoder(messaging), slot_check=lambda: True,
                          delay_probe=lambda: {"result": "effective", "helperSha": "0123456789ab", "probeMs": 3},
                          wall_clock=lambda: 1_795_000_000.0, monotonic=monotonic, subscribe_delay_s=0.0,
                          dash_relay=DashboardRelay(dash), on_tick_error=lambda e: self.fail(repr(e)))
            agent.start()
            while now["ns"] <= self.END + 50 * MS:
                agent.tick()
                while True:
                    try:
                        datagrams.append(receiver.recv(8192))
                    except BlockingIOError:
                        break
                now["ns"] += 100 * MS
            params.values["IsOnroad"] = False
            agent.tick()
        records = [json.dumps(e, sort_keys=True, separators=(",", ":")) for e in uplink.events]
        out = os.environ.get("ADVISOR_COMPAT_OUT")
        if out:
            with open(out, "w", encoding="utf-8") as handle:
                handle.write("\n".join(records + [d.decode("ascii") for d in datagrams]) + "\n")
        types_sent = uplink.types()
        self.assertEqual(types_sent[:3], ["agent_start", "drive_start", "drive_ready"])
        self.assertEqual(types_sent[-1], "drive_end")
        self.assertEqual(types_sent.count("summary"), 2)
        losses = uplink.data("steering_loss")
        self.assertEqual(losses, [{"cause": "lkas_button", "evidence": ["lkas_button"], "vMs": 25.0,
                                   "windowTruncated": False}])
        ready = uplink.data("drive_ready")[0]
        self.assertEqual((ready["blindSpot"], ready["nnlcModel"], ready["nnlcFuzzy"]), (True, "mock", False))
        first = uplink.data("summary")[0]
        self.assertEqual((first["w"], first["n"], first["windowS"]), (0, 600, 60.0))
        end = uplink.data("drive_end")[0]
        self.assertEqual(end["delay"]["learnedS"], 0.3125)
        self.assertEqual(end["failed"], [])
        self.assertEqual(len(datagrams), 151)
        self.assertEqual(json.loads(datagrams[1])["fields"]["drivingModelData"][1], "off")
        digest = hashlib.sha256("\n".join(records).encode()).hexdigest()
        print(f"\nsynthetic drive: {len(records)} records, {len(datagrams)} datagrams, records sha256 {digest[:16]}")


class DelayProbeTests(unittest.TestCase):
    def test_the_probe_reads_this_builds_helper(self):
        expected = os.environ.get("ADVISOR_COMPAT_PROBE")
        if expected is None:
            self.skipTest("ADVISOR_COMPAT_PROBE not set")
        path = Path(TREE) / "sunnypilot" / "livedelay" / "helpers.py"
        params_module = types.ModuleType("openpilot.common.params")
        params_module.Params = object
        stubs = {"openpilot": types.ModuleType("openpilot"), "openpilot.common": types.ModuleType("openpilot.common"),
                 "openpilot.common.params": params_module}

        def importer():
            spec = importlib.util.spec_from_file_location("rampilot_probe_helper", path)
            module = importlib.util.module_from_spec(spec)
            with mock.patch.dict(sys.modules, stubs):
                spec.loader.exec_module(module)
            return module
        out = DelayProbe(importer=importer).run()
        self.assertEqual(out["result"], expected)
        self.assertEqual(out["helperSha"], hashlib.sha256(path.read_bytes()).hexdigest()[:12])


class SlotCheckTests(unittest.TestCase):
    """The subscriber-slot check (device_telemetry.py beside the advisor on the Comma) on this build's queue files."""

    def setUp(self):
        path = os.environ.get("ADVISOR_DEVICE_TELEMETRY")
        if not path:
            self.skipTest("ADVISOR_DEVICE_TELEMETRY not set")
        spec = importlib.util.spec_from_file_location("device_telemetry_under_test", path)
        self.dt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.dt)

    def test_the_reader_table_and_header_are_this_builds(self):
        header = (Path(TREE) / "msgq_repo" / "msgq" / "msgq.h").read_text(encoding="utf-8")
        self.assertEqual(int(re.search(r"#define NUM_READERS (\d+)", header).group(1)), self.dt.NUM_READERS)
        fields = re.search(r"struct\s+msgq_header_t\s*\{([^}]*)\}", header).group(1).split(";")
        self.assertEqual(fields[0].split(), ["uint64_t", "num_readers"])       # the count is the first 8 bytes

    def test_this_builds_queue_files_are_read(self):
        source = Path(TREE) / "msgq_repo" / "msgq" / "msgq.cc"
        layouts = []
        if source.is_file():                    # the four's tree has the source; the three's holds a built library
            base = re.search(r'std::string base_path = "(/dev/shm/[^"]*)";', source.read_text(encoding="utf-8"))
            layouts.append("upstream" if base.group(1) == "/dev/shm/msgq_" else "drive_build")
            self.assertEqual(base.group(1), "/dev/shm/msgq_")
        else:
            layouts.append("drive_build")       # what the comma three uses, read on the device 2026-11-17
        with tempfile.TemporaryDirectory() as shm:
            for layout in layouts:
                for count, problem in ((14, False), (15, True)):
                    with self.subTest(layout=layout, count=count):
                        for old in Path(shm).iterdir():
                            old.unlink()
                        path = self.dt.msgq_path("carState", shm, layout=layout)
                        path.write_bytes(count.to_bytes(8, "little") + bytes(64))
                        counts = self.dt.msgq_reader_counts(("carState", "carControl"), shm_dir=shm)
                        self.assertEqual(counts, {"carState": count, "carControl": None})
                        self.assertEqual(bool(self.dt.slot_problems(counts)), problem)


if __name__ == "__main__":
    unittest.main()
