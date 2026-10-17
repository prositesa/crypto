"""start-venues.sh with a fake venues.py in a temporary ROOT: it starts the loop and a fetch of every venue
without manifests/<venue>.complete, each only when its lock is free; a second start starts nothing."""

import contextlib
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "start-venues.sh"

FAKE_APP = """
import fcntl, os, sys, time
root = os.environ["VENUES_ROOT"]
cmd = " ".join(sys.argv[1:])
name = ".venues-loop.lock" if sys.argv[1] == "loop" else ".venues.lock"
lock = open(os.path.join(root, name), "a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    with open(os.path.join(root, "calls"), "a") as f:
        f.write(f"refused {cmd} {os.getpid()}\\n")
    sys.exit(0)
with open(os.path.join(root, "calls"), "a") as f:
    f.write(f"{cmd} {os.getpid()}\\n")
time.sleep(120)
"""


class ShellSyntax(unittest.TestCase):
    def test_sh_n(self):
        result = subprocess.run(["sh", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_no_pgrep_and_lf_endings(self):
        text = SCRIPT.read_bytes()
        self.assertNotIn(b"\r\n", text)
        commands = [line for line in text.decode().splitlines() if not line.lstrip().startswith("#")]
        self.assertEqual([line for line in commands if "pgrep" in line or "pkill" in line], [])


@unittest.skipUnless(shutil.which("setsid") and shutil.which("nohup") and shutil.which("sh"), "needs setsid, nohup and sh")
class StartVenues(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "archive"
        self.app = self.base / "app" / "venues.py"
        self.app.parent.mkdir()
        self.app.write_text(FAKE_APP)
        self.env = {**os.environ, "VENUES_ROOT": str(self.root), "VENUES_PY": sys.executable, "VENUES_APP": str(self.app)}
        self.addCleanup(self.stop)

    def calls(self):
        path = self.root / "calls"
        return path.read_text().splitlines() if path.exists() else []

    def started(self):
        return sorted(line.rsplit(" ", 1)[0] for line in self.calls())

    def stop(self):
        for line in self.calls():
            with contextlib.suppress(ProcessLookupError, ValueError):
                os.kill(int(line.rsplit(" ", 1)[1]), signal.SIGTERM)

    def run_script(self, expected_calls):
        result = subprocess.run(["sh", str(SCRIPT)], capture_output=True, text=True, timeout=60, env=self.env)
        deadline = time.monotonic() + 15
        while len(self.calls()) < expected_calls and time.monotonic() < deadline:
            time.sleep(0.05)
        time.sleep(0.5)  # a duplicate start would show up here
        return result

    def complete(self, venue):
        (self.root / "manifests").mkdir(parents=True, exist_ok=True)
        (self.root / "manifests" / f"{venue}.complete").write_text("done\n")

    def enable(self, text):
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "venues.enabled").write_text(text, newline="")

    def test_without_venues_enabled_only_okx_is_fetched(self):
        self.run_script(2)
        self.assertEqual(self.started(), ["fetch okx", "loop"])

    def test_venues_enabled_with_crlf_and_unknown_names(self):
        self.enable("okx, nasdaq\r\nbybit\r\n")
        self.run_script(2)
        self.assertEqual(self.started(), ["fetch okx bybit", "loop"])

    def test_first_start_fetches_both_venues_and_starts_the_loop_then_a_second_start_starts_nothing(self):
        self.enable("bybit,okx\n")
        first = self.run_script(2)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("fetch bybit okx started", first.stdout)
        self.assertIn("sync loop started", first.stdout)
        self.assertEqual(self.started(), ["fetch bybit okx", "loop"])
        second = self.run_script(2)
        self.assertIn("already runs", second.stdout)
        self.assertIn("sync loop already running", second.stdout)
        self.assertEqual(self.started(), ["fetch bybit okx", "loop"])

    def test_only_the_venue_without_complete_is_fetched(self):
        self.enable("bybit\nokx\n")
        self.complete("okx")
        self.run_script(2)
        self.assertEqual(self.started(), ["fetch bybit", "loop"])

    def test_with_both_complete_only_the_loop_starts(self):
        self.enable("bybit okx")
        self.complete("bybit")
        self.complete("okx")
        result = self.run_script(1)
        self.assertNotIn("fetch", result.stdout)
        self.assertEqual(self.started(), ["loop"])

    def test_a_missing_app_starts_nothing(self):
        self.env["VENUES_APP"] = str(self.base / "nowhere.py")
        result = self.run_script(0)
        self.assertEqual(result.returncode, 1)
        self.assertIn("not found", result.stdout)
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
