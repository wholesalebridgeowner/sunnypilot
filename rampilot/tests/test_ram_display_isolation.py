"""The Ram readouts (speed-limit sign, EcoDiesel panel) are display-only. A failure in them never stops card, whose
carState drives steering, and never crash-loops the comma four's screen: the readouts clear and stay off."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from opendbc.car.chrysler import carstate as chrysler_carstate
from opendbc.car.chrysler.interface import CarInterface
from opendbc.car.chrysler.values import CAR

ADDRESS = 0x265
SIGN = bytes.fromhex("0000000a000ec2ff")   # 70 mph
T0 = 10_000_000_000
ROOT = Path(__file__).resolve().parents[2]


def interface():
  params = CarInterface.get_non_essential_params(CAR.RAM_1500_5TH_GEN)
  return CarInterface(params, CarInterface.get_non_essential_params_sp(params, CAR.RAM_1500_5TH_GEN))


class Boom(dict):
  def get(self, *args, **kwargs):
    raise RuntimeError("simulated decoder fault")


class BrokenDiesel:
  addresses = ()

  def observe(self, *args):
    raise RuntimeError("simulated diesel fault")

  def publish(self, ret, now):
    ret.ramHudSpeedLimit = 99.0   # a partial write before the fault must not reach carStateSP
    raise RuntimeError("simulated diesel fault")


class CarStateIsolationTests(unittest.TestCase):
  def test_a_decoding_fault_clears_the_sign_and_card_carries_on(self):
    ci = interface()
    _, fresh = ci.update([(T0, [(ADDRESS, SIGN, 0)])], now_nanos=T0)
    self.assertTrue(fresh.ramHudSpeedLimitValid)
    with patch.object(chrysler_carstate, "SPEED_LIMIT_MPH", Boom()), self.assertLogs("carlog", level="ERROR") as logs:
      cs, state = ci.update([(T0 + 1, [(ADDRESS, SIGN, 0)])], now_nanos=T0 + 1)
    self.assertIn("display decoding failed", "\n".join(logs.output))
    self.assertFalse(state.ramHudSpeedLimitValid)
    self.assertEqual(state.ramHudSpeedLimit, 0.0)
    self.assertIsNone(ci.CS.observe_can)
    self.assertIsNotNone(cs)
    for k in range(2, 5):                                      # stays off for the drive, card keeps running
      _, later = ci.update([(T0 + k, [(ADDRESS, SIGN, 0)])], now_nanos=T0 + k)
      self.assertFalse(later.ramHudSpeedLimitValid)

  def test_a_publishing_fault_returns_a_blank_car_state_sp(self):
    ci = interface()
    ci.update([(T0, [(ADDRESS, SIGN, 0)])], now_nanos=T0)
    ci.CS.diesel = BrokenDiesel()
    with self.assertLogs("carlog", level="ERROR") as logs:
      _, state = ci.update([(T0 + 1, [(ADDRESS, SIGN, 0)])], now_nanos=T0 + 1)
    self.assertIn("display publishing failed", "\n".join(logs.output))
    self.assertFalse(state.ramHudSpeedLimitValid)
    self.assertEqual(state.ramHudSpeedLimit, 0.0)
    self.assertTrue(ci.CS.display_failed)

  def test_without_faults_nothing_changes(self):
    ci = interface()
    _, state = ci.update([(T0, [(ADDRESS, SIGN, 0)])], now_nanos=T0)
    self.assertTrue(state.ramHudSpeedLimitValid)
    self.assertFalse(ci.CS.display_failed)
    self.assertIsNotNone(ci.CS.observe_can)


class ScreenIsolationTests(unittest.TestCase):
  """Load the comma four's MICI HUD renderer with stand-ins for raylib and the UI base classes (raylib is not needed
  to check that a readout fault leaves the stock HUD and blind-spot drawing running and hides the readouts)."""

  def load(self, fault):
    calls = []
    rl = types.ModuleType("pyray")
    rl.Rectangle = lambda *a: a
    rl.Color = lambda *a: a
    rl.Vector2 = lambda *a: a
    for name in ("draw_rectangle_rounded", "draw_rectangle_rounded_lines_ex", "draw_text_ex", "draw_circle"):
      setattr(rl, name, lambda *a, _n=name: calls.append(_n))
    rl.RED = rl.WHITE = rl.BLACK = rl.LIGHTGRAY = None

    class HudRenderer:
      _can_draw_top_icons = True
      _font_semi_bold = None

      def __init__(self):
        pass

      def _update_state(self):
        pass

      def _render(self, rect):
        calls.append("stock hud")

    class BlindSpotIndicators:
      detected = False

      def update(self):
        pass

      def render(self, rect):
        calls.append("blind spot")

    def current_ram_message(*args):
      if fault:
        raise RuntimeError("simulated readout fault")
      return None

    stubs = {
      "pyray": rl,
      "openpilot.selfdrive.ui.mici.onroad.hud_renderer": types.SimpleNamespace(HudRenderer=HudRenderer),
      "openpilot.selfdrive.ui.sunnypilot.onroad.blind_spot_indicators": types.SimpleNamespace(BlindSpotIndicators=BlindSpotIndicators),
      "openpilot.selfdrive.ui.sunnypilot.mici.onroad.ram_readouts": types.SimpleNamespace(
        current_ram_message=current_ram_message, diesel_rows=lambda *a: [], sign_value=lambda *a: None),
      "openpilot.selfdrive.ui.ui_state": types.SimpleNamespace(ui_state=types.SimpleNamespace(
        sm={"carState": types.SimpleNamespace(gearShifter="drive")}, started_frame=0, is_metric=False)),
      "openpilot.system.ui.lib.text_measure": types.SimpleNamespace(measure_text_cached=lambda *a: types.SimpleNamespace(x=0)),
      "openpilot.common.swaglog": types.SimpleNamespace(cloudlog=types.SimpleNamespace(exception=lambda *a, **k: calls.append("logged"))),
    }
    path = ROOT / "selfdrive" / "ui" / "sunnypilot" / "mici" / "onroad" / "hud_renderer.py"
    with patch.dict(sys.modules, stubs):
      spec = importlib.util.spec_from_file_location("rampilot_test_hud_renderer", path)
      module = importlib.util.module_from_spec(spec)
      spec.loader.exec_module(module)
    return module.HudRendererSP(), calls

  def test_a_readout_fault_hides_the_readouts_and_the_screen_keeps_drawing(self):
    hud, calls = self.load(fault=True)
    hud._render(None)
    self.assertEqual(calls, ["stock hud", "blind spot", "logged"])
    self.assertTrue(hud._ram_readouts_failed)
    calls.clear()
    hud._render(None)                                          # next frame: stock drawing only, no retry, no new log
    self.assertEqual(calls, ["stock hud", "blind spot"])

  def test_without_a_fault_the_readouts_stay_on(self):
    hud, calls = self.load(fault=False)
    hud._render(None)
    self.assertEqual(calls, ["stock hud", "blind spot"])
    self.assertFalse(hud._ram_readouts_failed)


if __name__ == "__main__":
  unittest.main()
