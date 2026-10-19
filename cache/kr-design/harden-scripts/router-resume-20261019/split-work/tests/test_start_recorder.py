"""Behaviour of start-recorder.sh with fake programs under /data: one recorder, one stage-1 fetch while
manifests/stage1.complete is missing, one sync loop; a second run starts nothing, and "already running"
is read from the locks (no pgrep). It writes under /data, so it runs only when START_SCRIPT_TEST=1 (the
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

SCRIPT = Path(__file__).resolve().parent.parent / "start-recorder.sh"
DATA = Path("/data")

FAKE_RECORDER = """
import fcntl, os, sys, time
os.makedirs("/data/tape", exist_ok=True)
lock = open("/data/tape/.lock", "a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    with open("/data/calls", "a") as f: f.write("refused recorder\\n")
    sys.exit(0)
with open("/data/calls", "a") as f: f.write(f"recorder {os.getpid()}\\n")
time.sleep(300)
"""

FAKE_MIRROR = """
import fcntl, os, sys, time
cmd = " ".join(sys.argv[1:])
lock = open("/data/archive/.loop.lock" if sys.argv[1] == "loop" else "/data/archive/.lock", "a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    with open("/data/calls", "a") as f: f.write(f"refused {cmd}\\n")
    sys.exit(0)
with open("/data/calls", "a") as f: f.write(f"{cmd} {os.getpid()}\\n")
time.sleep(300)
"""


FAKE_XV = """
import fcntl, os, sys, time
assert sys.argv[1] in ("--venue", "--worker") and len(sys.argv) == 3, sys.argv
venue = sys.argv[2]
os.makedirs("/data/tape", exist_ok=True)
lock = open(f"/data/tape/.xv-{venue}.lock", "a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    with open("/data/calls", "a") as f: f.write(f"refused xv-{venue}\\n")
    sys.exit(0)
if venue.startswith("kraken-"):
    assert sys.argv[1] == "--worker"
    gate = open("/data/tape/.xv-kraken.lock", "a")
    fcntl.flock(gate, fcntl.LOCK_SH | fcntl.LOCK_NB)
with open("/data/calls", "a") as f: f.write(f"xv-{venue} {os.getpid()}\\n")
time.sleep(300)
"""
XV = ["xv-binance", "xv-bybit", "xv-kraken-btc-eth", "xv-kraken-other", "xv-okx"]


def gone(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z"
    except FileNotFoundError:
        return True


@unittest.skipUnless(os.environ.get("START_SCRIPT_TEST") == "1", "writes under /data; runs in the test container")
class StartRecorderTests(unittest.TestCase):
    def setUp(self):
        for child in DATA.iterdir():
            shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()
        venv = DATA / "recorder" / "venv" / "bin"
        venv.mkdir(parents=True)
        (venv / "python").symlink_to(sys.executable)
        (DATA / "recorder" / "tape_recorder.py").write_text(FAKE_RECORDER)
        (DATA / "archive" / "manifests").mkdir(parents=True)
        (DATA / "archive" / "mirror.py").write_text(FAKE_MIRROR)
        (DATA / "calls").touch()
        self.addCleanup(self.stop, None)

    def calls(self):
        return (DATA / "calls").read_text().splitlines()

    def names(self):
        return sorted(line.rsplit(" ", 1)[0] for line in self.calls())

    def stop(self, name):
        """Stop the fakes (all of them, or those started as name) and wait until they are gone."""
        pids = [int(line.rsplit(" ", 1)[1]) for line in self.calls() if not line.startswith("refused")
                and (name is None or line.rsplit(" ", 1)[0] == name)]
        for pid in pids:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGTERM)
        deadline = time.monotonic() + 10
        while not all(gone(pid) for pid in pids) and time.monotonic() < deadline:
            time.sleep(0.05)

    def run_script(self, calls_expected):
        out = subprocess.run(["sh", str(SCRIPT)], capture_output=True, text=True, timeout=60, check=True).stdout
        deadline = time.monotonic() + 10
        while len(self.calls()) < calls_expected and time.monotonic() < deadline:
            time.sleep(0.05)
        time.sleep(0.5)  # a duplicate start would show up here
        return out

    def test_first_start_resumes_stage_one_and_a_second_start_starts_nothing(self):
        out = self.run_script(3)
        self.assertIn("recorder started", out)
        self.assertIn("archive stage 1 fetch started", out)
        self.assertIn("archive sync loop started", out)
        self.assertEqual(self.names(), ["fetch 1", "loop", "recorder"])
        out = self.run_script(3)
        self.assertIn("recorder already running", out)
        self.assertIn("archive fetch already running", out)
        self.assertIn("archive sync loop already running", out)
        self.assertEqual(self.names(), ["fetch 1", "loop", "recorder"])

    def test_a_stopped_recorder_is_started_again(self):
        self.run_script(3)
        self.stop("recorder")
        out = self.run_script(4)
        self.assertIn("recorder started", out)
        self.assertIn("archive fetch already running", out)
        self.assertEqual(self.names(), ["fetch 1", "loop", "recorder", "recorder"])

    def test_completed_stage_starts_no_fetch(self):
        (DATA / "archive" / "manifests" / "stage1.complete").write_text("done\n")
        out = self.run_script(2)
        self.assertNotIn("fetch", out)
        self.assertEqual(self.names(), ["loop", "recorder"])

    def test_script_uses_no_pgrep(self):
        commands = [line for line in SCRIPT.read_text().splitlines() if not line.lstrip().startswith("#")]
        self.assertEqual([line for line in commands if "pgrep" in line], [])

    def test_xv_tops_starts_one_process_per_venue_beside_the_recorder(self):
        (DATA / "recorder" / "xv_tops.py").write_text(FAKE_XV)
        out = self.run_script(8)
        self.assertIn("recorder started", out.splitlines())
        self.assertEqual([line for line in out.splitlines() if line.startswith("xv tops recorder started")],
                         [f"xv tops recorder started ({v})" for v in ("binance", "bybit", "okx", "kraken-btc-eth", "kraken-other")])
        self.assertEqual(self.names(), sorted(["fetch 1", "loop", "recorder"] + XV))
        out = self.run_script(8)
        self.assertIn("recorder already running", out)
        self.assertEqual(len([line for line in out.splitlines() if line.startswith("xv tops recorder already running")]), 5)
        self.assertNotIn("xv tops recorder started", out)
        self.assertEqual(self.names(), sorted(["fetch 1", "loop", "recorder"] + XV))

    def test_a_stopped_venue_is_started_again_alone(self):
        (DATA / "recorder" / "xv_tops.py").write_text(FAKE_XV)
        self.run_script(8)
        self.stop("xv-okx")
        out = self.run_script(9)
        self.assertIn("recorder already running", out)
        self.assertEqual([line for line in out.splitlines() if "xv tops recorder started" in line],
                         ["xv tops recorder started (okx)"])
        self.assertEqual(self.names(), sorted(["fetch 1", "loop", "recorder", "xv-okx"] + XV))

    def test_a_stopped_recorder_does_not_disturb_xv_tops(self):
        (DATA / "recorder" / "xv_tops.py").write_text(FAKE_XV)
        self.run_script(8)
        self.stop("recorder")
        out = self.run_script(9)
        self.assertIn("recorder started", out.splitlines())
        self.assertNotIn("xv tops recorder started", out)
        self.assertEqual(self.names(), sorted(["fetch 1", "loop", "recorder", "recorder"] + XV))

    def test_without_xv_tops_nothing_starts_for_it(self):
        out = self.run_script(3)
        self.assertNotIn("xv", out)
        self.assertEqual(self.names(), ["fetch 1", "loop", "recorder"])


class StartScriptTextTests(unittest.TestCase):
    """What the script says about xv_tops.py, read as text (runs everywhere, no /data needed)."""

    def test_xv_tops_starts_one_process_per_venue_each_with_its_own_lock_check(self):
        text = SCRIPT.read_bytes()
        self.assertNotIn(b"\r", text)  # sh needs LF line ends
        lines = text.decode().splitlines()
        start = lines.index("if [ -f /data/recorder/xv_tops.py ]; then")
        block = [line.strip() for line in lines[start:start + 13]]
        self.assertEqual(block[1], "for v in binance bybit okx kraken-btc-eth kraken-other; do")
        self.assertEqual(block[2], 'if held "/data/tape/.xv-$v.lock"; then')
        self.assertEqual(block[3], 'echo "xv tops recorder already running ($v)"')
        self.assertEqual(block[6], 'case "$v" in kraken-*) option=--worker ;; *) option=--venue ;; esac')
        self.assertEqual(block[7], 'nohup setsid "$PY" -I /data/recorder/xv_tops.py "$option" "$v" >/dev/null 2>&1 < /dev/null &')
        self.assertTrue(block[9].startswith('if held "/data/tape/.xv-$v.lock"; then echo "xv tops recorder started ($v)"'))
        self.assertEqual(block[10:13], ["fi", "done", "fi"])
        self.assertNotIn(".xv.lock", text.decode())  # no single-process lock is left
        self.assertLess(lines.index('if held /data/tape/.lock; then'), start)  # after the recorder's own block
        self.assertLess(start, lines.index("if [ -f /data/archive/mirror.py ]; then"))


if __name__ == "__main__":
    unittest.main()
