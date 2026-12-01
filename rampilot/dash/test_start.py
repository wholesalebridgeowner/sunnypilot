import os
from pathlib import Path
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.name == "posix", "the device entry point uses bash")
class StartStepTests(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.directory = Path(tmp.name)
    self.calls = self.directory / "calls"
    self.venv = self.directory / "venv-bin"
    self.venv.mkdir()
    python = self.venv / "python3"
    python.write_text('#!/bin/sh\nprintf "%s|%s\\n" "$*" "$PYTHONPATH" >> "$TEST_CALLS"\n')
    python.chmod(0o700)
    # The fake interpreter lives only in the venv directory, as on a device whose ssh shell lacks the venv.
    self.env = dict(os.environ, PATH="/usr/bin:/bin", PARAMS_DIR=str(self.directory), TEST_CALLS=str(self.calls),
                    RAMPILOT_VENV_BIN=str(self.venv), PYTHONPATH="")

  def run_start(self, *args):
    script = Path(__file__).with_name("start.sh")
    return subprocess.run(["bash", str(script), *args], env=self.env, capture_output=True).returncode

  def test_only_explicit_offroad_start_runs_the_service(self):
    self.assertNotEqual(self.run_start(), 0)
    self.assertNotEqual(self.run_start("127.0.0.1"), 0)
    for contents in (b"1", b"", b"0\n"):
      (self.directory / "IsOnroad").write_bytes(contents)
      self.assertNotEqual(self.run_start("127.0.0.1"), 0)
    self.assertFalse(self.calls.exists())
    (self.directory / "IsOnroad").write_bytes(b"0")
    self.assertEqual(self.run_start("127.0.0.1"), 0)
    root = str(Path(__file__).resolve().parents[2])
    self.assertEqual(self.calls.read_text().splitlines(), [
      f"-m rampilot.dash.server serve --init-token --bind 127.0.0.1|{root}:{root}/opendbc_repo",
    ])

  def test_missing_venv_directory_keeps_the_path(self):
    (self.directory / "IsOnroad").write_bytes(b"0")
    self.env["RAMPILOT_VENV_BIN"] = str(self.directory / "absent")
    self.env["PATH"] = str(self.venv) + ":/usr/bin:/bin"
    self.assertEqual(self.run_start("127.0.0.1"), 0)
    self.assertEqual(len(self.calls.read_text().splitlines()), 1)


if __name__ == "__main__":
  unittest.main()
