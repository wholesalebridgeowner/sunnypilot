"""Check the real MICI lane-event selection, message schema and alert priority on a host."""
import importlib
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cereal import car, custom, log
from openpilot.common.realtime import DT_CTRL
from openpilot.selfdrive.selfdrived import events
from openpilot.selfdrive.selfdrived.alertmanager import AlertManager
from openpilot.selfdrive.selfdrived.selfdrived import SelfdriveD
from openpilot.sunnypilot.selfdrive.selfdrived import events as sp
from openpilot.sunnypilot.selfdrive.selfdrived.events_base import AlertSize, AlertStatus, AudibleAlert, ET, Priority, VisualAlert
from openpilot.system.hardware import HARDWARE

RAM = "RAM_1500_5TH_GEN"
E = log.OnroadEvent.EventName
LCS = log.LaneChangeState
NOTICE = custom.OnroadEventSP.EventName.rampilotBlindSpotUnavailable
MISSING = "No Comma\nblind-spot data"


class ModelData(dict):
  frame: int


def alerts_for(*, frame=5000, phase=LCS.off, direction="left", platform=RAM, feed=False, occupied=False, extra=None, manager=None):
  cp = car.CarParams.new_message(carFingerprint=platform, enableBsm=feed)
  cs = car.CarState.new_message(leftBlindspot=occupied and direction == "left", rightBlindspot=occupied and direction == "right")
  model = log.ModelDataV2.new_message()
  model.meta.laneChangeState, model.meta.laneChangeDirection = phase, direction
  sm = ModelData(modelV2=model)
  sm.frame = frame
  control = SimpleNamespace(CP=cp, rampilot_bsm_off=sp.rampilot_bsm_unavailable(cp), sm=sm,
                            events=events.Events(), events_sp=sp.EventsSP(), AM=manager or AlertManager(),
                            enabled=True, personality=log.LongitudinalPersonality.standard, is_metric=False,
                            state_machine=SimpleNamespace(current_alert_types=[ET.PERMANENT, ET.WARNING], soft_disable_timer=0))
  SelfdriveD.update_lane_change_events(control, cs)
  if extra is not None:
    control.events.add(extra)
  SelfdriveD.update_alerts(control, cs)
  return control.AM.current_alert, control.events.names, control.events_sp


def load_tables():
  importlib.reload(sp)
  importlib.reload(events)


def restore_tables(saved):
  # Put the exact original module contents back. Reloading again would leave other test modules (test_state_machine
  # imports Events, ET and the EVENTS table by name) holding objects that the reloaded module no longer uses.
  for module, contents in saved.items():
    module.__dict__.clear()
    module.__dict__.update(contents)


