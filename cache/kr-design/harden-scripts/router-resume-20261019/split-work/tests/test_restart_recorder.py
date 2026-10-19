"""restart-recorder.sh (kr-design PLAN.md LA-KR7) with the real start-recorder.sh and fake programs under /data:
it finds the recorder and the four xv tops processes by their locks and /proc/<pid>/fd (never pgrep), refuses when
a lock's pid is not the expected process, stops them with SIGTERM, waits until the locks are free, starts again and
requires "recorder started" plus four "xv tops recorder started" lines; a failed start puts back the deploy's
.sync-prev files and starts the old ones. It writes under /data, so the behaviour tests run only when
START_SCRIPT_TEST=1 (a test container with /data on a tmpfs, as for test_start_recorder.py). Never a router."""

import contextlib
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SCRIPT = HERE / "restart-recorder.sh"
START = HERE / "start-recorder.sh"
DATA = Path("/data")
VENUES = ("binance", "bybit", "okx", "kraken-btc-eth", "kraken-other")

# Like tape_recorder.py take_lock(): the lock opened "a", flock, then truncated and "<pid>\\n".
FAKE_RECORDER = """
import fcntl, os, sys, time
os.makedirs("/data/tape", exist_ok=True)
lock = open("/data/tape/.lock", "a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    with open("/data/calls", "a") as f: f.write("refused recorder\\n")
    sys.exit(0)
lock.truncate(0)
lock.write(f"{os.getpid()}\\n")
lock.flush()
with open("/data/calls", "a") as f: f.write(f"recorder {os.getpid()}\\n")
time.sleep(300)
"""

# Like xv_tops.py: one process per venue, its own lock opened "a", flock, then "<pid>\\n".
FAKE_XV = """
import fcntl, os, sys, time
assert sys.argv[1] in ("--venue", "--worker") and len(sys.argv) == 3, sys.argv
venue = sys.argv[2]
os.makedirs("/data/tape", exist_ok=True)
if venue.startswith("kraken-"):
    assert sys.argv[1] == "--worker"
    gate = open("/data/tape/.xv-kraken.lock", "a")
    fcntl.flock(gate, fcntl.LOCK_SH | fcntl.LOCK_NB)
lock = open(f"/data/tape/.xv-{venue}.lock", "a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    with open("/data/calls", "a") as f: f.write(f"refused xv-{venue}\\n")
    sys.exit(0)
os.ftruncate(lock.fileno(), 0)
lock.write(f"{os.getpid()}\\n")
lock.flush()
with open("/data/calls", "a") as f: f.write(f"xv-{venue} {os.getpid()}\\n")
time.sleep(300)
"""

CRASHING = """
import sys
with open("/data/calls", "a") as f: f.write("crashed\\n")
sys.exit(3)
"""

FOREIGN = """
import fcntl, os, sys, time
lock = open(sys.argv[1], "a")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
os.ftruncate(lock.fileno(), 0)
lock.write(f"{os.getpid()}\\n")
lock.flush()
print("held", flush=True)
time.sleep(300)
"""
ALL = sorted(["recorder"] + [f"xv-{v}" for v in VENUES])


