"""restart-venues.sh (kr-design PLAN.md LA-KR6) with start-venues.sh and a fake venues.py in a temporary
folder: it finds the running loop and fetch by their locks and /proc/<pid>/fd (never pgrep), refuses when
a lock's pid is not the expected process, stops them with SIGTERM, waits until the locks are free, starts
again and requires the "started" lines; a failed start puts back the deploy's .sync-prev files and starts
the old ones. Nothing here touches a router or /data."""

import contextlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SCRIPT = HERE / "restart-venues.sh"
START = HERE / "start-venues.sh"

# Like venues.py: flock first, then the pid line ("<pid>\n", the file truncated by the holder only).
FAKE_APP = """
import fcntl, os, signal, sys, time
root = os.environ["VENUES_ROOT"]
cmd = " ".join(sys.argv[1:])
if os.environ.get("FAKE_IGNORE_TERM") == "1":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
name = ".venues-loop.lock" if sys.argv[1] == "loop" else ".venues.lock"
lock = open(os.path.join(root, name), "a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    with open(os.path.join(root, "calls"), "a") as f:
        f.write(f"refused {cmd} {os.getpid()}\\n")
    sys.exit(0)
lock.flush()
os.ftruncate(lock.fileno(), 0)
lock.write(f"{os.getpid()}\\n")
lock.flush()
with open(os.path.join(root, "calls"), "a") as f:
    f.write(f"{cmd} {os.getpid()}\\n")
time.sleep(300)
"""

CRASHING_APP = """
import os, sys
with open(os.path.join(os.environ["VENUES_ROOT"], "calls"), "a") as f:
    f.write("crashed " + " ".join(sys.argv[1:]) + "\\n")
sys.exit(3)
"""

# A process that is not venues.py but holds the loop lock (and writes its pid there).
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


