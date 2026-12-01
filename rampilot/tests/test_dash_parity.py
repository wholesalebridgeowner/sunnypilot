"""RamPilot: the comma four's own screen and the phone dashboard show the same readouts.

At every 2 Hz send, the four's screen readout code (ram_readouts.current_ram_message, sign_value, diesel_rows)
and the dashboard path (screen producer -> local datagram -> SharedSource -> combine) run on the same SubMaster
state. Values, units, hidden and Unknown states and stale clearing must match exactly. The carStateSP messages
come from the Chrysler receive path (CarInterface.update and convert_to_capnp, as card.py publishes them) or from
randomized messages, and the SubMaster is the native one when the x86 msgq build is importable."""
import importlib.util
import json
import math
import os
from pathlib import Path
import random
import socket
import tempfile
import unittest
from unittest.mock import patch

from cereal import custom
from opendbc.car.chrysler import carstate as chrysler_carstate, ram_dt_diesel
from opendbc.car.chrysler.carstate import SPEED_LIMIT_MPH
from openpilot.selfdrive.car.helpers import convert_to_capnp
from openpilot.selfdrive.ui.sunnypilot.mici.onroad.ram_readouts import current_ram_message, diesel_rows, sign_value
from openpilot.selfdrive.ui.sunnypilot.screen_dashboard import PERIOD_NS, ScreenDashboard
from rampilot.dash import shared
from rampilot.tests.screen_helpers import FakeSubMaster, event
from rampilot.tests.test_ram_diesel import (ECONOMY, FLOW, LEVEL, MOVING, RANGE, REGEN_OFF, REGEN_ON, RUNNING, STILL,
                                            car_interface, validated)
from rampilot.tests.test_ram_speed_limit import VECTORS as SIGN_VECTORS

try:
  from cereal import messaging
except Exception:  # The native msgq module is device-built; an x86 build can be overlaid for tests.
  messaging = None

SEC = 1_000_000_000
FRAME_NS = 16_666_667  # the four's 60 Hz UI loop
DELIVERY_NS = 3_000_000  # carStateSP publish to UI receive
SWITCHES = ("REGEN", "FUEL_LEVEL", "AVERAGE_MPG", "FUEL_FLOW", "INSTANT_MPG", "IDLE_RATE", "RANGE", "DEF")
SIGN_FRAME = (0x265, bytes.fromhex("0000000a000ec2ff"), 0)  # 70 mph, from the anonymized decoder vectors
DIESEL_FIELDS = ("fuelRemainingUsGal", "avgFuelEconomyUsMpg", "instantFuelEconomyUsMpg", "idleFuelUsGalPerHour",
                 "rangeMiles", "defPercent")


class Card:
  """card.py's carStateSP: CarInterface.update on received CAN, then convert_to_capnp. valid = healthy CAN."""
  def __init__(self, frames, ci=None):
    self.ci = ci or car_interface()
    self.frames = list(frames)

  def event(self, now_ns, valid=True):
    _, state = self.ci.update([(now_ns, self.frames)], now_nanos=now_ns, packet_valid=lambda _: True)
    return event("carStateSP", now_ns, valid=valid, message=convert_to_capnp(state))


