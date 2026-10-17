"""Mutation runner of the concurrency adversary (review label conc). Works ONLY on the copy.

A mutation is (id, relative path under work/, old text, new text, test files). The text must occur
exactly once. The file is restored from its original BYTES after each run and re-hashed.
"""

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent / "work"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
MD = "tests/unit/marketdata/"

AREA = {
    "link": [MD + n for n in ("test_link.py", "test_rotation.py", "test_supervisor_core.py", "test_supervisor_reconnect.py", "test_supervisor_watchdog.py", "test_supervisor_rotation.py", "test_supervisor_lifecycle.py", "test_ingest.py", "test_subscriptions.py")],
    "book": [MD + n for n in ("test_book_sync_core.py", "test_book_sync_generations.py", "test_book_sync_hub.py", "test_book_sync_replay.py", "test_book_hooks.py", "test_snapshots.py", "test_resync.py", "test_topcheck.py")],
    "feeds": [MD + n for n in ("test_feeds.py", "test_events.py", "test_health.py")],
    "hub": [MD + n for n in ("test_session.py", "test_clock_sync.py", "test_reconcile.py", "test_refresh.py", "test_hub_startup.py", "test_hub_verdicts.py", "test_hub_api.py", "test_publisher.py", "test_restmeter.py", "test_loopmon.py")],
    "all": [MD],
}

