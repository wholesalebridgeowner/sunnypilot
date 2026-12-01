import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from rampilot.dash import server, shared


class SharedTests(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.directory = Path(tmp.name)
    self.now = 100_000_000
    self.source = self.enterContext(shared.SharedSource(self.directory, lambda: self.now))
    self.sender = self.enterContext(socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM))
    # The advisor packet is the comma three's, unchanged.
    self.advisor = {"carState": [self.now, 30., 32.], "carControl": [self.now, True],
                    "controlsState": [self.now, False], "drivingModelData": [self.now, "off"]}
    self.screen = {"deviceState": [self.now, True, self.now - 5_000_000], "carParams": [self.now, True],
                   "carStateSP": [self.now, 31.2928, None, {}], "display": [self.now, False]}

  def send(self, who, fields, stamp=None):
    packet = {"v": 1, "source": who, "at_us": self.now if stamp is None else stamp, "fields": fields}
    self.sender.sendto(json.dumps(packet).encode(), str(self.directory / (who + ".sock")))

  def both(self):
    self.send("screen", self.screen)
    self.send("advisor", self.advisor)
    return self.source.snapshot()

  def fresh(self, dt=1):
    """Advance time and restamp every row, as the next 2 Hz packets from both producers would."""
    self.now += dt
    for row in [*self.screen.values(), *self.advisor.values()]:
      if isinstance(row, list) and row:
        row[0] = self.now
    return self.both()

  def test_real_datagrams_and_source_expiry(self):
    self.assertEqual(self.source.snapshot(), shared.empty_snapshot())
    row = self.both()
    self.assertEqual((row["units"], row["speed"], row["set_speed"], row["speed_limit"]), ("mph", 67, 72, 70))
    self.assertEqual(row["steering_limited"], False)
    self.assertEqual(row["diesel"], [])
    self.now += shared.RELAY_MAX_AGE_US
    self.assertEqual(self.source.snapshot(), shared.empty_snapshot())

  def test_the_four_advisor_ports_own_datagram(self):
    # Byte-for-byte the expected output in the advisor port's test_four_compat.py (comma three format).
    self.now = 50_000_000
    advisor = (b'{"v":1,"source":"advisor","at_us":50000000,"fields":{"carState":[49990000,25.0,26.0],'
               b'"carControl":[49990000,true],"controlsState":[49990000,true],'
               b'"drivingModelData":[49960000,"preLaneChange"]}}')
    self.screen = {"deviceState": [self.now, True, 45_000_000], "display": [self.now, False]}
    self.send("screen", self.screen)
    self.sender.sendto(advisor, str(self.directory / "advisor.sock"))
    row = self.source.snapshot()
    self.assertEqual((row["stale"], row["units"], row["speed"], row["set_speed"]), (False, "mph", 56, 58))
    self.assertEqual((row["steering_active"], row["steering_limited"], row["lane_change"]), (True, True, "preLaneChange"))

  def test_metric_display_converts_every_speed(self):
    self.screen["display"][1] = True
    row = self.both()
    self.assertEqual((row["units"], row["speed"], row["set_speed"], row["speed_limit"]), ("km/h", 108, 115, 113))

  def test_comma_three_screen_packet_keeps_us_units(self):
    for display in (None, [self.now], [self.now, 1], [self.now, "true"], ["x", True], {"metric": True}):
      with self.subTest(display=display):
        if display is None:
          self.screen.pop("display", None)
        else:
          self.screen["display"] = display
        self.now += 1
        for row in (self.screen["deviceState"], self.screen["carParams"], self.screen["carStateSP"], self.advisor["carState"]):
          row[0] = self.now
        row = self.both()
        self.assertEqual((row["units"], row["speed_limit"]), ("mph", 70))

  def test_partial_source_and_old_envelopes(self):
    self.both()
    self.now += 200_000
    self.advisor["carState"][0] = self.now
    self.send("advisor", self.advisor)
    self.send("screen", self.screen)
    row = self.source.snapshot()
    self.assertFalse(row["stale"])
    self.assertIsNone(row["steering_active"])
    self.assertIsNone(row["speed_limit"])
    self.assertEqual(row["diesel"], [])
    self.assertIs(row["blindspot_available"], True)

  def test_screen_age_bound_allows_delivery_delay(self):
    # The producer includes carStateSP only when the screen draws it. Queue delivery can make the event older than
    # the screen's 100 ms receive-age rule. The event bound is 200 ms.
    self.screen["carStateSP"][0] = self.now - 199_999
    self.assertEqual(self.both()["speed_limit"], 70)
    self.now += 1
    self.screen["carStateSP"][0] = self.now - 200_000
    self.screen["deviceState"][0] = self.advisor["carState"][0] = self.now
    self.assertIsNone(self.both()["speed_limit"])

  def test_drive_boundary_and_reordered_packet(self):
    self.both()
    self.now += 1
    self.screen = {"deviceState": [self.now, True, self.now]}
    self.send("screen", self.screen)
    self.assertEqual(self.source.snapshot(), shared.empty_snapshot())
    self.now += 1
    self.advisor["carState"] = [self.now, 15, None]
    self.send("advisor", self.advisor)
    self.assertFalse(self.source.snapshot()["stale"])
    self.send("advisor", {}, stamp=self.now - 1)
    row = self.source.snapshot()
    self.assertEqual(row["speed"], round(15 * shared.MPH_PER_MS))
    self.assertIsNone(row["set_speed"])
    self.assertIsNone(row["steering_active"])
    self.assertIsNone(row["blindspot_available"])

  def test_expired_startup_configuration_clears_while_rest_is_fresh(self):
    self.screen["deviceState"][2] = 1
    self.screen["carParams"][0] = self.now - shared.TOPIC_AGE_US["carParams"]
    row = self.both()
    self.assertFalse(row["stale"])
    self.assertIsNone(row["blindspot_available"])

  def test_diesel_rows_follow_the_screen_and_clear_with_their_source(self):
    self.screen["carStateSP"][2:] = [True, {"fuel_us_gal": 15.}]
    row = self.both()
    self.assertEqual(row["diesel"], [["DPF regen", "Active"], ["Fuel est.", "15.0 US gal"]])
    self.screen["carStateSP"][2:] = [None, {"def_pct": 72.}]
    self.screen["display"][1] = True
    self.assertEqual(self.fresh()["diesel"], [["DPF regen", "Unknown"], ["DEF", "72 %"]])
    self.screen["carStateSP"][2:] = [False, {}]
    self.assertEqual(self.fresh()["diesel"], [["DPF regen", "Inactive"]])
    self.screen["carStateSP"][2:] = [None, {}]
    self.assertEqual(self.fresh()["diesel"], [])
    self.screen["carStateSP"][2:] = [True, {"fuel_us_gal": 15.}]
    self.assertEqual(len(self.fresh()["diesel"]), 2)
    self.now += 250_000
    self.advisor["carState"][0] = self.now
    row = self.both()
    self.assertEqual((row["diesel"], row["speed_limit"]), ([], None))

  def test_malformed_readings_are_ignored(self):
    self.screen["carStateSP"] = [self.now, "31", "yes", {"fuel_us_gal": "15", "def_pct": True, "range_mi": [3],
                                                         "average_mpg": None, "idle_gph": 0.25}]
    row = self.both()
    self.assertIsNone(row["speed_limit"])
    self.assertEqual(row["diesel"], [["DPF regen", "Unknown"], ["Idle fuel", "0.25 gal/h"]])
    self.now += 1
    self.screen["carStateSP"] = [self.now, -5.0, None, "not a mapping"]
    self.screen["deviceState"][0] = self.advisor["carState"][0] = self.now
    row = self.both()
    self.assertEqual((row["speed_limit"], row["diesel"]), (None, []))
    raw = b'{"v":1,"source":"screen","at_us":%d,"fields":{"deviceState":[%d,true,1],"carStateSP":[%d,NaN,null,{"def_pct":Infinity}]}}'
    self.now += 1
    self.advisor["carState"][0] = self.now
    self.sender.sendto(raw % (self.now, self.now, self.now), str(self.directory / "screen.sock"))
    self.send("advisor", self.advisor)
    row = self.source.snapshot()
    self.assertFalse(row["stale"])
    self.assertEqual((row["speed_limit"], row["diesel"]), (None, []))

  def test_snapshot_serializes_for_the_page(self):
    self.screen["carStateSP"][2:] = [True, {"range_mi": 300.}]
    row = self.both()
    self.assertEqual(json.loads(json.dumps(row, allow_nan=False)), row)

  def test_new_invalid_offroad_and_missing_sources(self):
    self.both()
    self.now += 1
    self.screen["deviceState"][1] = False
    self.assertEqual(self.both(), shared.empty_snapshot())
    self.now += 1
    self.screen["deviceState"][1] = True
    self.send("screen", self.screen)
    self.send("advisor", {})
    self.assertEqual(self.source.snapshot(), shared.empty_snapshot())
    self.now += 1
    self.both()
    self.sender.sendto(b"broken", str(self.directory / "screen.sock"))
    self.assertEqual(self.source.snapshot(), shared.empty_snapshot())

  def test_missing_companion_cannot_start(self):
    with patch.dict(os.environ, {"ADVISOR_HOME": str(self.directory)}):
      with self.assertRaisesRegex(RuntimeError, "requires"):
        server.require_companion()

  def test_refuse_insecure_relay_directory(self):
    unsafe = self.directory / "shared"
    unsafe.mkdir()
    unsafe.chmod(0o755)
    with self.assertRaises(RuntimeError), shared.SharedSource(unsafe):
      pass


if __name__ == "__main__":
  unittest.main()
