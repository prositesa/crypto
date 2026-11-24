"""Real Linux sessions, launcher flocks and executable public-worker peers."""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import select
import signal
import socket
import stat
import subprocess
import sys
from pathlib import Path
from threading import Condition, Thread
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

SCRIPT = Path(__file__).resolve().parents[3] / "deploy/router/start-public-market.sh"
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
MODES = frozenset({"live", "ratios", "history", "archive", "reconcile", "deribit"})
PRIVATE_FILE = 0o600
PRIVATE_DIR = 0o700

PEER = """from __future__ import annotations
import argparse, fcntl, json, os, signal, socket, sys, threading
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("mode", nargs="?")
parser.add_argument("--root", type=Path)
parser.add_argument("--live-root", type=Path)
parser.add_argument("--archive-root", type=Path)
parser.add_argument("--output-root", type=Path)
parser.add_argument("--inventory", type=Path)
parser.add_argument("--initial-plan", type=Path)
args = parser.parse_args()
if Path(__file__).name == "public_market_reconcile.py":
    mode = "reconcile"
    args.root = args.output_root
elif Path(__file__).name == "public_deribit_recorder.py":
    mode = "deribit"
else:
    mode = "archive" if args.mode == "loop" else args.mode
endpoint = os.environ["FAKE_PUBLIC_ENDPOINT"]
transport = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)

def emit(event):
    try:
        os.fstat(9)
        inherited = True
    except OSError:
        inherited = False
    transport.sendto(json.dumps({"event": event, "mode": mode, "pid": os.getpid(),
        "parent": os.getppid(), "uid": os.getuid(), "group": os.getpgrp(),
        "session": os.getsid(0), "args": sys.argv[1:], "launcher_fd": inherited,
        "attempt": attempt}).encode(), endpoint)

args.root.mkdir(parents=True, exist_ok=True)
lock_path = args.root / (".function-unused" if mode == "archive" else f".{mode}.lock")
if mode == "archive":
    lock_path = args.root / "manifests/public-history/history.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
handle = lock_path.open("a", encoding="utf-8")
attempt = 0
try:
    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    emit("duplicate")
    raise SystemExit(51)
counter = Path(os.environ["FAKE_PUBLIC_COUNTERS"]) / mode
attempt = int(counter.read_text(encoding="ascii")) + 1 if counter.exists() else 1
counter.write_text(str(attempt), encoding="ascii")
if (mode == os.environ.get("FAKE_PUBLIC_FAIL_MODE")
        and attempt <= int(os.environ.get("FAKE_PUBLIC_FAIL_COUNT", "0"))):
    emit("failed")
    raise SystemExit(7)
stopped = threading.Event()
signal.signal(signal.SIGTERM, lambda *_: stopped.set())
signal.signal(signal.SIGINT, lambda *_: stopped.set())
emit("ready")
stopped.wait()
emit("stopped")
transport.close()
handle.close()
"""


