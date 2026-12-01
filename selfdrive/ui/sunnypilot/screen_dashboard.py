"""RamPilot: best-effort phone-dashboard telemetry from the screen's existing reads.

The comma four's counterpart of the comma three's Qt patch (rampilot/ui/0004, screen_dashboard.cc). It reads only
ui_state.sm, which the UI already updates every frame, and never subscribes to anything itself. It sends at most one
nonblocking local datagram every 0.5 s, and only when the dashboard service has created its owner-only relay
directory. Without that directory it does one lstat per 0.5 s and nothing else. Display only: nothing here reads
back from the dashboard or touches driving control.

The carStateSP entry is included only when the screen's own rule (ram_readouts.current_ram_message) would draw it,
so the phone and the comma screen use the same freshness, drive boundary and validity. The packet format is the
comma three's (rampilot/dash/README.md) plus one optional "display" entry with the screen's unit choice.
"""
import json
import math
import os
import socket
import stat
import sys
import time

from openpilot.selfdrive.ui.sunnypilot.mici.onroad.ram_readouts import current_ram_message

PERIOD_NS = 500_000_000
DEVICE_STATE_MAX_AGE_NS = 1_500_000_000
CAR_PARAMS_MAX_AGE_NS = 75_000_000_000
# Packet key -> carStateSP field. The packet carries the screen's validated US values. The receiver converts them
# with the screen's own functions.
DIESEL_VALUES = (("fuel_us_gal", "fuelRemainingUsGal"), ("average_mpg", "avgFuelEconomyUsMpg"),
                 ("instant_mpg", "instantFuelEconomyUsMpg"), ("idle_gph", "idleFuelUsGalPerHour"),
                 ("range_mi", "rangeMiles"), ("def_pct", "defPercent"))
_LINUX = sys.platform.startswith("linux") and hasattr(os, "O_PATH") and hasattr(os, "geteuid")


def _micros(ns: int) -> int:
  return int(ns) // 1000


def _current(sm, name: str, now_ns: int, max_age_ns: int) -> bool:
  if not (sm.seen[name] and sm.alive[name] and sm.valid[name]):
    return False
  stamp = sm.logMonoTime[name]
  return 0 < stamp <= now_ns and now_ns - stamp < max_age_ns


def car_state_row(sm, started_frame: int, now_ns: int):
  """[event µs, speed-limit m/s | None, DPF regen | None, {validated US values}] exactly when the screen draws it."""
  msg = current_ram_message(sm, started_frame, now_ns / 1e9)
  if msg is None:
    return None
  limit = regen = None
  diesel = {}
  if msg.ramHudSpeedLimitValid and math.isfinite(msg.ramHudSpeedLimit) and msg.ramHudSpeedLimit > 0:
    limit = msg.ramHudSpeedLimit
  if msg.dieselSupported:
    if msg.dpfRegenValid:
      regen = bool(msg.dpfRegenActive)
    for key, field in DIESEL_VALUES:
      value = getattr(msg, field)
      if getattr(msg, field + "Valid") and math.isfinite(value) and value >= 0:
        diesel[key] = value
  return [_micros(sm.logMonoTime["carStateSP"]), limit, regen, diesel]


def build_packet(sm, started_frame: int, is_metric: bool, now_ns: int) -> bytes:
  fields = {}
  if _current(sm, "deviceState", now_ns, DEVICE_STATE_MAX_AGE_NS):
    device = sm["deviceState"]
    fields["deviceState"] = [_micros(sm.logMonoTime["deviceState"]), bool(device.started), _micros(device.startedMonoTime)]
  if _current(sm, "carParams", now_ns, CAR_PARAMS_MAX_AGE_NS):
    fields["carParams"] = [_micros(sm.logMonoTime["carParams"]), bool(sm["carParams"].enableBsm)]
  row = car_state_row(sm, started_frame, now_ns)
  if row is not None:
    fields["carStateSP"] = row
  fields["display"] = [_micros(now_ns), bool(is_metric)]
  packet = {"v": 1, "source": "screen", "at_us": _micros(now_ns), "fields": fields}
  return json.dumps(packet, separators=(",", ":"), allow_nan=False).encode()


