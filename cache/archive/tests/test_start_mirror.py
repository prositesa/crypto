"""Behaviour of start-mirror.sh with a fake mirror.py under /data: a second start while the fetch holds
/data/archive/.lock starts nothing. It writes under /data, so it runs only when START_SCRIPT_TEST=1 (the
test container sets it and puts /data on a tmpfs)."""

import contextlib
import os
import shutil
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "start-mirror.sh"
DATA = Path("/data")

FAKE_MIRROR = """
import fcntl, os, sys, time
cmd = " ".join(sys.argv[1:])
lock = open("/data/archive/.lock", "a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    with open("/data/calls", "a") as f: f.write(f"refused {cmd}\\n")
    sys.exit(0)
with open("/data/calls", "a") as f: f.write(f"{cmd} {os.getpid()}\\n")
time.sleep(300)
"""


@unittest.skipUnless(os.environ.get("START_SCRIPT_TEST") == "1", "writes under /data; runs in the test container")
class StartMirrorTests(unittest.TestCase):
    def setUp(self):
        for child in DATA.iterdir():
            shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()
        venv = DATA / "recorder" / "venv" / "bin"
        venv.mkdir(parents=True)
        (venv / "python").symlink_to(sys.executable)
        (DATA / "archive").mkdir()
        (DATA / "archive" / "mirror.py").write_text(FAKE_MIRROR)
        (DATA / "calls").touch()
        self.addCleanup(self.stop)

    def calls(self):
        return (DATA / "calls").read_text().splitlines()

    def stop(self):
        for line in self.calls():
            with contextlib.suppress(ProcessLookupError, ValueError):
                os.kill(int(line.rsplit(" ", 1)[1]), signal.SIGTERM)

    def run_script(self, calls_expected):
        out = subprocess.run(["bash", str(SCRIPT), "1"], capture_output=True, text=True, timeout=60, check=True).stdout
        deadline = time.monotonic() + 10
        while len(self.calls()) < calls_expected and time.monotonic() < deadline:
            time.sleep(0.05)
        time.sleep(0.5)  # a duplicate start would show up here
        return out

    def test_second_start_while_the_lock_is_held_starts_nothing(self):
        self.assertIn("mirror stage 1 started", self.run_script(1))
        self.assertEqual([line.rsplit(" ", 1)[0] for line in self.calls()], ["fetch 1"])
        self.assertIn("already runs", self.run_script(1))
        self.assertEqual([line.rsplit(" ", 1)[0] for line in self.calls()], ["fetch 1"])

    def test_script_uses_no_pgrep(self):
        commands = [line for line in SCRIPT.read_text().splitlines() if not line.lstrip().startswith("#")]
        self.assertEqual([line for line in commands if "pgrep" in line], [])


if __name__ == "__main__":
    unittest.main()
