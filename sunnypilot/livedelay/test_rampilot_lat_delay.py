"""Exercise the delay selector and its cache writer without the device parameter store."""
from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]


class FakeParams:
  def __init__(self):
    self.values = {"LagdToggle": True, "LagdValueCache": 0.31, "LagdToggleDelay": 0.28}

  def get_bool(self, key):
    return self.values[key]

  def get(self, key, return_default=False):
    return self.values[key]

  def put(self, key, value):
    self.values[key] = value


class LatDelayTests(unittest.TestCase):
  def setUp(self):
    self.params = FakeParams()
    # Load the actual definitions with only Params replaced. This test also runs outside a device build.
    root = Path(__file__).resolve().parents[1]
    ns = {"Params": lambda: self.params}
    for file, name in (("livedelay/helpers.py", "get_lat_delay"), ("modeld_v2/modeld_base.py", "ModelStateBase"),
                       ("livedelay/lagd_toggle.py", "LagdToggle")):
      source = root / file
      node = next(n for n in ast.parse(source.read_text(encoding="utf-8")).body if getattr(n, "name", None) == name)
      exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), "exec"), ns)
    self.get_delay = ns["get_lat_delay"]
    self.model = ns["ModelStateBase"]()
    self.writer = ns["LagdToggle"](SimpleNamespace(steerActuatorDelay=0.20))

  def test_controller_uses_live_at_each_tick_and_fixed_after_parameter_refresh(self):
    path = ROOT / 'sunnypilot/selfdrive/controls/controlsd_ext.py'
    cls = next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.ClassDef) and n.name == 'ControlsExt')
    methods = [n for n in cls.body if getattr(n, 'name', None) in ('get_params_sp', 'control_lat_delay')]
    clock = SimpleNamespace(now=10.)
    ns = dict(time=SimpleNamespace(monotonic=lambda: clock.now), PARAMS_UPDATE_PERIOD=3,
              messaging=SimpleNamespace(SubMaster=dict), get_lat_delay=self.get_delay)
    exec(compile(ast.Module(body=methods, type_ignores=[]), str(path), 'exec'), ns)
    class Messages(dict):
      pass
    sm = Messages(liveDelay=SimpleNamespace(lateralDelay=0.0))
    sm.seen = {'liveDelay': False}
    control = SimpleNamespace(params=self.params, _param_update_time=0., blinker_pause_lateral=SimpleNamespace(get_params=lambda: None))
    refresh = lambda: ns['get_params_sp'](control)
    delay = lambda: ns['control_lat_delay'](control, sm)
    refresh()
    self.assertEqual(delay(), 0.31)
    sm.seen['liveDelay'] = True
    for value in (0.0, 0.47, 0.51):
      sm['liveDelay'].lateralDelay = value
      self.assertEqual(delay(), value)
    self.params.values.update(LagdToggle=False, LagdValueCache=0.37)
    clock.now += 3.1
    refresh()
    self.assertEqual(delay(), 0.37)
    self.params.values['LagdToggle'] = True
    clock.now += 3.1
    refresh()
    self.assertEqual(delay(), 0.51)

  def test_consumers_use_the_selected_delay(self):
    def code(path):
      return ast.unparse(ast.parse((ROOT / path).read_text()))
    controls = code('selfdrive/controls/controlsd.py')
    self.assertIn('actuator_delay = self.control_lat_delay(self.sm)', controls)
    self.assertIn('update_lateral_lag(actuator_delay)', controls)
    self.assertIn('lat_delay = actuator_delay + LAT_SMOOTH_SECONDS', controls)
    self.assertNotIn("self.sm['liveDelay'].lateralDelay", controls)
    for path in ('selfdrive/modeld/modeld.py', 'sunnypilot/modeld_v2/modeld.py'):
      self.assertIn('model.update_lat_delay(params, sm)', code(path))
    torque = code('selfdrive/locationd/torqued.py')
    self.assertIn('self.lag = get_lat_delay(self.params)', torque)
    self.assertIn('self.lag = get_lat_delay(self.params, msg.lateralDelay)', torque)

  def test_v0_finite_difference_with_zero_and_normal_delay(self):
    path = ROOT / 'sunnypilot/selfdrive/controls/lib/latcontrol_torque_v0.py'
    tree = ast.parse(path.read_text())
    names = ('lat_delay', 'desired_lateral_jerk', 'setpoint')
    stmts = sorted((n for n in ast.walk(tree) if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) in names), key=lambda n: n.lineno)
    self.assertEqual([ast.unparse(n.targets[0]) for n in stmts], list(names))
    for delay, jerk in ((0., 100.), (0.2, 5.)):
      ns = dict(self=SimpleNamespace(dt=.01), lat_delay=delay, future_desired_lateral_accel=2., expected_lateral_accel=1.)
      exec(compile(ast.Module(body=stmts, type_ignores=[]), str(path), 'exec'), ns)
      self.assertEqual(ns['desired_lateral_jerk'], jerk)
      self.assertEqual(ns['setpoint'], 2.)

  def test_live_mode_before_first_sample(self):
    self.assertEqual(self.model.lat_delay, 0.31)
    self.assertEqual(self.get_delay(self.params, None), 0.31)

  def test_received_value_controls_live_mode_even_when_zero(self):
    self.assertEqual(self.get_delay(self.params, 0.46), 0.46)
    self.assertEqual(self.get_delay(self.params, 0.0), 0.0)

  def test_polling_waits_for_first_sample_and_keeps_it_between_updates(self):
    class SubMaster(dict):
      pass

    sm = SubMaster(liveDelay=SimpleNamespace(lateralDelay=0.0))
    sm.seen = {"liveDelay": False}
    sm.updated = {"liveDelay": False}
    self.model.update_lat_delay(self.params, sm)
    self.assertEqual(self.model.lat_delay, 0.31)

    sm.seen["liveDelay"] = sm.updated["liveDelay"] = True
    sm["liveDelay"].lateralDelay = 0.46
    self.model.update_lat_delay(self.params, sm)
    self.assertEqual(self.model.lat_delay, 0.46)

    sm.updated["liveDelay"] = False
    self.model.update_lat_delay(self.params, sm)
    self.assertEqual(self.model.lat_delay, 0.46)

  def test_switch_to_fixed_mode_uses_the_published_cache(self):
    published = SimpleNamespace(liveDelay=SimpleNamespace(lateralDelay=0.46))
    self.writer.update(published)
    self.assertEqual(self.get_delay(self.params, None), 0.46)
    self.assertEqual(self.get_delay(self.params, 0.46), 0.46)

    self.params.values["LagdToggle"] = False
    published.liveDelay.lateralDelay = 0.71
    self.writer.update(published)
    self.assertAlmostEqual(self.get_delay(self.params, 0.71), 0.48)
    self.assertAlmostEqual(self.get_delay(self.params, None), 0.48)
    self.params.values["LagdToggle"] = True
    self.assertEqual(self.get_delay(self.params, 0.71), 0.71)


if __name__ == "__main__":
  unittest.main()