class Workers:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.recorder = root / "recorder"
        self.data = root / "data"
        self.run = root / "run"
        self.counters = root / "counters"
        self.recorder.mkdir()
        self.counters.mkdir()
        self.inventory = self.recorder / "market-symbols.json"
        self.inventory.write_bytes(b'{"symbols":["PINNED-INVENTORY-FIXTURE"]}\n')
        self.endpoint = root / "events.sock"
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.socket.bind(str(self.endpoint))
        self.condition = Condition()
        self.events: list[dict[str, Any]] = []
        self.error: BaseException | None = None
        self.reading = Thread(target=self.read_events)
        self.reading.start()
        self.handles: dict[int, int] = {}
        self.processes: list[subprocess.Popen[str]] = []
        self.env = {
            **os.environ,
            "PUBLIC_MARKET_RECORDER_DIR": str(self.recorder),
            "PUBLIC_MARKET_DATA_DIR": str(self.data),
            "PUBLIC_MARKET_RUN_DIR": str(self.run),
            "PUBLIC_MARKET_PYTHON": sys.executable,
            "FAKE_PUBLIC_ENDPOINT": str(self.endpoint),
            "FAKE_PUBLIC_COUNTERS": str(self.counters),
        }

    def install(self, *, collector: bool = True) -> None:
        if collector:
            (self.recorder / "public_market_recorder.py").write_text(PEER, encoding="utf-8")
        (self.recorder / "public_market_history.py").write_text(PEER, encoding="utf-8")
        (self.recorder / "public_market_reconcile.py").write_text(PEER, encoding="utf-8")
        (self.recorder / "public_deribit_recorder.py").write_text(PEER, encoding="utf-8")

    def read_events(self) -> None:
        try:
            while True:
                raw = self.socket.recv(65536)
                if raw == b"stop-test-reader":
                    return
                with self.condition:
                    self.events.append(json.loads(raw))
                    self.condition.notify_all()
        except BaseException as exc:  # noqa: BLE001 -- Propagate reader failures to the functional wait.
            with self.condition:
                self.error = exc
                self.condition.notify_all()

    def observe(self, predicate: Callable[[list[dict[str, Any]]], bool]) -> list[dict[str, Any]]:
        with self.condition:
            observed = self.condition.wait_for(
                lambda: self.error is not None or predicate(self.events), WAIT_S
            )
            diagnostics: dict[str, Any] = {"events": list(self.events)}
            if not observed:
                diagnostics["logs"] = {
                    str(path): path.read_text(encoding="utf-8", errors="replace")[-6000:]
                    for path in self.run.glob("*.log")
                    if not path.is_symlink()
                }
            assert observed, diagnostics
            assert self.error is None
            return list(self.events)

    def ready(self, expected: frozenset[str] = MODES) -> list[dict[str, Any]]:
        rows = self.observe(
            lambda events: {row["mode"] for row in events if row["event"] == "ready"} >= expected
        )
        return [row for row in rows if row["event"] == "ready"]

    def own(self, pid: int) -> None:
        if pid in self.handles:
            return
        try:
            descriptor = os.pidfd_open(pid)
        except ProcessLookupError:
            return  # A duplicate candidate may already have observed the held flock and exited.
        self.handles[pid] = descriptor

    def start(self) -> subprocess.CompletedProcess[str]:
        result = run_owned(
            ["/bin/sh", str(SCRIPT), "start"],
            env=self.env,
            timeout_s=WAIT_S,
            wait_for_handoff=True,
        )
        for line in result.stdout.splitlines():
            if " pid=" in line:
                self.own(int(line.rsplit(" pid=", 1)[1]))
        assert result.returncode == 0, result.stderr
        return result

    def foreground(self, mode: str) -> subprocess.Popen[str]:
        process = subprocess.Popen(
            ["/bin/sh", str(SCRIPT), "run", mode],
            env=self.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        self.processes.append(process)
        self.own(process.pid)
        return process

    def stop(self) -> None:
        # PID descriptors bind actual processes, including detached launcher candidates.
        # Never infer ownership from pgrep or signal a PID record after it is reused.
        for descriptor in self.handles.values():
            with contextlib.suppress(ProcessLookupError):
                signal.pidfd_send_signal(descriptor, signal.SIGTERM)
        overdue = []
        for pid, descriptor in self.handles.items():
            readable, _, _ = select.select([descriptor], [], [], WAIT_S)
            if not readable:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(pid, signal.SIGKILL)
                overdue.append(pid)
        for process in self.processes:
            process.communicate(timeout=WAIT_S)
        assert not overdue, f"owned startup supervisors exceeded functional stop wait: {overdue}"

    def close(self) -> None:
        try:
            self.stop()
        finally:
            for descriptor in self.handles.values():
                os.close(descriptor)
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
                sender.sendto(b"stop-test-reader", str(self.endpoint))
            self.reading.join(WAIT_S)
            assert not self.reading.is_alive()
            self.socket.close()


@pytest.fixture
def workers(tmp_path: Path) -> Iterator[Workers]:
    assert os.getuid() == 1000  # Official Linux gate's actual unprivileged process identity.
    rig = Workers(tmp_path)
    try:
        yield rig
    finally:
        rig.close()


def assert_held(path: Path) -> None:
    with path.open("a", encoding="utf-8") as handle, pytest.raises(BlockingIOError):
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def assert_free(path: Path) -> None:
    with path.open("a", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_default_start_is_idempotent_for_all_actual_cli_modes_with_private_logs(
    workers: Workers,
) -> None:
    workers.install()
    original = workers.inventory.read_bytes()
    workers.start()
    ready = workers.ready()
    assert {row["mode"] for row in ready} == MODES
    for row in ready:
        assert row["uid"] == 1000
        assert row["parent"] == row["session"] == row["group"]
        assert row["launcher_fd"] is False
        args = row["args"]
        if row["mode"] == "reconcile":
            assert args[0] == "loop"
            assert args[args.index("--live-root") + 1] == str(workers.data / "tape/public-market")
            assert args[args.index("--archive-root") + 1] == str(workers.data / "archive")
            assert args[args.index("--output-root") + 1] == str(workers.data / "tape/public-market")
        else:
            assert args[0] == (
                "--root"
                if row["mode"] == "deribit"
                else "loop"
                if row["mode"] == "archive"
                else row["mode"]
            )
        expected_root = workers.data / (
            "archive" if row["mode"] == "archive" else "tape/public-market"
        )
        if row["mode"] != "reconcile":
            assert args[args.index("--root") + 1] == str(expected_root)
        if row["mode"] != "deribit":
            assert args[args.index("--inventory") + 1] == str(workers.inventory)
        if row["mode"] == "archive":
            assert args[args.index("--initial-plan") + 1] == str(
                workers.recorder / "aggTrades-seed-plan.json"
            )
        assert_held(workers.run / f"{row['mode']}.launcher.lock")
        assert stat.S_IMODE((workers.run / f"{row['mode']}.log").stat().st_mode) == PRIVATE_FILE
    second = workers.start()
    assert second.stdout.count("startup requested") == 6
    # The duplicate candidates' own process descriptors become readable only after
    # the real flock refusal/exit; no timer is used as a proxy for idempotence.
    active = {row["parent"] for row in ready}
    for pid, descriptor in workers.handles.items():
        if pid not in active:
            assert select.select([descriptor], [], [], WAIT_S)[0]
    assert not any(row["event"] == "duplicate" for row in workers.events)
    assert all((workers.counters / mode).read_text(encoding="ascii") == "1" for mode in MODES)
    assert workers.inventory.read_bytes() == original
    assert stat.S_IMODE(workers.run.stat().st_mode) == PRIVATE_DIR
    assert stat.S_IMODE((workers.run / "startup.log").stat().st_mode) == PRIVATE_FILE


def test_one_worker_failure_retries_without_stopping_other_actual_workers(workers: Workers) -> None:
    workers.install()
    workers.env.update(FAKE_PUBLIC_FAIL_MODE="ratios", FAKE_PUBLIC_FAIL_COUNT="2")
    workers.start()
    healthy = workers.ready(frozenset({"live", "history", "archive", "reconcile", "deribit"}))
    first_pids = {row["mode"]: row["pid"] for row in healthy}
    ready = workers.ready()
    assert next(row for row in ready if row["mode"] == "ratios")["attempt"] == 3
    assert {row["mode"]: row["pid"] for row in ready if row["mode"] != "ratios"} == first_pids
    failures = [row for row in workers.events if row["event"] == "failed"]
    assert [row["attempt"] for row in failures] == [1, 2]
    log = (workers.run / "ratios.log").read_text(encoding="utf-8")
    assert "status=7 retry_seconds=1" in log
    assert "status=7 retry_seconds=2" in log


def test_missing_collector_exec_does_not_block_archive_and_recovers_when_file_arrives(
    workers: Workers,
) -> None:
    workers.install(collector=False)
    workers.start()
    workers.ready(frozenset({"archive"}))
    workers.install()
    ready = workers.ready()
    assert {row["mode"] for row in ready} == MODES
    assert not any(row["event"] == "duplicate" for row in workers.events)


@pytest.mark.parametrize("mode", sorted(MODES))
def test_foreground_launcher_lock_refuses_duplicate_and_term_reaps_worker(
    workers: Workers, mode: str
) -> None:
    workers.install()
    first = workers.foreground(mode)
    ready = workers.ready(frozenset({mode}))
    assert_held(workers.run / f"{mode}.launcher.lock")
    duplicate = workers.foreground(mode)
    stdout, stderr = duplicate.communicate(timeout=WAIT_S)
    assert duplicate.returncode == 0, stderr
    assert "already running" in stdout
    first.terminate()
    first.communicate(timeout=WAIT_S)
    assert first.returncode == 0
    workers.observe(
        lambda events: any(
            row["event"] == "stopped" and row["pid"] == ready[0]["pid"] for row in events
        )
    )
    assert_free(workers.run / f"{mode}.launcher.lock")
    app_lock = (
        workers.data / "archive/manifests/public-history/history.lock"
        if mode == "archive"
        else workers.data / "tape/public-market" / f".{mode}.lock"
    )
    assert_free(app_lock)
    assert not any(row["event"] == "duplicate" for row in workers.events)


def test_term_during_failed_worker_backoff_releases_launcher_without_new_exec(
    workers: Workers,
) -> None:
    workers.install()
    workers.env.update(FAKE_PUBLIC_FAIL_MODE="ratios", FAKE_PUBLIC_FAIL_COUNT="999")
    process = workers.foreground("ratios")
    workers.observe(lambda events: any(row["event"] == "failed" for row in events))
    process.terminate()
    process.communicate(timeout=WAIT_S)
    assert process.returncode == 0
    assert_free(workers.run / "ratios.launcher.lock")
    assert not any(row["event"] == "ready" for row in workers.events)


def test_bad_mode_and_unowned_foreground_session_refuse_before_worker_start(
    workers: Workers,
) -> None:
    workers.install()
    bad = workers.foreground("not-a-mode")
    stdout, stderr = bad.communicate(timeout=WAIT_S)
    assert bad.returncode == 1
    assert "unknown mode" in stdout + stderr
    unowned = run_owned(
        ["/bin/sh", str(SCRIPT), "run", "live"],
        env=workers.env,
        timeout_s=WAIT_S,
        as_session_leader=False,
    )
    assert unowned.returncode == 1
    assert "owned setsid session" in unowned.stderr
    assert not workers.events


def test_linux_shell_syntax_is_valid() -> None:
    checked = run_owned(
        ["/bin/sh", "-n", str(SCRIPT)],
        timeout_s=WAIT_S,
    )
    assert checked.returncode == 0, checked.stderr


def test_foreign_log_symlink_is_refused_without_modifying_its_target(workers: Workers) -> None:
    workers.install()
    workers.run.mkdir()
    preserved = workers.root / "existing-data"
    preserved.write_bytes(b"owned history must stay unchanged")
    (workers.run / "live.log").symlink_to(preserved)
    process = workers.foreground("live")
    stdout, stderr = process.communicate(timeout=WAIT_S)
    assert process.returncode == 1
    assert "symlink" in stdout + stderr
    assert preserved.read_bytes() == b"owned history must stay unchanged"
    assert not workers.events
    assert_free(workers.run / "live.launcher.lock")
