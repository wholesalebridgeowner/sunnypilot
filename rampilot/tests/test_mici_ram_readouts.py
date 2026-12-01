import unittest

from cereal import custom
from openpilot.selfdrive.ui.sunnypilot.mici.onroad.ram_readouts import current_ram_message, diesel_rows, sign_value


class DisplayMessages(dict):
  def __init__(self):
    super().__init__(carStateSP=custom.CarStateSP.new_message())
    self.valid = {"carStateSP": True}
    self.seen = {"carStateSP": True}
    self.alive = {"carStateSP": True}
    self.recv_frame = {"carStateSP": 12}
    self.recv_time = {"carStateSP": 1.0}


class TestMiciRamReadouts(unittest.TestCase):
  def test_freshness_and_drive_boundary(self):
    sm = DisplayMessages()
    self.assertIs(current_ram_message(sm, 12, 1.099), sm["carStateSP"])
    for start, now in ((13, 1.0), (12, 1.11), (12, 0.9)):
      self.assertIsNone(current_ram_message(sm, start, now))
    for gate in (sm.seen, sm.alive, sm.valid):
      gate["carStateSP"] = False
      self.assertIsNone(current_ram_message(sm, 12, 1.0))
      gate["carStateSP"] = True

  def test_both_units_and_separate_speed_assist_value(self):
    msg = custom.CarStateSP.new_message(speedLimit=31.2928)
    self.assertIsNone(sign_value(msg, False))
    msg.ramHudSpeedLimitValid = True
    for bad in (0, -1, float("nan"), float("inf")):
      msg.ramHudSpeedLimit = bad
      self.assertIsNone(sign_value(msg, False))
    msg.ramHudSpeedLimit = 31.2928
    self.assertEqual(sign_value(msg, False), 70)
    self.assertEqual(sign_value(msg, True), 113)

  def test_empty_or_unverified_panel_and_regen(self):
    msg = custom.CarStateSP.new_message(dieselSupported=True, dpfRegenActive=True)
    self.assertEqual(diesel_rows(msg, False), [])
    msg.defPercentValid, msg.defPercent = True, 72
    self.assertEqual(diesel_rows(msg, False), [("DPF regen", "Unknown"), ("DEF", "72 %")])
    msg.defPercentValid, msg.dpfRegenValid = False, True
    self.assertEqual(diesel_rows(msg, True), [("DPF regen", "Active")])
    msg.dpfRegenActive = False
    self.assertEqual(diesel_rows(msg, True), [("DPF regen", "Inactive")])
    msg.dieselSupported = False
    self.assertEqual(diesel_rows(msg, False), [])
    self.assertEqual(diesel_rows(None, False), [])

  def test_fuel_and_distance_conversions(self):
    msg = custom.CarStateSP.new_message(dieselSupported=True)
    values = {"fuelRemainingUsGal": 12.5, "avgFuelEconomyUsMpg": 24.2, "instantFuelEconomyUsMpg": 26.1,
              "idleFuelUsGalPerHour": 0.31, "rangeMiles": 300, "defPercent": 72}
    for field, value in values.items():
      setattr(msg, field, value)
      setattr(msg, field + "Valid", True)
    self.assertEqual([v for _, v in diesel_rows(msg, False)], ["Unknown", "12.5 US gal", "24.2 MPG", "26.1 MPG", "0.31 gal/h", "300 mi", "72 %"])
    self.assertEqual([v for _, v in diesel_rows(msg, True)], ["Unknown", "47.3 L", "9.7 L/100 km", "9.0 L/100 km", "1.17 L/h", "483 km", "72 %"])
    msg.avgFuelEconomyUsMpg = 0
    msg.fuelRemainingUsGal = float("nan")
    self.assertNotIn("Average", dict(diesel_rows(msg, True)))
    self.assertEqual(dict(diesel_rows(msg, False))["Average"], "0.0 MPG")
    self.assertNotIn("Fuel est.", dict(diesel_rows(msg, True)))