def alive(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except FileNotFoundError:
        return False


class ScriptText(unittest.TestCase):
    def test_sh_n(self):
        if not shutil.which("sh"):
            self.skipTest("needs sh")
        result = subprocess.run(["sh", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_lf_endings_no_pgrep_no_delete_no_kill_9(self):
        text = SCRIPT.read_bytes()
        self.assertNotIn(b"\r", text)
        commands = [line for line in text.decode().splitlines() if not line.lstrip().startswith("#")]
        body = "\n".join(commands)
        for word in (r"\bpgrep\b", r"\bpkill\b", r"\bkillall\b", r"\brm\b", r"\brmdir\b", r"\bunlink\b", r"\btruncate\b",
                     r"-KILL\b", r"\s-9\b", r"SIGKILL", r"\bfind\b"):
            self.assertIsNone(re.search(word, body), word)
        self.assertIn('kill -TERM "$p"', body)
        self.assertIn("/proc/[0-9]*/fd/*", body)


@unittest.skipUnless(shutil.which("setsid") and shutil.which("nohup") and shutil.which("sh") and Path("/proc/self/fd").is_dir()
                     and hasattr(os, "fork"), "needs Linux: /proc, setsid, nohup and sh")
class RestartVenues(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "archive"
        self.app_dir = self.base / "app"
        self.app_dir.mkdir()
        shutil.copy(START, self.app_dir / "start-venues.sh")
        shutil.copy(SCRIPT, self.app_dir / "restart-venues.sh")
        self.app = self.app_dir / "venues.py"
        self.app.write_text(FAKE_APP)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("VENUES_", "RESTART_", "FAKE_"))}
        self.env |= {"VENUES_ROOT": str(self.root), "VENUES_PY": sys.executable, "RESTART_WAIT_S": "10"}
        self.foreign = []
        self.addCleanup(self.kill_all)

    # --- helpers
    def calls(self):
        path = self.root / "calls"
        return path.read_text().splitlines() if path.exists() else []

    def running(self):
        """{command: pid} of the fakes still alive."""
        out = {}
        for line in self.calls():
            if line.startswith(("refused", "crashed")):
                continue
            cmd, pid = line.rsplit(" ", 1)
            if alive(int(pid)):
                out[cmd] = int(pid)
        return out

    def kill_all(self):
        pids = [int(line.rsplit(" ", 1)[1]) for line in self.calls() if not line.startswith("crashed")] + [p.pid for p in self.foreign]
        for pid in pids:
            with contextlib.suppress(ProcessLookupError, ValueError):
                os.kill(pid, signal.SIGKILL)
        for proc in self.foreign:
            with contextlib.suppress(Exception):
                proc.wait(timeout=5)

    def wait_running(self, commands):
        deadline = time.monotonic() + 15
        while sorted(self.running()) != sorted(commands) and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(sorted(self.running()), sorted(commands), self.calls())

    def start(self, commands):
        subprocess.run(["sh", str(self.app_dir / "start-venues.sh")], capture_output=True, text=True, timeout=60, env=self.env, check=True)
        self.wait_running(commands)
        return self.running()

    def restart(self, **env):
        return subprocess.run(["sh", str(self.app_dir / "restart-venues.sh")], capture_output=True, text=True, timeout=120,
                              env=self.env | env)

    def enable(self, text):
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "venues.enabled").write_text(text)

    def complete(self, venue):
        (self.root / "manifests").mkdir(parents=True, exist_ok=True)
        (self.root / "manifests" / f"{venue}.complete").write_text("done\n")

    # --- behaviour
    def test_the_loop_and_the_fetch_are_stopped_by_their_locks_and_started_again_with_kraken(self):
        self.enable("okx,bybit\n")
        self.complete("okx")
        before = self.start(["fetch bybit", "loop"])
        self.enable("okx,bybit,kraken\n")  # the deploy's new venues.enabled
        result = self.restart()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("venues: fetch bybit kraken started", result.stdout)
        self.assertIn("venues: sync loop started", result.stdout)
        self.assertEqual(result.stderr.strip().splitlines()[-1], "restart-venues: restarted")
        for pid in before.values():
            self.assertFalse(alive(pid), result.stdout)
        self.wait_running(["fetch bybit kraken", "loop"])
        self.assertTrue(set(self.running().values()).isdisjoint(before.values()))
        self.assertEqual(sorted(f"SIGTERM to pid {pid}" for pid in before.values()),
                         sorted(line.split(": ", 1)[1] for line in result.stdout.splitlines() if "SIGTERM" in line))

    def test_with_nothing_running_it_only_starts(self):
        self.enable("kraken\n")
        result = self.restart()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("SIGTERM", result.stdout)
        self.wait_running(["fetch kraken", "loop"])

    def test_with_every_venue_complete_only_the_loop_line_is_needed(self):
        self.enable("okx,kraken\n")
        self.complete("okx")
        self.complete("kraken")
        self.start(["loop"])
        result = self.restart()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.wait_running(["loop"])

    def test_a_lock_whose_pid_line_is_not_its_holder_is_refused_and_nothing_is_stopped(self):
        self.enable("okx\n")
        before = self.start(["fetch okx", "loop"])
        with open(self.root / ".venues-loop.lock", "w") as f:  # an unrelated pid on the pid line
            f.write(f"{os.getpid()}\n")
        result = self.restart()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("does not hold it", result.stdout)
        self.assertEqual(self.running(), before)
        self.assertNotIn("SIGTERM", result.stdout)
        self.assertEqual(len(self.calls()), 2)  # nothing started

    def test_a_holder_that_is_not_venues_py_is_refused_and_left_alone(self):
        self.root.mkdir(parents=True)
        proc = subprocess.Popen([sys.executable, "-I", "-c", FOREIGN, str(self.root / ".venues-loop.lock")], stdout=subprocess.PIPE, text=True)
        self.foreign.append(proc)
        self.assertEqual(proc.stdout.readline().strip(), "held")
        result = self.restart()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f"pid {proc.pid} holds", result.stdout)
        self.assertIsNone(proc.poll())
        self.assertEqual(self.calls(), [])

    def test_a_holder_without_a_pid_line_is_found_through_proc(self):
        # the venues.py running before RC-KR2 writes no pid line: its lock file is empty
        self.enable("okx\n")
        before = self.start(["fetch okx", "loop"])
        for name in (".venues.lock", ".venues-loop.lock"):
            os.truncate(self.root / name, 0)
        result = self.restart()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for pid in before.values():
            self.assertFalse(alive(pid))
        self.wait_running(["fetch okx", "loop"])

    def test_a_process_that_ignores_sigterm_ends_the_restart_with_nothing_started(self):
        self.enable("okx\n")
        self.complete("okx")
        self.env["FAKE_IGNORE_TERM"] = "1"
        before = self.start(["loop"])
        result = self.restart(RESTART_WAIT_S="2")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("still held after 2 s", result.stdout)
        self.assertEqual(self.running(), before)
        self.assertEqual(len(self.calls()), 1)

    def test_a_failed_start_puts_back_this_deploys_sync_prev_files_and_starts_the_old_ones(self):
        self.enable("okx\n")
        self.complete("okx")
        before = self.start(["loop"])
        # what the deploy does: keep the previous file as .sync-prev, move the new one in place
        shutil.copy2(self.app, self.app_dir / "venues.py.sync-prev")
        self.app.write_text(CRASHING_APP)
        (self.root / "venues.enabled.sync-prev").write_text("okx\n")
        self.enable("okx,kraken\n")
        result = self.restart(RESTART_VERIFY_S="3")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("did not take", result.stdout)
        self.assertIn(f"put back {self.app}", result.stdout)
        self.assertTrue(result.stderr.strip().splitlines()[-1].startswith("restart-venues: restart FAILED; started again"))
        self.assertEqual(self.app.read_text(), FAKE_APP)
        self.assertEqual((self.root / "venues.enabled").read_text(), "okx\n")
        self.assertFalse((self.app_dir / "venues.py.sync-prev").exists())
        self.assertFalse(alive(before["loop"]))
        self.wait_running(["loop"])  # the old files run again
        self.assertTrue((self.root / "manifests" / "okx.complete").exists())  # no data touched

    def test_an_old_sync_prev_from_an_earlier_deploy_is_kept(self):
        self.enable("okx\n")
        self.complete("okx")
        self.start(["loop"])
        old = self.app_dir / "start-venues.sh.sync-prev"
        old.write_text("# an earlier deploy's start script\n")
        self.app.write_text(CRASHING_APP)
        time.sleep(1.1)
        result = self.restart(RESTART_VERIFY_S="2", RESTART_PREV_MAX_AGE_S="0")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("from an earlier deploy", result.stdout)
        self.assertTrue(old.exists())
        self.assertEqual((self.app_dir / "start-venues.sh").read_bytes(), START.read_bytes())

    def test_a_start_without_the_fetch_line_naming_kraken_fails(self):
        self.enable("okx,kraken\n")
        self.complete("okx")
        (self.app_dir / "start-venues.sh").write_text('#!/bin/sh\necho "venues: sync loop started (pid 1)"\n')
        result = self.restart()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("no 'venues: fetch ... started' line naming kraken", result.stdout)

    def test_already_running_counts_as_a_failure(self):
        self.enable("okx\n")
        self.complete("okx")
        (self.app_dir / "start-venues.sh").write_text('#!/bin/sh\necho "venues: sync loop already running"\n')
        result = self.restart()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("already running after the stop", result.stdout)
        self.assertIn("no 'venues: sync loop started' line", result.stdout)


if __name__ == "__main__":
    unittest.main()