S = "src/trader/marketdata/"
MUTATIONS = [
    # ---- link.py / supervisor.py -------------------------------------------------------------
    ("M01 no 1 s spacing between attempts to a host", S + "link.py",
     "start = max(start, window[-1] + self._spacing_ns)", "start = max(start, window[-1])", "link"),
    ("M02 hourly reconnect cap off by one", S + "link.py",
     "if len(counted) >= self._max:", "if len(counted) > self._max:", "link"),
    ("M03 backoff resets on any live period", S + "link.py",
     "if (\n            self._live_since is not None\n            and now_mono_ns - self._live_since >= BACKOFF_RESET_AFTER_NS\n        ):",
     "if self._live_since is not None:", "link"),
    ("M04 backoff without jitter", S + "link.py",
     "unit = _unit(self._jitter())", "unit = 1.0", "link"),
    ("M05 silence abort boundary >=", S + "link.py",
     "if now_mono_ns - self._last_canary > self._settings.silence_abort_ns:",
     "if now_mono_ns - self._last_canary >= self._settings.silence_abort_ns:", "link"),
    ("M06 overdue control reply never detected", S + "link.py",
     "pending_since_ns is not None\n            and now_mono_ns - pending_since_ns > self._settings.first_msg_deadline_ns",
     "False", "link"),
    ("M07 resume guard: late tick never detected", S + "link.py",
     "if mono_delta > self._tick_ns + self._late_ns:", "if False:", "link"),
    ("M08 Retry-After ignored", S + "link.py",
     "delay = max(_retry_after_ns(failure.retry_after_s, default), ordinary)", "delay = ordinary", "link"),
    ("M09 418 does not block other hosts", S + "link.py",
     "ban_all_hosts=retry_class is RetryClass.BANNED,", "ban_all_hosts=False,", "link"),
    ("M10 session not aborted when a connection ends", S + "supervisor.py",
     "                conn.session.abort()\n            conn.watch.ended()",
     "                pass\n            conn.watch.ended()", "link"),
    ("M11 _reap does not wait for cancelled tasks", S + "supervisor.py",
     "        if tasks:\n            await asyncio.wait(tasks)", "        if tasks:\n            pass", "link"),
    ("M12 rotation: new generation never committed", S + "supervisor.py",
     "        parts.generations.commit(self.name, new.generation)\n", "        pass\n", "link"),
    ("M13 rotation: no wait for the replacement to be live / deliver", S + "supervisor.py",
     "        if event.is_set():\n            return True\n        spawn = self._s.spawn",
     "        return True\n        spawn = self._s.spawn", "link"),
    ("M14 control send without timeout", S + "supervisor.py",
     "            async with asyncio.timeout(SEND_TIMEOUT_S):\n                await session.send_control(control)",
     "            if True:\n                await session.send_control(control)", "link"),
    ("M15 restart_link ignores the generation", S + "supervisor.py",
     "if current is None or current.generation != generation or current.session is None:",
     "if current is None or current.session is None:", "book"),
    ("M16 lost link leaves its data in the store", S + "supervisor.py",
     "        if self._carried:\n            parts.store.mark_connection_down(self.name)",
     "        if False:\n            parts.store.mark_connection_down(self.name)", "link"),
    ("M17 stop() does not cancel the tasks", S + "supervisor.py",
     "                for task in tasks:\n                    task.cancel()", "                for task in tasks:\n                    pass", "link"),
    ("M18 resume guard task never started", S + "supervisor.py",
     "self._guard_task = self._spawn(self._guard(), \"resume guard\")", "self._guard_task = None", "link"),
    ("M19 _serve does not reap its tasks", S + "supervisor.py",
     "            await self._reap(leftovers)", "            pass", "link"),
    # ---- book_sync.py / snapshots.py / resync.py ---------------------------------------------
    ("M20 three snapshots in flight", S + "snapshots.py",
     "MAX_IN_FLIGHT: Final = 2", "MAX_IN_FLIGHT: Final = 3", "book"),
    ("M21 no spacing between snapshot starts", S + "snapshots.py",
     "SPACING_NS: Final = 250 * NS_PER_MS", "SPACING_NS: Final = 0 * NS_PER_MS", "book"),
    ("M22 a refusal does not hold the scheduler back", S + "snapshots.py",
     "self._blocked_until_ns = max(self._blocked_until_ns, now + wait)", "pass", "book"),
    ("M23 a late snapshot is loaded into whatever build is current", S + "book_sync.py",
     "if entry is None or build is None or build.ticket != request.ticket:",
     "if entry is None or build is None:", "book"),
    ("M24 commit keeps the old generation", S + "book_sync.py",
     "        for key in [key for key in self._generations if key[0] == link and key[1] != generation]:\n            self._drop_generation(self._generations.pop(key))\n        self._counters.generations_committed += 1",
     "        self._counters.generations_committed += 1", "book"),
    ("M25 frames of an older generation create a generation", S + "book_sync.py",
     "if active is not None and number < active:\n            return None", "if False:\n            return None", "book"),
    ("M26 resync cap + 1", S + "resync.py",
     "if len(window) >= allowed:", "if len(window) > allowed:", "book"),
    ("M27 lost link keeps its books", S + "book_sync.py",
     "        self._counters.links_lost += 1\n        self._drop_link(link)", "        self._counters.links_lost += 1", "book"),
    ("M28 no semaphore on snapshot reads", S + "snapshots.py",
     "        async with self._slots:\n            await self._pace()", "        if True:\n            await self._pace()", "book"),
    ("M29 buffer overflow not counted", S + "book_sync.py",
     "        self._counters.build_overflows += 1\n", "        pass\n", "book"),
    # ---- feeds.py ----------------------------------------------------------------------------
    ("M30 conflation not counted", S + "feeds.py",
     "            self._latest[key] = item\n            self._conflated += 1", "            self._latest[key] = item", "feeds"),
    ("M31 cancelled getter swallows the wake-up", S + "feeds.py",
     "                if len(self) and not waiter.cancelled():\n                    self._wake_one()  # this getter was woken for an item it will not take",
     "                if False:\n                    self._wake_one()", "feeds"),
    ("M32 drop-oldest loses an item silently", S + "feeds.py",
     "            self._fifo.popleft()\n            self._dropped += 1", "            self._fifo.popleft()", "feeds"),
    # ---- session.py / clock_sync.py / reconcile.py -------------------------------------------
    ("M33 shutdown order: connections are stopped after the jobs", S + "session.py",
     "                await stop.wait()\n                await self._close_streams()\n", "                await stop.wait()\n", "hub"),
    ("M34 a crashed job restarts without a pause", S + "session.py",
     "await self._waiter.wait_until(self._clock.monotonic_ns() + RESTART_DELAY_NS)", "await asyncio.sleep(0)", "hub"),
    ("M35 invalidate does not schedule a new clock round", S + "clock_sync.py",
     "        self._last_round_ns = None\n        self._next_attempt_ns = 0\n        self._failures = 0\n        self._counters.invalidations += 1",
     "        self._last_round_ns = None\n        self._failures = 0\n        self._counters.invalidations += 1", "hub"),
    ("M36 no backoff after a failed clock round", S + "clock_sync.py",
     "self._next_attempt_ns = now + min(RETRY_MAX_NS, RETRY_INITIAL_NS << exponent)", "self._next_attempt_ns = now", "hub"),
    ("M37 recovery allowance of the reconciler off", S + "reconcile.py",
     "if len(times) >= self._settings.max_recoveries_per_hour:", "if False:", "hub"),
    ("M38 resubscribe not rationed", S + "session.py",
     "if last is not None and now - last < RESUBSCRIBE_MIN_INTERVAL_NS:", "if False:", "hub"),
    ("M39 stop() of the session never cancels the runner", S + "session.py",
     "            if pending:\n                runner.cancel()\n                _, pending = await asyncio.wait({runner}, timeout=STOP_WAIT_S)",
     "            if pending:\n                _, pending = await asyncio.wait({runner}, timeout=0.01)", "hub"),
    ("M40 start-cancel guard (control): none", S + "session.py",
     "            await entered.wait()", "            await entered.wait()", "hub"),
]

