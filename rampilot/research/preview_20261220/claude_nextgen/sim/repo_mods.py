"""Load the RamPilot modules straight from the repo files (the code that would ship), without the openpilot package."""
import sys, types, importlib.util
import os
REPO = os.environ.get("RAMPILOT_REPO", "../../../../..") + "/selfdrive/controls/lib/"
def load(name):
  for pkg in ("openpilot", "openpilot.selfdrive", "openpilot.selfdrive.controls", "openpilot.selfdrive.controls.lib"):
    sys.modules.setdefault(pkg, types.ModuleType(pkg))
  full = "openpilot.selfdrive.controls.lib." + name
  if full in sys.modules: return sys.modules[full]
  spec = importlib.util.spec_from_file_location(full, REPO + name + ".py"); m = importlib.util.module_from_spec(spec); sys.modules[full] = m; spec.loader.exec_module(m); return m
bend = load("rampilot_bend_strength"); soft = load("rampilot_soft_pushback"); ceil = load("rampilot_lc_ceiling")
