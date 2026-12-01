"""Test helpers: the comma four UI's SubMaster semantics without native message queues."""
from cereal import log
from cereal.services import SERVICE_LIST

# The comma four UI's subscriptions at c000673: selfdrive/ui/ui_state.py plus UIStateSP.sm_services_ext.
UI_SERVICES = [
  "modelV2", "controlsState", "onroadEvents", "liveCalibration", "radarState", "deviceState", "pandaStates",
  "carParams", "driverMonitoringState", "carState", "driverStateV2", "roadCameraState", "wideRoadCameraState",
  "managerState", "selfdriveState", "longitudinalPlan", "gpsLocationExternal", "carOutput", "carControl",
  "liveParameters", "testJoystick", "rawAudioData",
  "modelManagerSP", "selfdriveStateSP", "longitudinalPlanSP", "backupManagerSP", "gpsLocation",
  "liveTorqueParameters", "carStateSP", "liveMapDataSP", "carParamsSP", "liveDelay",
]


def event(service, mono_ns, valid=True, message=None, **fields):
  """A received log.Event reader, as SubMaster.update_msgs gets it."""
  ev = log.Event.new_message(logMonoTime=int(mono_ns), valid=valid)
  if message is not None:
    setattr(ev, service, message)
  else:
    try:
      body = ev.init(service)
    except Exception:
      body = ev.init(service, 0)
    for name, value in fields.items():
      setattr(body, name, value)
  return ev.as_reader()


class Recorded(dict):
  """A per-service dict that remembers which services were looked up."""
  def __init__(self, values, reads):
    super().__init__(values)
    self.reads = reads

  def __getitem__(self, key):
    self.reads.add(key)
    return super().__getitem__(key)


class FakeSubMaster:
  """SubMaster.update_msgs' bookkeeping (cereal/messaging/__init__.py), keyed only by the UI's own services.

  Looking up any other service raises KeyError, so a producer cannot quietly depend on a new subscription."""
  def __init__(self, services=UI_SERVICES):
    self.services = list(services)
    self.reads: set[str] = set()
    self.frame = -1
    on_demand = {s: SERVICE_LIST[s].frequency <= 1e-5 for s in self.services}
    self.static_freq_services = {s for s in self.services if not on_demand[s]}

    def table(values):
      return Recorded(values, self.reads)
    self.seen = table(dict.fromkeys(self.services, False))
    self.updated = table(dict.fromkeys(self.services, False))
    self.recv_time = table(dict.fromkeys(self.services, 0.))
    self.recv_frame = table(dict.fromkeys(self.services, 0))
    self.logMonoTime = table(dict.fromkeys(self.services, 0))
    self.alive = table(dict(on_demand))
    self.valid = table(dict(on_demand))
    self.data = table({s: getattr(event(s, 0, valid=False), s) for s in self.services})

  def __getitem__(self, s):
    return self.data[s]

  def update_msgs(self, cur_time, msgs):
    self.frame += 1
    self.updated = Recorded(dict.fromkeys(self.services, False), self.reads)
    for msg in msgs:
      if msg is None:
        continue
      s = msg.which()
      self.seen[s] = True
      self.updated[s] = True
      self.recv_time[s] = cur_time
      self.recv_frame[s] = self.frame
      self.data[s] = getattr(msg, s)
      self.logMonoTime[s] = msg.logMonoTime
      self.valid[s] = msg.valid
    for s in self.static_freq_services:
      dict.__setitem__(self.alive, s, (cur_time - dict.__getitem__(self.recv_time, s)) < (10. / SERVICE_LIST[s].frequency))