def alive(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except FileNotFoundError:
        return False


class ScriptText(unittest.TestCase):
    """Read as text; runs everywhere."""

    def test_sh_n(self):
        if not shutil.which("sh"):
            self.skipTest("needs sh")
        result = subprocess.run(["sh", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_lf_endings_no_pgrep_no_delete_no_kill_9(self):
        text = SCRIPT.read_bytes()
        self.assertNotIn(b"\r", text)
        body = "\n".join(line for line in text.decode().splitlines() if not line.lstrip().startswith("#"))
        for word in (r"\bpgrep\b", r"\bpkill\b", r"\bkillall\b", r"\brm\b", r"\brmdir\b", r"\bunlink\b", r"\btruncate\b",
                     r"-KILL\b", r"\s-9\b", r"SIGKILL", r"\bfind\b"):
            self.assertIsNone(re.search(word, body), word)
        self.assertIn('kill -TERM "$p"', body)
        self.assertIn("/proc/[0-9]*/fd/*", body)

    def test_the_locks_and_programs_match_start_recorder(self):
        start = START.read_text()
        body = SCRIPT.read_text()
        self.assertIn('XV_VENUES="binance bybit okx kraken-btc-eth kraken-other"', body)
        self.assertIn("for v in binance bybit okx kraken-btc-eth kraken-other; do", start)
        self.assertIn('"/data/tape/.xv-$v.lock"', start)
        self.assertIn('LOCKS="$LOCKS $real/.xv-$v.lock"', body)
        self.assertIn('option=--worker', start)
        self.assertIn('words="--worker $v"', body)
        self.assertIn('echo "recorder started"', start)
        self.assertIn('echo "xv tops recorder started ($v)"', start)


@unittest.skipUnless(os.environ.get("START_SCRIPT_TEST") == "1", "writes under /data; runs in the test container")
class RestartRecorder(unittest.TestCase):
    def setUp(self):
        for child in DATA.iterdir():
            shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()
        venv = DATA / "recorder" / "venv" / "bin"
        venv.mkdir(parents=True)
        (venv / "python").symlink_to(sys.executable)
        rec = DATA / "recorder"
        (rec / "tape_recorder.py").write_text(FAKE_RECORDER)
        (rec / "xv_tops.py").write_text(FAKE_XV)
        shutil.copy(START, rec / "start-recorder.sh")
        shutil.copy(SCRIPT, rec / "restart-recorder.sh")
        (DATA / "calls").touch()
        self.foreign = []
        self.addCleanup(self.kill_all)

    def calls(self):
        return (DATA / "calls").read_text().splitlines()

    def running(self):
        out = {}
        for line in self.calls():
            if line.startswith(("refused", "crashed")):
                continue
            name, pid = line.rsplit(" ", 1)
            if alive(int(pid)):
                out[name] = int(pid)
        return out

    def kill_all(self):
        pids = [int(line.rsplit(" ", 1)[1]) for line in self.calls() if not line.startswith(("refused", "crashed"))]
        for pid in pids + [p.pid for p in self.foreign]:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
        for proc in self.foreign:
            proc.stdout.close()
            proc.wait(timeout=5)
        deadline = time.monotonic() + 10
        while any(alive(pid) for pid in pids) and time.monotonic() < deadline:
            time.sleep(0.05)

    def wait_running(self, names):
        deadline = time.monotonic() + 20
        while sorted(self.running()) != sorted(names) and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(sorted(self.running()), sorted(names), self.calls())

    def start(self):
        subprocess.run(["sh", str(DATA / "recorder" / "start-recorder.sh")], capture_output=True, text=True, timeout=60, check=True)
        self.wait_running(ALL)
        return self.running()

    def restart(self, **env):
        clean = {k: v for k, v in os.environ.items() if not k.startswith("RESTART_")}
        return subprocess.run(["sh", str(DATA / "recorder" / "restart-recorder.sh")], capture_output=True, text=True,
                              timeout=120, env=clean | env)

    def test_every_process_is_stopped_by_its_lock_and_started_again(self):
        before = self.start()
        result = self.restart()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lines = result.stdout.splitlines()
        self.assertIn("recorder started", lines)
        for v in VENUES:
            self.assertIn(f"xv tops recorder started ({v})", lines)
        self.assertEqual(result.stderr.strip().splitlines()[-1], "restart-recorder: restarted")
        self.assertEqual(sorted(line for line in lines if "SIGTERM" in line),
                         sorted(f"restart-recorder: SIGTERM to pid {pid}" for pid in before.values()))
        for pid in before.values():
            self.assertFalse(alive(pid))
        self.wait_running(ALL)
        self.assertTrue(set(self.running().values()).isdisjoint(before.values()))

    def test_with_nothing_running_it_only_starts(self):
        result = self.restart()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("SIGTERM", result.stdout)
        self.wait_running(ALL)

    def test_an_empty_recorder_lock_is_found_through_proc(self):
        # an empty pid line (a recorder stopped between its flock and its pid write, or a recorder from before
        # take_lock, which opened the lock with "w") is still found through /proc
        before = self.start()
        os.truncate(DATA / "tape" / ".lock", 0)
        result = self.restart()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(alive(before["recorder"]))
        self.wait_running(ALL)

    def test_a_lock_whose_pid_line_is_not_its_holder_is_refused_and_nothing_is_stopped(self):
        before = self.start()
        (DATA / "tape" / ".xv-okx.lock").write_text(f"{before['xv-bybit']}\n")
        result = self.restart()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("does not hold it", result.stdout)
        self.assertNotIn("SIGTERM", result.stdout)
        self.assertEqual(self.running(), before)
        self.assertEqual(len(self.calls()), 6)

    def test_a_holder_that_is_not_the_recorder_is_refused_and_left_alone(self):
        (DATA / "tape").mkdir()
        proc = subprocess.Popen([sys.executable, "-I", "-c", FOREIGN, "/data/tape/.lock"], stdout=subprocess.PIPE, text=True)
        self.foreign.append(proc)
        self.assertEqual(proc.stdout.readline().strip(), "held")
        result = self.restart()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f"pid {proc.pid} holds /data/tape/.lock but is not /data/recorder/tape_recorder.py", result.stdout)
        self.assertIsNone(proc.poll())
        self.assertEqual(self.calls(), [])

    def test_an_xv_process_of_another_venue_on_a_lock_is_refused(self):
        (DATA / "tape").mkdir()
        # xv_tops.py --venue bybit, but holding the okx lock
        code = FOREIGN.replace("lock = open(sys.argv[1]", "lock = open('/data/tape/.xv-okx.lock'")
        path = DATA / "recorder" / "xv_tops.py"
        path.write_text(code)
        proc = subprocess.Popen([sys.executable, "-I", str(path), "--venue", "bybit"], stdout=subprocess.PIPE, text=True)
        self.foreign.append(proc)
        self.assertEqual(proc.stdout.readline().strip(), "held")
        path.write_text(FAKE_XV)
        result = self.restart()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("is not /data/recorder/xv_tops.py --venue okx", result.stdout)
        self.assertIsNone(proc.poll())

    def test_a_failed_start_puts_back_this_deploys_sync_prev_files_and_starts_the_old_ones(self):
        before = self.start()
        rec = DATA / "recorder"
        shutil.copy2(rec / "tape_recorder.py", rec / "tape_recorder.py.sync-prev")  # as the deploy keeps it
        (rec / "tape_recorder.py").write_text(CRASHING)
        result = self.restart()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("recorder FAILED to start", result.stdout)
        self.assertIn("put back /data/recorder/tape_recorder.py", result.stdout)
        self.assertTrue(result.stderr.strip().splitlines()[-1].startswith("restart-recorder: restart FAILED; started again"))
        self.assertEqual((rec / "tape_recorder.py").read_text(), FAKE_RECORDER)
        self.assertFalse((rec / "tape_recorder.py.sync-prev").exists())
        for pid in before.values():
            self.assertFalse(alive(pid))
        self.wait_running(ALL)

    def test_a_process_that_will_not_stop_ends_the_restart_with_nothing_started(self):
        (DATA / "recorder" / "tape_recorder.py").write_text(FAKE_RECORDER.replace(
            "import fcntl, os, sys, time", "import fcntl, os, signal, sys, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)"))
        before = self.start()
        result = self.restart(RESTART_WAIT_S="2")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("still held after 2 s: /data/tape/.lock", result.stdout)
        self.assertEqual([line for line in result.stdout.splitlines() if " started" in line and not line.startswith("restart-recorder:")], [])
        self.assertTrue(alive(before["recorder"]))


if __name__ == "__main__":
    unittest.main()
