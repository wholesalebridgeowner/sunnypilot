"""The comma four's startup hook and device check, beside the comma three's, which stay exactly as they were.

continue.sh: each known original (the comma three's as read on the device, the comma four's installer template),
with or without the log keeper's own start line, takes the one hook line before the exec line and gets back the
exact original on uninstall. Where continue.sh starts the keeper itself, the launcher does not start it again.
Owner-signed setting requests: fetched and applied only on the comma three (and 3X), never on the comma four or on
a device that cannot be read.
"""
import ast
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import agent
import install_agent
from install_agent import (EXEC_LINE, HOOK, HOOKED, KEEPER_LINE, KNOWN_ORIGINALS, ORIGINAL, ORIGINAL_ENV, START_SCRIPT,
                           START_SCRIPT_KEEPER_IN_CONTINUE, InstallError, hook_status, install_hook, uninstall_hook)

ADVISOR = Path(install_agent.__file__).resolve().parent
WITH_KEEPER = ORIGINAL_ENV.replace(EXEC_LINE, KEEPER_LINE + EXEC_LINE)
# The four's keeper start line as staged in four-setup/continue-keeper-line.txt (2026-12-01).
STAGED_KEEPER_LINE = (b"( [ -x /data/ram-diag/keeper/keep_logs.sh ] && KEEP_CAP_MB=24576 setsid nice -n 19 "
                      b"/data/ram-diag/keeper/keep_logs.sh ) </dev/null >/dev/null 2>&1 &\n")


class KnownOriginalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.cont = self.dir / "continue.sh"
        self.backup = self.dir / "continue.sh.orig"
        self.launcher = self.dir / "start_agent.sh"

    def test_the_comma_threes_files_are_unchanged(self):
        self.assertEqual(ORIGINAL, b"#!/usr/bin/bash\n\ncd /data/openpilot\nexec ./launch_openpilot.sh\n")
        self.assertEqual(HOOKED, ORIGINAL.replace(EXEC_LINE, HOOK + EXEC_LINE))
        self.assertEqual(KNOWN_ORIGINALS[0], ORIGINAL)
        self.cont.write_bytes(ORIGINAL)
        self.assertEqual(install_hook(self.cont, self.backup, launcher_path=self.launcher), "installed")
        self.assertEqual(self.cont.read_bytes(), HOOKED)
        self.assertEqual(self.backup.read_bytes(), ORIGINAL)
        self.assertEqual(self.launcher.read_bytes(), START_SCRIPT)
        self.assertEqual(uninstall_hook(self.cont, self.backup), "uninstalled")
        self.assertEqual(self.cont.read_bytes(), ORIGINAL)

    def test_the_keeper_line_is_the_staged_one(self):
        self.assertEqual(KEEPER_LINE, STAGED_KEEPER_LINE)

    def test_four_known_originals(self):
        self.assertEqual(len(set(KNOWN_ORIGINALS)), 4)
        for original in KNOWN_ORIGINALS:
            self.assertEqual(original.count(EXEC_LINE), 1)
            self.assertTrue(original.endswith(EXEC_LINE))
            self.assertEqual(original.count(KEEPER_LINE), 0 if original in (ORIGINAL, ORIGINAL_ENV) else 1)

    def test_every_original_installs_one_line_and_uninstalls_to_its_exact_bytes(self):
        for original in KNOWN_ORIGINALS:
            with self.subTest(original=original):
                for path in (self.cont, self.backup, self.launcher):
                    path.unlink(missing_ok=True)
                self.cont.write_bytes(original)
                self.assertEqual(hook_status(self.cont), "original")
                self.assertEqual(install_hook(self.cont, self.backup, launcher_path=self.launcher), "installed")
                lines = self.cont.read_bytes().splitlines(keepends=True)
                self.assertEqual(lines.count(HOOK), 1)
                self.assertEqual(lines.index(HOOK) + 1, lines.index(EXEC_LINE))       # directly before exec
                self.assertEqual(b"".join(line for line in lines if line != HOOK), original)
                self.assertEqual(self.backup.read_bytes(), original)
                self.assertEqual(hook_status(self.cont), "installed")
                self.assertEqual(install_hook(self.cont, self.backup, launcher_path=self.launcher), "already_installed")
                self.assertEqual(uninstall_hook(self.cont, self.backup), "uninstalled")
                self.assertEqual(self.cont.read_bytes(), original)
                self.assertEqual(uninstall_hook(self.cont, self.backup), "not_installed")

    def test_the_launcher_starts_the_keeper_only_where_continue_sh_does_not(self):
        for original in KNOWN_ORIGINALS:
            with self.subTest(original=original):
                for path in (self.cont, self.backup, self.launcher):
                    path.unlink(missing_ok=True)
                self.cont.write_bytes(original)
                install_hook(self.cont, self.backup, launcher_path=self.launcher)
                launcher = self.launcher.read_bytes()
                started_by_launcher = b"keep_logs.sh </dev/null" in launcher
                started_by_continue = KEEPER_LINE in self.cont.read_bytes()
                self.assertNotEqual(started_by_launcher, started_by_continue)      # exactly one of the two starts it
                self.assertEqual(launcher, START_SCRIPT_KEEPER_IN_CONTINUE if started_by_continue else START_SCRIPT)

    def test_the_four_launcher_is_the_three_launcher_without_the_keeper_start(self):
        three = START_SCRIPT.splitlines(keepends=True)
        four = START_SCRIPT_KEEPER_IN_CONTINUE.splitlines(keepends=True)
        self.assertEqual(three[0], four[0])
        self.assertEqual(three[1], four[1])
        self.assertEqual(three[4:], four[3:])          # cd, both exports and the exec line, byte for byte
        self.assertTrue(three[3].startswith(b"[ -x /data/ram-diag/keeper/keep_logs.sh ]"))
        self.assertNotIn(b"keep_logs", b"".join(four[3:]))

    def test_a_backup_of_another_original_is_refused_and_nothing_is_touched(self):
        self.cont.write_bytes(WITH_KEEPER)
        self.backup.write_bytes(ORIGINAL_ENV)          # the four's file from before the keeper line was added
        self.launcher.write_bytes(b"#!/usr/bin/bash\n# installed launcher\n")
        with self.assertRaisesRegex(InstallError, "backup_mismatch"):
            install_hook(self.cont, self.backup, launcher_path=self.launcher)
        self.assertEqual(self.cont.read_bytes(), WITH_KEEPER)
        self.assertEqual(self.backup.read_bytes(), ORIGINAL_ENV)
        self.assertEqual(self.launcher.read_bytes(), b"#!/usr/bin/bash\n# installed launcher\n")

    def test_a_keeper_line_anywhere_else_or_changed_is_refused(self):
        moved = ORIGINAL_ENV.replace(b"cd /data/openpilot\n", KEEPER_LINE + b"cd /data/openpilot\n")
        other_cap = WITH_KEEPER.replace(b"KEEP_CAP_MB=24576", b"KEEP_CAP_MB=8192")
        after_hook = ORIGINAL_ENV.replace(EXEC_LINE, HOOK + KEEPER_LINE + EXEC_LINE)
        twice = WITH_KEEPER.replace(EXEC_LINE, KEEPER_LINE + EXEC_LINE)
        for data in (moved, other_cap, after_hook, twice):
            with self.subTest(data=data):
                self.cont.write_bytes(data)
                self.assertEqual(hook_status(self.cont), "unknown")
                with self.assertRaisesRegex(InstallError, "unknown_continue_script"):
                    install_hook(self.cont, self.backup, launcher_path=self.launcher)
                with self.assertRaisesRegex(InstallError, "unknown_continue_script"):
                    uninstall_hook(self.cont, self.backup)
                self.assertEqual(self.cont.read_bytes(), data)
                self.assertFalse(self.backup.exists())
                self.assertFalse(self.launcher.exists())

    @unittest.skipUnless(shutil.which("bash"), "bash not available")
    def test_every_hooked_file_and_both_launchers_pass_a_bash_syntax_check(self):
        scripts = [original.replace(EXEC_LINE, HOOK + EXEC_LINE) for original in KNOWN_ORIGINALS]
        for script in scripts + [START_SCRIPT, START_SCRIPT_KEEPER_IN_CONTINUE]:
            with self.subTest(script=script):
                result = subprocess.run(["bash", "-n"], input=script, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)


class DeviceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.model = Path(folder.name) / "model"

    def kind(self, raw: bytes):
        self.model.write_bytes(raw)
        return agent.device_type(self.model)

    def test_the_device_type_is_read_as_the_build_reads_it(self):
        self.assertEqual(self.kind(b"comma tici\x00"), "tici")
        self.assertEqual(self.kind(b"comma tizi\x00"), "tizi")
        self.assertEqual(self.kind(b"comma mici\x00"), "mici")
        self.assertEqual(self.kind(b"comma mici"), "mici")
        self.assertIsNone(self.kind(b"\x00"))
        self.assertIsNone(agent.device_type(self.model.with_name("absent")))

    def test_owner_requests_only_on_the_comma_three(self):
        self.assertTrue(agent.owner_apply_allowed("tici"))
        self.assertTrue(agent.owner_apply_allowed("tizi"))
        for kind in ("mici", None, "", "pc", "Tici"):
            with self.subTest(kind=kind):
                self.assertFalse(agent.owner_apply_allowed(kind))

    def test_main_builds_the_owner_receiver_only_behind_the_device_check(self):
        tree = ast.parse((ADVISOR / "agent.py").read_text(encoding="utf-8"))
        main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
        guarded = []
        for node in ast.walk(main):
            if isinstance(node, ast.If) and ast.unparse(node.test) == "owner_apply_allowed(device_type())":
                guarded.extend(sub for stmt in node.body for sub in ast.walk(stmt))
        calls = [node for node in ast.walk(main) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == "OwnerReceiver"]
        self.assertEqual(len(calls), 1)
        self.assertIn(calls[0], guarded)
        self.assertEqual(len([node for node in ast.walk(main) if isinstance(node, ast.Call)
                              and isinstance(node.func, ast.Name) and node.func.id == "OwnerApplier"]), 1)
        # The receiver is handed to the agent as it is: None where it was not built.
        agent_call = next(node for node in ast.walk(main) if isinstance(node, ast.Call)
                          and isinstance(node.func, ast.Name) and node.func.id == "Agent")
        self.assertIn("owner_receiver=owner_receiver", [ast.unparse(k) for k in agent_call.keywords])


if __name__ == "__main__":
    unittest.main()