class Rig:
  """One simulated monotonic clock drives the UI SubMaster, the screen producer, an advisor stand-in and the
  dashboard source. frame() is one UI loop iteration: SubMaster update, then the producer, as in UIState.update."""
  def __init__(self, test, sm, dash_module=shared):
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    directory = Path(tmp.name) / "relay"
    self.now = 60 * SEC
    self.source = test.enterContext(dash_module.SharedSource(directory, lambda: self.now // 1000))
    self.dash = ScreenDashboard(str(directory), clock=lambda: self.now)
    self.advisor = test.enterContext(socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM))
    self.advisor_path = str(directory / "advisor.sock")
    self.sm = sm
    self.started_frame = 0
    self.started_mono = self.now - 5 * SEC
    self.metric = False
    self.advisor_alive = True
    self.next_device = 0
    self.sm.update_msgs(self.now / SEC, [event("carParams", self.now - SEC, enableBsm=True)])

  def screen(self):
    """What the MICI road view draws now (hud_renderer.HudRendererSP._render)."""
    msg = current_ram_message(self.sm, self.started_frame, self.now / SEC)
    return {"units": "km/h" if self.metric else "mph", "speed_limit": sign_value(msg, self.metric),
            "diesel": [list(row) for row in diesel_rows(msg, self.metric)]}

  def send_advisor(self):
    at = self.now // 1000
    fields = {"carState": [at, 20.0, 25.0], "carControl": [at, True], "controlsState": [at, False],
              "drivingModelData": [at, "off"]}
    packet = {"v": 1, "source": "advisor", "at_us": at, "fields": fields}
    self.advisor.sendto(json.dumps(packet).encode(), self.advisor_path)

  def frame(self, msgs=(), dt=FRAME_NS, producer=True):
    """Returns (screen, phone snapshot) when this frame sent a packet, else None."""
    self.now += dt
    msgs = list(msgs)
    if self.now >= self.next_device:
      msgs.append(event("deviceState", self.now - 1_000_000, started=True, startedMonoTime=self.started_mono))
      self.next_device = self.now + SEC // 2
    self.sm.update_msgs(self.now / SEC, msgs)
    if not producer:
      return None
    before = self.dash.next_send
    self.dash.publish(self.sm, self.started_frame, self.metric)
    if self.dash.next_send == before:
      return None
    if self.advisor_alive:
      self.send_advisor()
    return self.screen(), self.source.snapshot()


def phone(snapshot):
  return {"units": snapshot["units"], "speed_limit": snapshot["speed_limit"], "diesel": snapshot["diesel"]}


class ParityChecks:
  """Mixed into one TestCase per SubMaster implementation."""
  def make_sm(self):
    raise NotImplementedError

  def rig(self):
    return Rig(self, self.make_sm())

  def assert_parity(self, sample, live=True):
    screen, snapshot = sample
    self.assertEqual(snapshot["stale"], not live)
    if live:
      self.assertEqual(phone(snapshot), screen)
    else:
      self.assertEqual((snapshot["speed_limit"], snapshot["diesel"]), (None, []))
    return screen

  def run_card(self, rig, card, seconds, valid=True, check=True):
    shown = []
    for _ in range(round(seconds * SEC / FRAME_NS)):
      sample = rig.frame([card.event(rig.now + FRAME_NS - DELIVERY_NS, valid)])
      if sample is not None and check:
        shown.append(self.assert_parity(sample))
    return shown

  def test_shipped_switches_show_the_sign_and_keep_the_diesel_panel_hidden(self):
    for name in SWITCHES:
      self.assertIs(getattr(ram_dt_diesel, name + "_VALIDATED"), False, name)
    rig = self.rig()
    card = Card([SIGN_FRAME, REGEN_ON, LEVEL, ECONOMY, RANGE, FLOW, MOVING, RUNNING])
    shown = self.run_card(rig, card, 3)
    self.assertGreaterEqual(len(shown), 5)
    self.assertTrue(all(s == {"units": "mph", "speed_limit": 70, "diesel": []} for s in shown[1:]), shown)

  def test_validated_readouts_match_in_both_units(self):
    with validated(*SWITCHES):
      for metric, speed in ((False, MOVING), (True, STILL)):
        with self.subTest(metric=metric):
          rig = self.rig()
          rig.metric = metric
          card = Card([SIGN_FRAME, REGEN_OFF, LEVEL, ECONOMY, RANGE, FLOW, speed, RUNNING])
          shown = self.run_card(rig, card, 7)  # range waits 5 s for the cluster to settle
          last = shown[-1]
          labels = [label for label, _ in last["diesel"]]
          expected = ["DPF regen", "Fuel est.", "Average", "Idle fuel" if metric else "Current", "Range", "DEF"]
          self.assertEqual(labels, expected)
          self.assertEqual(last["speed_limit"], 113 if metric else 70)
          self.assertEqual(dict(last["diesel"])["DPF regen"], "Inactive")
          self.assertTrue(any("Range" not in dict(s["diesel"]) for s in shown))  # before warm-up: hidden on both

  def test_partly_validated_panel_and_unknown_regen(self):
    for switches, frames, expected in (
        (("DEF",), [REGEN_OFF], [["DPF regen", "Unknown"], ["DEF", "72 %"]]),
        (("REGEN",), [REGEN_ON], [["DPF regen", "Active"]]),
        (("FUEL_LEVEL", "AVERAGE_MPG"), [LEVEL, ECONOMY], [["DPF regen", "Unknown"], ["Fuel est.", "19.5 US gal"],
                                                           ["Average", "26.0 MPG"]])):
      with self.subTest(switches=switches), validated(*switches):
        rig = self.rig()
        shown = self.run_card(rig, Card(frames + [MOVING, RUNNING]), 1.5)
        self.assertEqual(shown[-1]["diesel"], expected)
        self.assertIsNone(shown[-1]["speed_limit"])

  def test_every_sign_vector_in_both_units(self):
    seen = set()
    for index, (address, bus, payload, valid, expected) in enumerate(SIGN_VECTORS):
      for metric in (False, True):
        with self.subTest(index=index, metric=metric):
          rig = self.rig()
          rig.metric = metric
          ci = car_interface()
          card = Card([(address, bytes.fromhex(payload), bus)], ci)
          for _ in range(40):
            stamp = rig.now + FRAME_NS - DELIVERY_NS
            _, state = ci.update([(stamp, card.frames)], now_nanos=stamp, packet_valid=lambda _, v=valid: v)
            sample = rig.frame([event("carStateSP", stamp, message=convert_to_capnp(state))])
            if sample is not None:
              screen = self.assert_parity(sample)
          conv = 3.6 if metric else 3.6 / 1.609344
          self.assertEqual(screen["speed_limit"], None if expected is None else round(expected * conv))
          seen.add(screen["speed_limit"])
    table = set(SPEED_LIMIT_MPH.values())
    self.assertEqual(seen - {None}, table | {round(mph * 1.609344) for mph in table})

  def test_stale_clearing_follows_the_screen(self):
    rig = self.rig()
    card = Card([SIGN_FRAME])
    self.run_card(rig, card, 1)
    # card stops publishing; the UI loop goes on.
    hidden_on_screen = hidden_on_phone = None
    for _ in range(round(2 * SEC / FRAME_NS)):
      if hidden_on_screen is None and rig.screen()["speed_limit"] is None:
        hidden_on_screen = rig.now
      sample = rig.frame()
      if hidden_on_screen is None and rig.screen()["speed_limit"] is None:
        hidden_on_screen = rig.now
      if sample is not None:
        screen = self.assert_parity(sample)
        if hidden_on_phone is None and screen["speed_limit"] is None:
          hidden_on_phone = rig.now
    self.assertIsNotNone(hidden_on_screen)
    self.assertLessEqual(hidden_on_phone - hidden_on_screen, PERIOD_NS + FRAME_NS)
    self.assertGreaterEqual(hidden_on_phone, hidden_on_screen)

  def test_phone_clears_when_the_screen_producer_stops(self):
    rig = self.rig()
    self.run_card(rig, Card([SIGN_FRAME]), 1)
    last_event = rig.sm.logMonoTime["carStateSP"]
    self.assertEqual(rig.source.snapshot()["speed_limit"], 70)
    # The UI process stops sending; the advisor and the dashboard keep running.
    for _ in range(100):
      rig.now += 50_000_000
      rig.send_advisor()
      snapshot = rig.source.snapshot()
      if snapshot["speed_limit"] is None:
        break
    bound_ns = (shared.TOPIC_AGE_US["carStateSP"] + shared.RELAY_MAX_AGE_US) * 1000
    self.assertLess(rig.now - last_event, bound_ns + 50_000_000)
    self.assertEqual(snapshot, shared.empty_snapshot())  # the heartbeat came from the same, now expired, packet

  def test_drive_boundary_invalid_events_and_missing_advisor(self):
    rig = self.rig()
    card = Card([SIGN_FRAME])
    self.run_card(rig, card, 1)
    # A new drive starts: readings received before it are not drawn and not sent.
    rig.started_frame = rig.sm.frame + 1
    rig.started_mono = rig.now
    rig.next_device = 0
    sample = None
    while sample is None:
      sample = rig.frame()
    self.assertEqual(self.assert_parity(sample)["speed_limit"], None)
    # Unhealthy CAN marks carStateSP invalid: hidden on both.
    shown = self.run_card(rig, card, 1.5, valid=False)
    self.assertTrue(shown and all(s["speed_limit"] is None for s in shown))
    shown = self.run_card(rig, card, 1.5)
    self.assertEqual(shown[-1]["speed_limit"], 70)
    # No advisor: the phone shows nothing at all (whole-dashboard rule), never a reading the screen lacks.
    rig.advisor_alive = False
    last = None
    for _ in range(round(2 * SEC / FRAME_NS)):
      last = rig.frame([card.event(rig.now + FRAME_NS - DELIVERY_NS)]) or last
    self.assertEqual(last[0]["speed_limit"], 70)
    self.assert_parity(last, live=False)

  def test_card_display_fault_hides_both(self):
    class Boom(dict):
      def get(self, *args, **kwargs):
        raise RuntimeError("simulated decoder fault")

    rig = self.rig()
    card = Card([SIGN_FRAME])
    self.assertEqual(self.run_card(rig, card, 1)[-1]["speed_limit"], 70)
    with patch.object(chrysler_carstate, "SPEED_LIMIT_MPH", Boom()), \
         self.assertLogs("carlog", level="ERROR"):
      shown = self.run_card(rig, card, 1.5)
    self.assertTrue(card.ci.CS.display_failed)
    self.assertTrue(shown and all(s == {"units": "mph", "speed_limit": None, "diesel": []} for s in shown), shown)

  def test_randomized_messages(self):
    rng = random.Random(20261201)
    rig = self.rig()
    values = [0.0, -0.0, -1.0, 0.004, 0.31, 0.125, 1.0, 12.5, 24.2, 99.95, 100.0, 300.0, 1e6, 3.0e38,
              math.nan, math.inf, -math.inf]
    # 11.25 and 13.75 m/s are exactly 40.5 and 49.5 km/h: both sides must round them the screen's way (to even).
    signs = [mph * 0.44704 for mph in SPEED_LIMIT_MPH.values()] + [0.0, -5.0, math.nan, math.inf, 1e-30, 11.25, 13.75]
    counts = {"sign": 0, "rows": 0, "unknown": 0, "hidden": 0, "tie": 0}
    for _ in range(2000):
      cs = custom.CarStateSP.new_message(
        ramHudSpeedLimitValid=rng.random() < 0.7,
        ramHudSpeedLimit=rng.choice(signs + [rng.uniform(-1, 60)]),
        dieselSupported=rng.random() < 0.8, dpfRegenValid=rng.random() < 0.4, dpfRegenActive=rng.random() < 0.5)
      for field in DIESEL_FIELDS:
        setattr(cs, field, rng.choice(values + [rng.uniform(-1, 400)]))
        setattr(cs, field + "Valid", rng.random() < 0.5)
      rig.metric = rng.random() < 0.5
      age = rng.choice([0, rng.randrange(0, 150_000_000)])  # receive age at the send; the screen allows < 100 ms
      received = rig.now + PERIOD_NS - age
      rig.sm.update_msgs(received / SEC, [event("carStateSP", received - rng.randrange(0, 20_000_000),
                                                valid=rng.random() < 0.9, message=cs)])
      if rng.random() < 0.05:
        rig.started_frame = rig.sm.frame + 1
      sample = rig.frame(dt=PERIOD_NS)
      self.assertIsNotNone(sample)
      screen = self.assert_parity(sample)
      counts["sign"] += screen["speed_limit"] is not None
      counts["rows"] += len(screen["diesel"]) > 1
      counts["unknown"] += ["DPF regen", "Unknown"] in screen["diesel"]
      counts["hidden"] += screen["speed_limit"] is None and not screen["diesel"]
      counts["tie"] += rig.metric and screen["speed_limit"] in (40, 50) and cs.ramHudSpeedLimit in (11.25, 13.75)
    self.assertTrue(all(n > 100 for k, n in counts.items() if k != "tie"), counts)
    self.assertGreater(counts["tie"], 5, counts)
    self.assertEqual(sign_value(custom.CarStateSP.new_message(ramHudSpeedLimit=11.25, ramHudSpeedLimitValid=True), True), 40)


class FakeSubMasterParity(ParityChecks, unittest.TestCase):
  def make_sm(self):
    return FakeSubMaster()


@unittest.skipIf(messaging is None, "needs the native msgq module (an x86 overlay build)")
class NativeSubMasterParity(ParityChecks, unittest.TestCase):
  def make_sm(self):
    # Only the three services the producer reads. The UI itself subscribes to these already.
    return messaging.SubMaster(["deviceState", "carParams", "carStateSP"])


THREE_SHARED = os.environ.get("RAMPILOT_THREE_DASH_SHARED")


@unittest.skipUnless(THREE_SHARED, "set RAMPILOT_THREE_DASH_SHARED to the comma three's rampilot/dash/shared.py")
class ThreeDashboardReadsFourScreen(unittest.TestCase):
  """The comma three's dashboard combine accepts the four screen's packets (it ignores the display entry)."""
  def test_same_readings_through_the_three_consumer(self):
    spec = importlib.util.spec_from_file_location("three_dash_shared", THREE_SHARED)
    three = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(three)
    with validated(*SWITCHES):
      rig = Rig(self, FakeSubMaster(), dash_module=three)
      card = Card([SIGN_FRAME, REGEN_ON, LEVEL, ECONOMY, RANGE, FLOW, MOVING, RUNNING])
      snapshots = []
      for _ in range(round(7 * SEC / FRAME_NS)):
        sample = rig.frame([card.event(rig.now + FRAME_NS - DELIVERY_NS)])
        if sample is not None:
          snapshots.append(sample)
    screen, snapshot = snapshots[-1]
    self.assertFalse(snapshot["stale"])
    self.assertEqual(round(snapshot["speed_limit_mph"]), screen["speed_limit"])
    self.assertEqual(snapshot["regen"], "Active")
    four = dict(screen["diesel"])
    self.assertEqual(f"{snapshot['diesel']['fuel_us_gal']:.1f} US gal", four["Fuel est."])
    self.assertEqual(f"{snapshot['diesel']['average_mpg']:.1f} MPG", four["Average"])
    self.assertEqual(f"{snapshot['diesel']['range_mi']:.0f} mi", four["Range"])
    self.assertEqual(f"{snapshot['diesel']['def_pct']:.0f} %", four["DEF"])


if __name__ == "__main__":
  unittest.main()
