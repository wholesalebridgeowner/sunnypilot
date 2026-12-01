"""RamPilot: the comma four screen's phone-dashboard producer (selfdrive/ui/sunnypilot/screen_dashboard.py).

Rate limit, nonblocking sends, silence without the dashboard, no new subscriptions, endpoint checks and the
packet format the comma three's dashboard also reads."""
import ast
import importlib.util
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch

from cereal import custom
from openpilot.selfdrive.ui.sunnypilot import screen_dashboard as producer
from openpilot.selfdrive.ui.sunnypilot.mici.onroad.ram_readouts import current_ram_message
from rampilot.tests.screen_helpers import UI_SERVICES, FakeSubMaster, event

ROOT = Path(__file__).resolve().parents[2]
SEC = 1_000_000_000
FRAME_NS = 16_666_667  # the four's 60 Hz UI loop
T0 = 50 * SEC


def drive(sm, now_ns, started=True, bsm=True, sign=31.2928, **diesel):
  """Fresh deviceState, carParams and carStateSP as the UI's SubMaster receives them at now_ns."""
  cs = custom.CarStateSP.new_message(ramHudSpeedLimit=sign, ramHudSpeedLimitValid=sign is not None and sign > 0,
                                     dieselSupported=bool(diesel))
  for field, value in diesel.items():
    if field == "dpfRegenActive":
      cs.dpfRegenActive, cs.dpfRegenValid = value, True
    else:
      setattr(cs, field, value)
      setattr(cs, field + "Valid", True)
  sm.update_msgs(now_ns / SEC, [
    event("deviceState", now_ns - 2_000_000, started=started, startedMonoTime=T0 - 5 * SEC),
    event("carParams", now_ns - 3_000_000, enableBsm=bsm),
    event("carStateSP", now_ns - 1_000_000, message=cs),
  ])


class Relay:
  """The dashboard side of the relay: an owner-only directory with a bound screen.sock."""
  def __init__(self, test, mode=0o700):
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    self.directory = Path(tmp.name) / "relay"
    self.directory.mkdir(mode=mode)
    self.directory.chmod(mode)
    self.receiver = test.enterContext(socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM))
    self.receiver.bind(str(self.directory / "screen.sock"))
    self.receiver.setblocking(False)

  def drain(self):
    packets = []
    while True:
      try:
        packets.append(json.loads(self.receiver.recv(8192)))
      except BlockingIOError:
        return packets


class Clock:
  def __init__(self, now=T0):
    self.now = now

  def __call__(self):
    return self.now