from mut2_defs import EXTRA  # noqa: E402

MUTATIONS = MUTATIONS + EXTRA


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_pytest(files: list[str], timeout_s: int) -> tuple[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{WORK / 'src'}{os.pathsep}{WORK}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [PY, "-X", "utf8", "-m", "pytest", *files, "-q", "-x", "-p", "no:cacheprovider", "--rootdir", str(WORK), "--no-header", "-o", "addopts=--strict-markers --strict-config --import-mode=importlib -m 'not probes and not soak'"]
    proc = subprocess.Popen(cmd, cwd=WORK, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    try:
        out, _ = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        out, _ = proc.communicate()
        return "HANG", out[-1500:]
    if proc.returncode == 0:
        return "SURVIVED", out[-300:]
    if proc.returncode == 5:
        return "NOTESTS", out[-300:]
    return "KILLED", out[-1500:]


def main() -> None:
    only = set(sys.argv[1:])
    results = []
    for mut_id, rel, old, new, area in MUTATIONS:
        key = mut_id.split()[0]
        if only and key not in only:
            continue
        path = WORK / rel
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        if text.count(old) != 1:
            results.append({"id": mut_id, "status": f"NOT APPLICABLE (count={text.count(old)})"})
            print(results[-1], flush=True)
            continue
        started = time.time()
        try:
            path.write_bytes(text.replace(old, new).encode("utf-8"))
            status, tail = run_pytest(AREA[area], 420)
            where = area
            if status == "SURVIVED" and area != "all":
                status, tail = run_pytest(AREA["all"], 900)
                where = "all"
        finally:
            path.write_bytes(original)
            assert sha(path) == digest, "restore failed"
        failing = [ln for ln in tail.splitlines() if ln.startswith("FAILED") or " failed" in ln or "Error" in ln][:3]
        results.append({"id": mut_id, "status": status, "run_against": where, "seconds": round(time.time() - started), "evidence": failing or tail[-160:].strip().splitlines()[-1:]})
        print(json.dumps(results[-1]), flush=True)
    (ROOT / "mut_results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
