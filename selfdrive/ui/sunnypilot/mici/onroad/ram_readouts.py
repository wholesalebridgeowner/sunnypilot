"""Display-only Ram readings for the MICI road view."""
import math


def current_ram_message(sm, started_frame, now):
  service = "carStateSP"
  if not (sm.seen[service] and sm.valid[service] and sm.alive[service]):
    return None
  if sm.recv_frame[service] < started_frame or not 0 <= now - sm.recv_time[service] < 0.1:
    return None
  return sm[service]


def sign_value(msg, metric):
  if msg is None or not msg.ramHudSpeedLimitValid:
    return None
  speed = msg.ramHudSpeedLimit
  if not math.isfinite(speed) or speed <= 0:
    return None
  return round(speed * (3.6 if metric else 3.6 / 1.609344))


def diesel_rows(msg, metric):
  if msg is None or not msg.dieselSupported:
    return []

  rows = []
  liters_per_gallon = 3.785411784
  km_per_mile = 1.609344
  volume = liters_per_gallon if metric else 1.0

  def add(label, valid, value, unit, precision):
    if valid and math.isfinite(value) and value >= 0:
      rows.append((label, f"{value:.{precision}f} {unit}"))

  def economy(label, valid, mpg):
    if not math.isfinite(mpg) or (metric and mpg <= 0):
      return
    value = 100 * liters_per_gallon / (mpg * km_per_mile) if metric else mpg
    add(label, valid, value, "L/100 km" if metric else "MPG", 1)

  add("Fuel est.", msg.fuelRemainingUsGalValid, msg.fuelRemainingUsGal * volume, "L" if metric else "US gal", 1)
  economy("Average", msg.avgFuelEconomyUsMpgValid, msg.avgFuelEconomyUsMpg)
  economy("Current", msg.instantFuelEconomyUsMpgValid, msg.instantFuelEconomyUsMpg)
  add("Idle fuel", msg.idleFuelUsGalPerHourValid, msg.idleFuelUsGalPerHour * volume, "L/h" if metric else "gal/h", 2)
  add("Range", msg.rangeMilesValid, msg.rangeMiles * (km_per_mile if metric else 1.0), "km" if metric else "mi", 0)
  add("DEF", msg.defPercentValid, msg.defPercent, "%", 0)
  if rows or msg.dpfRegenValid:
    regen = ("Active" if msg.dpfRegenActive else "Inactive") if msg.dpfRegenValid else "Unknown"
    rows.insert(0, ("DPF regen", regen))
  return rows