class TestMiciBlindSpotAlerts(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    cls.addClassCleanup(restore_tables, {sp: dict(sp.__dict__), events: dict(events.__dict__)})
    cls.enterClassContext(patch.object(HARDWARE, "get_device_type", return_value="mici"))
    load_tables()

  def assert_silent(self, a):
    self.assertEqual((a.audible_alert, a.visual_alert, a.alert_status), (AudibleAlert.none, VisualAlert.none, AlertStatus.normal))

  def test_startup_scope_and_expiry(self):
    end = round(15 / DT_CTRL)
    for frame in (0, end - 1):
      a, _, extra = alerts_for(frame=frame)
      self.assertEqual(extra.names, [NOTICE])
      self.assertEqual((a.alert_text_1, a.alert_text_2), ("Check Mirrors", MISSING))
      self.assertEqual((a.priority, a.event_type), (Priority.LOWEST, ET.PERMANENT))
      self.assert_silent(a)
    self.assertEqual(alerts_for(frame=end)[2].names, [])
    for platform, feed in ((RAM, True), ("RAM_HD_5TH_GEN", False), ("CHRYSLER_PACIFICA_2018", False)):
      with self.subTest(platform=platform, feed=feed):
        self.assertEqual(alerts_for(frame=0, platform=platform, feed=feed)[2].names, [])

  def test_directions_keep_event_names_and_native_icons(self):
    for side, event in (("left", E.preLaneChangeLeft), ("right", E.preLaneChangeRight)):
      with self.subTest(side=side):
        title = f"Steer {side.title()}"
        a, stock, extra = alerts_for(phase=LCS.preLaneChange, direction=side)
        self.assertEqual(stock, [event])
        self.assertEqual(extra.names, [NOTICE])
        self.assertEqual((a.alert_text_1, a.alert_text_2), (title, MISSING))
        self.assertEqual(a.alert_type, f"preLaneChange{side.title()}/warning")
        self.assertEqual((a.priority, a.alert_size), (Priority.LOWER, AlertSize.mid))
        self.assert_silent(a)
        for platform, feed in ((RAM, True), ("RAM_HD_5TH_GEN", False)):
          normal, _, extra = alerts_for(phase=LCS.preLaneChange, direction=side, platform=platform, feed=feed)
          self.assertEqual((normal.alert_text_1, normal.alert_text_2, normal.priority), (title, "Confirm Lane Change", Priority.LOW))
          self.assertEqual(extra.names, [])
          self.assert_silent(normal)

  def test_startup_and_progress_alerts(self):
    manager = AlertManager()
    first = alerts_for(frame=0, extra=E.startup, manager=manager)[0]
    self.assertEqual(first.alert_type, "startup/permanent")
    for frame in range(1, first.duration + 1):
      self.assertEqual(alerts_for(frame=frame, manager=manager)[0].alert_type, first.alert_type)
    self.assertEqual(alerts_for(frame=first.duration + 1, manager=manager)[0].alert_text_1, "Check Mirrors")
    for phase, expected in ((LCS.laneChangeStarting, [NOTICE]), (LCS.laneChangeFinishing, [])):
      a, stock, extra = alerts_for(phase=phase)
      self.assertEqual((a.alert_text_1, stock, extra.names), ("Changing Lanes", [E.laneChange], expected))

  def test_occupied_lane_and_urgent_alerts(self):
    for direction in ("left", "right"):
      with self.subTest(direction=direction):
        for feed in (True, False):
          manager = AlertManager()
          alerts_for(phase=LCS.preLaneChange, direction=direction, feed=feed, manager=manager)
          blocked, stock, _ = alerts_for(frame=5001, phase=LCS.preLaneChange, direction=direction, feed=feed, occupied=True, manager=manager)
          self.assertEqual(stock, [E.laneChangeBlocked])
          self.assertEqual((blocked.alert_text_1, blocked.audible_alert), ("Car in Blindspot", AudibleAlert.prompt))
        for event, expected in ((E.fcw, AudibleAlert.warningSoft), (E.steerSaturated, AudibleAlert.promptRepeat)):
          manager = AlertManager()
          first = alerts_for(extra=event, manager=manager)[0]
          urgent = alerts_for(frame=5001, phase=LCS.preLaneChange, direction=direction, extra=event, manager=manager)[0]
          self.assertEqual((urgent.alert_type, urgent.audible_alert), (first.alert_type, expected))

  def test_schema_ordinals_and_wire_roundtrip(self):
    names = custom.OnroadEventSP.EventName.schema.enumerants
    self.assertEqual([names[k] for k in ("laneTurnRight", "speedLimitPreActive", "speedLimitActive", "speedLimitChanged",
                                         "speedLimitPending", "e2eChime", "rampilotBlindSpotUnavailable")], list(range(18, 25)))
    self.assertEqual(set(sp.EVENTS_SP[NOTICE]), {ET.PERMANENT})
    wrapper = custom.OnroadEventSP.new_message()
    wrapper.events = alerts_for(frame=0)[2].to_msg()
    with custom.OnroadEventSP.from_bytes(wrapper.to_bytes()) as loaded:
      self.assertEqual(loaded.events[0].name.raw, NOTICE)
      self.assertTrue(loaded.events[0].permanent)
      self.assertFalse(any((loaded.events[0].softDisable, loaded.events[0].noEntry, loaded.events[0].immediateDisable)))

  def test_native_layout_bounds(self):
    # MICI has 536x240 pixels, a 60 px side panel and an optional 104 px arrow.
    # The renderer draws body text only for titles of at most 16 characters.
    assets = Path(__file__).resolve().parents[2] / "assets/fonts"
    def atlas_width(font, line, size, spacing):
      parts = (assets / f"Inter-{font}.fnt").read_text().splitlines()
      advances = {int(m[1]):int(m[2]) for part in parts if (m := re.search(r"^char id=(\d+).*xadvance=(\d+)", part))}
      return sum(advances[ord(c)] * size / 200 for c in line.lower()) + (len(line) - 1) * spacing * size
    for direction in (None, "left", "right"):
      a = alerts_for(frame=0)[0] if direction is None else alerts_for(phase=LCS.preLaneChange, direction=direction)[0]
      width = 536 - 60 - 18 - (104 if direction else 0)
      self.assertLessEqual(len(a.alert_text_1), 16)
      title_size = (82 if len(a.alert_text_1) <= 12 else 70) - (10 if direction else 0)
      self.assertLessEqual(atlas_width("Bold", a.alert_text_1, title_size, -.02), width)
      body = a.alert_text_2.splitlines()
      for line in body:
        self.assertLessEqual(atlas_width("Regular", line, 36, .025), width)
      self.assertLess(title_size + len(body) * 36, 240)

  def test_other_display_preserves_full_size_prompt(self):
    with patch.object(sp, "IS_MICI", False):
      for side in ("left", "right"):
        a = alerts_for(phase=LCS.preLaneChange, direction=side)[0]
        standard = f"Steer {side.title()} to Start Lane Change Once Safe"
        self.assertEqual((a.alert_text_1, a.alert_text_2, a.alert_size), (sp.RAMPILOT_BSM_TITLE, standard, AlertSize.mid))
        b = alerts_for(phase=LCS.preLaneChange, direction=side, feed=True)[0]
        self.assertEqual((b.alert_text_1, b.alert_text_2, b.alert_size), (standard, "", AlertSize.small))