class ScreenEndpoint:
  """The dashboard's screen.sock, pinned by descriptor so a swapped path cannot redirect a send."""
  def __init__(self, directory: str | None = None):
    self.uid = os.geteuid() if _LINUX else -1
    self.directory = directory or f"/dev/shm/rampilot-dash-{self.uid}"
    self.path = os.path.join(self.directory, "screen.sock")
    self.sock: socket.socket | None = None
    self.peer_fd = -1
    self.peer_id: tuple[int, int] | None = None
    self.address = ""

  def _private_directory(self, st) -> bool:
    return stat.S_ISDIR(st.st_mode) and st.st_uid == self.uid and stat.S_IMODE(st.st_mode) == 0o700

  def _owned_socket(self, st) -> bool:
    return stat.S_ISSOCK(st.st_mode) and st.st_uid == self.uid

  def ready(self) -> bool:
    if not _LINUX:
      return False
    try:
      dir_stat, path_stat = os.lstat(self.directory), os.lstat(self.path)
    except OSError:
      return False  # No dashboard running: stay silent.
    if not (self._private_directory(dir_stat) and self._owned_socket(path_stat)):
      return False
    if self.peer_fd >= 0 and self.peer_id == (path_stat.st_dev, path_stat.st_ino):
      return True

    # Pin both lookups. A replacement after validation cannot redirect this send.
    try:
      dir_fd = os.open(self.directory, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
      return False
    try:
      if not self._private_directory(os.fstat(dir_fd)):
        return False
      peer = os.open("screen.sock", os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dir_fd)
    except OSError:
      return False
    finally:
      os.close(dir_fd)
    try:
      peer_stat = os.fstat(peer)
      if not self._owned_socket(peer_stat):
        os.close(peer)
        return False
      if self.sock is None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM | socket.SOCK_NONBLOCK | socket.SOCK_CLOEXEC)
    except OSError:
      os.close(peer)
      return False
    self.close_peer()
    self.peer_fd, self.peer_id = peer, (peer_stat.st_dev, peer_stat.st_ino)
    self.address = f"/proc/self/fd/{peer}"
    return True

  def send(self, data: bytes) -> None:
    try:
      self.sock.sendto(data, socket.MSG_DONTWAIT | socket.MSG_NOSIGNAL, self.address)
    except OSError:
      pass  # Full, closed or replaced receiver: drop this sample.

  def close_peer(self) -> None:
    if self.peer_fd >= 0:
      os.close(self.peer_fd)
    self.peer_fd, self.peer_id = -1, None

  def close(self) -> None:
    self.close_peer()
    if self.sock is not None:
      self.sock.close()
      self.sock = None


def _log_failure() -> None:
  try:
    from openpilot.common.swaglog import cloudlog
    cloudlog.exception("rampilot: phone dashboard feed failed; off until the screen restarts")
  except Exception:
    pass


class ScreenDashboard:
  def __init__(self, directory: str | None = None, clock=time.monotonic_ns):
    self.clock = clock
    self.endpoint = ScreenEndpoint(directory)
    self.next_send = 0
    self.failed = False

  def publish(self, sm, started_frame: int, is_metric: bool) -> None:
    """Called once per UI frame; never raises. Between sends: a flag check, a clock read and a comparison."""
    try:
      if self.failed:
        return
      now = self.clock()
      if now < self.next_send:
        return
      self.next_send = now + PERIOD_NS
      if self.endpoint.ready():  # Expected conditions (no dashboard, full or closed receiver) are not failures.
        self.endpoint.send(build_packet(sm, started_frame, is_metric, now))
    except Exception:
      # RamPilot: display-only, like the screen's own readouts. An unexpected failure turns the feed off until the
      # screen restarts and logs once; the UI loop, the stock HUD and the comma screen's readouts carry on.
      self.failed = True
      try:
        self.endpoint.close()
      except Exception:
        pass
      _log_failure()


screen_dashboard = ScreenDashboard()