class ProducerTests(unittest.TestCase):
  def setUp(self):
    self.sm = FakeSubMaster()
    self.clock = Clock()
    drive(self.sm, self.clock.now)

  def dashboard(self, directory):
    return producer.ScreenDashboard(str(directory), clock=self.clock)

  def test_at_most_two_packets_per_second_at_the_ui_frame_rate(self):
    relay = Relay(self)
    dash = self.dashboard(relay.directory)
    sent_at = []
    for _ in range(3 * 60):
      before = dash.next_send
      dash.publish(self.sm, 0, False)
      if dash.next_send != before:
        sent_at.append(self.clock.now)
      self.clock.now += FRAME_NS
    packets = relay.drain()
    self.assertEqual(len(packets), 6)
    self.assertEqual([p["at_us"] for p in packets], [t // 1000 for t in sent_at])
    self.assertTrue(all(b - a >= producer.PERIOD_NS for a, b in zip(sent_at, sent_at[1:], strict=False)))

  def test_off_cycle_frames_do_no_system_calls_or_message_reads(self):
    relay = Relay(self)
    dash = self.dashboard(relay.directory)
    dash.publish(self.sm, 0, False)
    self.sm.reads.clear()
    with patch.object(producer.os, "lstat", side_effect=AssertionError("lstat between sends")), \
         patch.object(producer, "build_packet", side_effect=AssertionError("packet between sends")):
      start = time.perf_counter()
      for _ in range(10_000):
        self.clock.now += 1_000  # stays inside the 0.5 s period
        dash.publish(self.sm, 0, False)
      elapsed = time.perf_counter() - start
    self.assertEqual(self.sm.reads, set())
    self.assertLess(elapsed / 10_000, 50e-6)  # generous bound for a loaded test machine

  def test_full_or_dead_receiver_never_blocks(self):
    relay = Relay(self)
    dash = self.dashboard(relay.directory)
    slowest, calls = [0.], 3000

    def flood():
      for _ in range(calls):
        start = time.perf_counter()
        dash.publish(self.sm, 0, False)
        slowest[0] = max(slowest[0], time.perf_counter() - start)
        self.clock.now += producer.PERIOD_NS
    worker = threading.Thread(target=flood, daemon=True)
    worker.start()
    worker.join(timeout=20)
    self.assertFalse(worker.is_alive(), "a send blocked on the full receive queue")
    self.assertFalse(dash.endpoint.sock.getblocking())
    slowest = slowest[0]
    received = len(relay.drain())
    self.assertGreater(received, 0)
    self.assertLess(received, calls)  # the receive queue filled; sends were dropped, not waited on
    self.assertLess(slowest, 0.05)
    relay.receiver.close()  # socket path remains, nobody bound: ECONNREFUSED
    for _ in range(3):
      dash.publish(self.sm, 0, False)
      self.clock.now += producer.PERIOD_NS

  def test_missing_dashboard_directory_is_silent(self):
    with tempfile.TemporaryDirectory() as tmp:
      missing = Path(tmp) / "rampilot-dash-test"
      dash = self.dashboard(missing)
      with patch.object(producer.socket, "socket", side_effect=AssertionError("socket without a dashboard")), \
           patch.object(producer, "build_packet", side_effect=AssertionError("packet without a dashboard")):
        for _ in range(5):
          dash.publish(self.sm, 0, False)
          self.clock.now += producer.PERIOD_NS
      self.assertFalse(missing.exists())
      self.assertIsNone(dash.endpoint.sock)
      self.assertEqual(os.listdir(tmp), [])

  def test_default_directory_is_the_owner_only_relay_path(self):
    self.assertEqual(producer.ScreenEndpoint().directory, f"/dev/shm/rampilot-dash-{os.geteuid()}")

  def test_untrusted_directory_or_endpoint_gets_nothing(self):
    relay = Relay(self, mode=0o755)
    self.dashboard(relay.directory).publish(self.sm, 0, False)
    self.assertEqual(relay.drain(), [])

    relay = Relay(self)
    other = Relay(self)
    (relay.directory / "screen.sock").unlink()
    (relay.directory / "screen.sock").symlink_to(other.directory / "screen.sock")
    self.dashboard(relay.directory).publish(self.sm, 0, False)
    self.assertEqual(other.drain(), [])

    (relay.directory / "screen.sock").unlink()
    (relay.directory / "screen.sock").write_bytes(b"")
    self.dashboard(relay.directory).publish(self.sm, 0, False)

    holder = tempfile.TemporaryDirectory()
    self.addCleanup(holder.cleanup)
    linked = Path(holder.name) / "link"
    linked.symlink_to(other.directory, target_is_directory=True)
    self.dashboard(linked).publish(self.sm, 0, False)
    self.assertEqual(other.drain(), [])

  def test_replaced_endpoint_is_pinned_again(self):
    relay = Relay(self)
    dash = self.dashboard(relay.directory)
    dash.publish(self.sm, 0, False)
    self.assertEqual(len(relay.drain()), 1)
    first_fd = dash.endpoint.peer_fd
    relay.receiver.close()
    (relay.directory / "screen.sock").unlink()
    replacement = self.enterContext(socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM))
    replacement.bind(str(relay.directory / "screen.sock"))
    replacement.setblocking(False)
    self.clock.now += producer.PERIOD_NS
    drive(self.sm, self.clock.now)
    dash.publish(self.sm, 0, False)
    self.assertEqual(json.loads(replacement.recv(8192))["source"], "screen")
    self.assertNotEqual(dash.endpoint.peer_id, None)
    with self.assertRaises(OSError):
      os.fstat(first_fd)  # the old pin was released

  def test_packet_format_matches_the_comma_three_relay(self):
    relay = Relay(self)
    dash = self.dashboard(relay.directory)
    dash.publish(self.sm, 0, True)
    (packet,) = relay.drain()
    now_us = self.clock.now // 1000
    sp = self.sm["carStateSP"]
    self.assertEqual(packet, {"v": 1, "source": "screen", "at_us": now_us, "fields": {
      "deviceState": [now_us - 2000, True, (T0 - 5 * SEC) // 1000],
      "carParams": [now_us - 3000, True],
      "carStateSP": [now_us - 1000, sp.ramHudSpeedLimit, None, {}],
      "display": [now_us, True],
    }})
    self.assertIsInstance(packet["fields"]["carStateSP"][1], float)

  def test_carstatesp_follows_the_screen_rule(self):
    relay = Relay(self)
    dash = self.dashboard(relay.directory)

    def sent(started_frame=0):
      dash.publish(self.sm, started_frame, False)
      self.clock.now += producer.PERIOD_NS
      (packet,) = relay.drain()
      return packet["fields"]

    def screen_draws(started_frame=0):
      return current_ram_message(self.sm, started_frame, self.clock.now / SEC) is not None

    self.assertTrue(screen_draws())
    self.assertIn("carStateSP", sent())
    # Not refreshed for more than 100 ms of the UI's receive clock: hidden on the screen and left out.
    self.sm.update_msgs(self.clock.now / SEC, [])
    self.assertFalse(screen_draws())
    self.assertNotIn("carStateSP", sent())
    # A reading from before this drive started.
    drive(self.sm, self.clock.now)
    self.assertFalse(screen_draws(self.sm.frame + 1))
    self.assertNotIn("carStateSP", sent(self.sm.frame + 1))
    # Invalid event.
    cs = custom.CarStateSP.new_message(ramHudSpeedLimit=31.2928, ramHudSpeedLimitValid=True)
    self.sm.update_msgs(self.clock.now / SEC, [event("carStateSP", self.clock.now, valid=False, message=cs)])
    self.assertFalse(screen_draws())
    self.assertNotIn("carStateSP", sent())

  def test_diesel_row_carries_only_validated_values(self):
    relay = Relay(self)
    drive(self.sm, self.clock.now, sign=0., fuelRemainingUsGal=12.5, defPercent=72., rangeMiles=float("nan"),
          avgFuelEconomyUsMpg=-1., dpfRegenActive=True)
    cs = self.sm.data["carStateSP"]
    self.assertTrue(cs.rangeMilesValid and cs.avgFuelEconomyUsMpgValid)
    self.dashboard(relay.directory).publish(self.sm, 0, False)
    (packet,) = relay.drain()
    self.assertEqual(packet["fields"]["carStateSP"][1:], [None, True, {"fuel_us_gal": 12.5, "def_pct": 72.0}])

  def test_stale_heartbeat_and_startup_configuration_are_left_out(self):
    relay = Relay(self)
    dash = self.dashboard(relay.directory)
    self.clock.now += producer.DEVICE_STATE_MAX_AGE_NS
    self.sm.update_msgs(self.clock.now / SEC, [])
    dash.publish(self.sm, 0, False)
    (packet,) = relay.drain()
    self.assertEqual(set(packet["fields"]), {"carParams", "display"})
    self.clock.now += producer.CAR_PARAMS_MAX_AGE_NS
    self.sm.update_msgs(self.clock.now / SEC, [])
    dash.publish(self.sm, 0, False)
    (packet,) = relay.drain()
    self.assertEqual(set(packet["fields"]), {"display"})

  def test_a_producer_fault_turns_the_feed_off_logged_once(self):
    relay = Relay(self)
    dash = self.dashboard(relay.directory)
    logged = []
    with patch.object(producer, "_log_failure", lambda: logged.append(1)):
      with patch.object(producer, "build_packet", side_effect=RuntimeError("unexpected")):
        self.assertIsNone(dash.publish(self.sm, 0, False))
      self.assertTrue(dash.failed)
      self.assertIsNone(dash.endpoint.sock)
      self.assertEqual(dash.endpoint.peer_fd, -1)
      # Later frames: no retry, no system calls, no message reads, no new log.
      self.sm.reads.clear()
      with patch.object(producer.os, "lstat", side_effect=AssertionError("lstat after the fault")):
        for _ in range(5):
          self.clock.now += producer.PERIOD_NS
          dash.publish(self.sm, 0, False)
    self.assertEqual(logged, [1])
    self.assertEqual(self.sm.reads, set())
    self.assertEqual(relay.drain(), [])

  def test_a_broken_clock_or_message_cannot_raise(self):
    dash = producer.ScreenDashboard(str(Relay(self).directory), clock=lambda: 1 / 0)
    with patch.object(producer, "_log_failure", lambda: None):
      dash.publish(self.sm, 0, False)
      self.assertTrue(dash.failed)
      relay = Relay(self)
      dash = self.dashboard(relay.directory)
      dash.publish(object(), 0, False)  # no SubMaster attributes at all
      self.assertTrue(dash.failed)
    self.assertEqual(relay.drain(), [])


class UiLoopIsolationTests(unittest.TestCase):
  """Load sunnypilot's UIStateSP (selfdrive/ui/sunnypilot/ui_state.py) with stand-ins for raylib-era UI modules and
  run its per-frame update() with the feed missing, faulting and working."""

  def load(self, feed_importable=True):
    calls = []

    class Params:
      def get_bool(self, *args, **kwargs):
        return False

    class SunnylinkState:
      def start(self):
        calls.append("sunnylink start")

      def stop(self):
        calls.append("sunnylink stop")

    stubs = {
      "openpilot.common.params": types.SimpleNamespace(Params=Params),
      "openpilot.selfdrive.ui.sunnypilot.layouts.settings.display": types.SimpleNamespace(
        OnroadBrightness=types.SimpleNamespace(AUTO=0, AUTO_DARK=1, SCREEN_OFF=2)),
      "openpilot.sunnypilot.sunnylink.sunnylink_state": types.SimpleNamespace(SunnylinkState=SunnylinkState),
      "openpilot.system.ui.lib.application": types.SimpleNamespace(gui_app=types.SimpleNamespace(target_fps=60)),
      "openpilot.common.swaglog": types.SimpleNamespace(cloudlog=types.SimpleNamespace(
        exception=lambda *a, **k: calls.append("logged"))),
    }
    if "cereal.messaging" not in sys.modules:
      stubs["cereal.messaging"] = types.SimpleNamespace(log_from_bytes=None)
    if not feed_importable:
      stubs["openpilot.selfdrive.ui.sunnypilot.screen_dashboard"] = None  # ImportError on import
    with patch.dict(sys.modules, stubs):
      spec = importlib.util.spec_from_file_location("rampilot_test_sp_ui_state", ROOT / "selfdrive/ui/sunnypilot/ui_state.py")
      module = importlib.util.module_from_spec(spec)
      spec.loader.exec_module(module)
      ui = module.UIStateSP()
    return module, ui, calls

  def frame(self, ui, sm, metric=False):
    ui.sm, ui.started_frame, ui.is_metric = sm, 0, metric
    self.assertIsNone(ui.update())

  def test_feed_that_cannot_be_imported_leaves_the_screen_running(self):
    module, ui, calls = self.load(feed_importable=False)
    self.assertIsNone(module.screen_dashboard)
    self.assertEqual(calls, ["logged"])
    self.frame(ui, FakeSubMaster())
    self.assertEqual(calls, ["logged", "sunnylink stop"])

  def test_feed_fault_inside_the_ui_frame_is_contained(self):
    module, ui, calls = self.load()
    relay = Relay(self)
    clock = Clock()
    module.screen_dashboard = producer.ScreenDashboard(str(relay.directory), clock=clock)
    with patch.object(producer, "_log_failure", lambda: calls.append("feed logged")):
      self.frame(ui, object())  # a SubMaster stand-in with nothing on it
      clock.now += producer.PERIOD_NS
      self.frame(ui, object())
    self.assertEqual(calls, ["sunnylink stop", "feed logged", "sunnylink stop"])
    self.assertTrue(module.screen_dashboard.failed)
    self.assertEqual(relay.drain(), [])

  def test_working_feed_sends_the_frames_state(self):
    module, ui, calls = self.load()
    relay = Relay(self)
    module.screen_dashboard = producer.ScreenDashboard(str(relay.directory), clock=Clock())
    sm = FakeSubMaster()
    drive(sm, T0)
    self.frame(ui, sm, metric=True)
    (packet,) = relay.drain()
    self.assertEqual(packet["fields"]["display"], [T0 // 1000, True])
    self.assertIn("carStateSP", packet["fields"])
    self.assertEqual(calls, ["sunnylink stop"])


def string_list(node):
  return [elt.value for elt in node.elts]


class SubscriptionTests(unittest.TestCase):
  def test_producer_uses_only_the_uis_existing_subscriptions(self):
    sm = FakeSubMaster()
    drive(sm, T0)
    sm.reads.clear()
    with tempfile.TemporaryDirectory() as tmp:
      directory = Path(tmp) / "relay"
      directory.mkdir(mode=0o700)
      with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
        receiver.bind(str(directory / "screen.sock"))
        receiver.settimeout(2.0)  # a missing packet fails the test instead of hanging it
        producer.ScreenDashboard(str(directory), clock=lambda: T0).publish(sm, 0, False)
        self.assertTrue(receiver.recv(8192))
    self.assertEqual(sm.reads, {"deviceState", "carParams", "carStateSP"})
    self.assertTrue(sm.reads <= set(UI_SERVICES))

  def test_no_messaging_objects_or_params_in_the_producer(self):
    source = (ROOT / "selfdrive/ui/sunnypilot/screen_dashboard.py").read_text(encoding="utf-8")
    names = {n.id for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Name)} | \
            {n.attr for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Attribute)}
    modules = {a.name for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.Import, ast.ImportFrom))
               for a in n.names} | {n.module for n in ast.walk(ast.parse(source)) if isinstance(n, ast.ImportFrom)}
    for forbidden in ("SubMaster", "PubMaster", "sub_sock", "pub_sock", "Poller", "Params", "put", "put_bool"):
      self.assertNotIn(forbidden, names)
    for forbidden in ("cereal", "cereal.messaging", "msgq", "openpilot.common.params"):
      self.assertNotIn(forbidden, modules)

  def test_ui_subscription_list_is_unchanged(self):
    tree = ast.parse((ROOT / "selfdrive/ui/ui_state.py").read_text(encoding="utf-8"))
    call = next(n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "SubMaster")
    base = string_list(call.args[0].left)
    sp_tree = ast.parse((ROOT / "selfdrive/ui/sunnypilot/ui_state.py").read_text(encoding="utf-8"))
    ext = next(n.value for n in ast.walk(sp_tree) if isinstance(n, ast.Assign) and
               getattr(n.targets[0], "attr", "") == "sm_services_ext")
    self.assertEqual(base + string_list(ext), UI_SERVICES)
    subscriptions = [n for t in (tree, sp_tree) for n in ast.walk(t)
                     if isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) in ("SubMaster", "sub_sock")]
    self.assertEqual(len(subscriptions), 1)

  def test_ui_loop_hook_passes_the_screens_own_state(self):
    tree = ast.parse((ROOT / "selfdrive/ui/sunnypilot/ui_state.py").read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "UIStateSP")
    update = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "update")
    # Last in UIStateSP.update, after sunnypilot's own work, and skipped if the feed could not be imported.
    self.assertEqual(ast.unparse(update.body[-1]), "if screen_dashboard is not None:\n"
                                                   "    screen_dashboard.publish(self.sm, self.started_frame, self.is_metric)")
    guarded = [n for n in tree.body if isinstance(n, ast.Try) and
               any(isinstance(s, ast.ImportFrom) and s.module.endswith("screen_dashboard") for s in n.body)]
    self.assertEqual(len(guarded), 1)
    self.assertEqual([ast.unparse(h.type) for h in guarded[0].handlers], ["Exception"])
    self.assertFalse([n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module.endswith("screen_dashboard")])
    # UIState.update runs it right after sm.update(0) and the started_frame bookkeeping, before rendering.
    ui_tree = ast.parse((ROOT / "selfdrive/ui/ui_state.py").read_text(encoding="utf-8"))
    ui_cls = next(n for n in ui_tree.body if isinstance(n, ast.ClassDef) and n.name == "UIState")
    ui_update = next(n for n in ui_cls.body if isinstance(n, ast.FunctionDef) and n.name == "update")
    calls = [ast.unparse(s) for s in ui_update.body]
    self.assertLess(calls.index("self.sm.update(0)"), calls.index("self._update_status()"))
    self.assertLess(calls.index("self._update_status()"), calls.index("UIStateSP.update(self)"))


if __name__ == "__main__":
  unittest.main()
