"""Real Linux sessions, launcher flocks and executable public-worker peers."""

from __future__ import annotations

import array
import contextlib
import errno
import fcntl
import json
import os
import select
import signal
import socket
import stat
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Condition, Event, Thread
from typing import TYPE_CHECKING, Any

import pytest

from tests.support import owned_subprocess
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

SCRIPT = Path(__file__).resolve().parents[3] / "deploy/router/start-public-market.sh"
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
MODES = frozenset({"live", "ratios", "history", "archive", "reconcile", "deribit"})
PRIVATE_FILE = 0o600
PRIVATE_DIR = 0o700
FD_COUNT = 2
LOG_TAIL = 6000

INTERPRETER = """import array,json,os,select,signal,socket,sys
if os.environ.get('FAKE_INTERPRETER_IGNORE_TERM')=='1':
    signal.signal(signal.SIGTERM,signal.SIG_IGN)
sid=os.getsid(0);group=os.getpgid(0)
if sid==group and sid>1 and os.getpid()!=sid and os.getppid()==sid:
    fds=array.array('i',[os.pidfd_open(sid),os.pidfd_open(os.getpid())])
    with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as channel:
        channel.settimeout(float(os.environ['FAKE_PUBLIC_WAIT_S']))
        channel.bind('\\0fixture-python-'+str(os.getpid()))
        channel.connect(os.environ['FAKE_PUBLIC_ENDPOINT'])
        channel.sendmsg([json.dumps({'control':'own','supervisor':sid,'sender':os.getpid(),
            'term_ignored':signal.getsignal(signal.SIGTERM)==signal.SIG_IGN}).encode('utf-8')],
            [(socket.SOL_SOCKET,socket.SCM_RIGHTS,fds)])
        admitted=channel.recv(16)==b'owned'
    for fd in fds:os.close(fd)
    if not admitted:raise SystemExit('fixture ownership refused')
elif '-c' not in sys.argv:
    raise SystemExit('fixture worker has no live supervisor')
argv=[os.environ['FAKE_REAL_PYTHON'],*sys.argv[1:]]
os.execv(argv[0].encode('utf-8'),[arg.encode('utf-8') for arg in argv])
"""

PEER = """from __future__ import annotations
import argparse, faulthandler, fcntl, json, os, signal, socket, sys, threading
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
faulthandler.register(signal.SIGUSR1, all_threads=True)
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
        self.handles: dict[int, int] = {}
        self.delegates: list[int] = []
        self.stopping = False
        self.admissions: dict[int, dict[str, Any]] = {}
        self.host_before = self.host_sample()
        self.processes: list[subprocess.Popen[str]] = []
        self.python = root / "python-peer"
        self.python.write_text(f"#!{sys.executable}\n" + INTERPRETER, encoding="utf-8")
        self.python.chmod(0o700)
        self.env = {
            **os.environ,
            "PUBLIC_MARKET_RECORDER_DIR": str(self.recorder),
            "PUBLIC_MARKET_DATA_DIR": str(self.data),
            "PUBLIC_MARKET_RUN_DIR": str(self.run),
            "PUBLIC_MARKET_PYTHON": str(self.python),
            "FAKE_REAL_PYTHON": sys.executable,
            "FAKE_PUBLIC_WAIT_S": str(WAIT_S),
            "FAKE_PUBLIC_ENDPOINT": str(self.endpoint),
            "FAKE_PUBLIC_COUNTERS": str(self.counters),
        }
        self.reading = Thread(target=self.read_events)
        self.reading.start()

    def descriptors(self) -> list[int]:
        with self.condition:
            return [*self.handles.values(), *self.delegates]

    def retain(self, row: dict[str, Any], received: list[int], address: str | bytes) -> None:
        if len(received) != FD_COUNT:
            raise ValueError("two native ownership descriptors required")
        parent, worker = received
        with self.condition:
            pid = row["supervisor"]
            if pid in self.handles:
                os.close(parent)
            else:
                self.handles[pid] = parent
            retained_parent = self.handles[pid]
            self.delegates.append(worker)
            received.clear()  # Actual ownership moved to the fixture before ACK.
            stopping = self.stopping or bool(select.select([retained_parent], [], [], 0)[0])
            self.admissions[worker] = {**row, "accepted": not stopping}
            self.condition.notify_all()
        try:
            self.socket.sendto(b"stop" if stopping else b"owned", address)
        except OSError as error:
            if error.errno != errno.ECONNREFUSED or not select.select([worker], [], [], 0)[0]:
                raise
        if stopping:
            # Rejected interpreter has not executed a worker. During supervisor
            # shutdown it can inherit ignored TERM; retirement must not depend on
            # that disposition. The supervisor still receives its graceful TERM.
            with contextlib.suppress(ProcessLookupError):
                signal.pidfd_send_signal(worker, signal.SIGKILL)
            with contextlib.suppress(ProcessLookupError):
                signal.pidfd_send_signal(retained_parent, signal.SIGTERM)

    def install(self, *, collector: bool = True) -> None:
        if collector:
            (self.recorder / "public_market_recorder.py").write_text(PEER, encoding="utf-8")
        (self.recorder / "public_market_history.py").write_text(PEER, encoding="utf-8")
        (self.recorder / "public_market_reconcile.py").write_text(PEER, encoding="utf-8")
        (self.recorder / "public_deribit_recorder.py").write_text(PEER, encoding="utf-8")

    def read_events(self) -> None:
        try:
            while True:
                received: list[int] = []
                try:
                    raw, ancillary, flags, address = self.socket.recvmsg(
                        65536,
                        socket.CMSG_SPACE(FD_COUNT * array.array("i").itemsize),
                        socket.MSG_CMSG_CLOEXEC,
                    )
                    for level, kind, data in ancillary:
                        if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                            descriptors = array.array("i")
                            descriptors.frombytes(data)
                            received.extend(descriptors)
                    if flags & socket.MSG_CTRUNC:
                        raise ValueError("ownership descriptor message truncated")
                    if raw == b"stop-test-reader":
                        return
                    row = json.loads(raw)
                    if row.get("control") == "own":
                        self.retain(row, received, address)
                    else:
                        with self.condition:
                            self.events.append(row)
                            self.condition.notify_all()
                finally:
                    for descriptor in received:
                        os.close(descriptor)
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
                    str(path): path.read_text(encoding="utf-8", errors="replace")[-LOG_TAIL:]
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
        with self.condition:
            if pid in self.handles:
                return
            try:
                descriptor = os.pidfd_open(pid)
            except ProcessLookupError:
                return
            self.handles[pid] = descriptor

    def start(self) -> subprocess.CompletedProcess[str]:
        try:
            result = run_owned(
                ["/bin/sh", str(SCRIPT), "start"],
                env=self.env,
                timeout_s=WAIT_S,
                wait_for_handoff=True,
            )
        except BaseException as original:
            try:
                self.stop()
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve both cancellation/request and actual cleanup failure.
                raise BaseExceptionGroup(
                    "request and delegated cleanup failed", [original, cleanup]
                ) from None
            raise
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
            encoding="utf-8",
            start_new_session=True,
        )
        self.processes.append(process)
        self.own(process.pid)
        return process

    def stop(self) -> None:
        # PID descriptors bind actual processes, including detached launcher candidates.
        # Never infer ownership from pgrep or signal a PID record after it is reused.
        with self.condition:
            self.stopping = True
        for descriptor in self.descriptors():
            with contextlib.suppress(ProcessLookupError):
                signal.pidfd_send_signal(descriptor, signal.SIGTERM)
        overdue = []
        evidence: dict[int, dict[str, str]] = {}
        for descriptor in self.descriptors():
            readable, _, _ = select.select([descriptor], [], [], WAIT_S)
            if not readable:
                try:
                    evidence[descriptor] = self.process_evidence(descriptor)
                except OSError as error:
                    evidence[descriptor] = {"diagnostic_refused": repr(error)}
                finally:
                    with contextlib.suppress(ProcessLookupError):
                        signal.pidfd_send_signal(descriptor, signal.SIGKILL)
                assert select.select([descriptor], [], [], WAIT_S)[0]
                overdue.append(descriptor)
        for process in self.processes:
            process.communicate(timeout=WAIT_S)
        assert not overdue, {
            "overdue": evidence,
            "reader_error": repr(self.error),
            "events": self.events[-20:],
        }

    def process_evidence(self, descriptor: int) -> dict[str, str]:
        info = Path(f"/proc/self/fdinfo/{descriptor}").read_text(encoding="utf-8")
        result = {
            "fdinfo": info,
            "role": "supervisor" if descriptor in self.handles.values() else "interpreter/worker",
            "admission": json.dumps(self.admissions.get(descriptor), sort_keys=True),
        }
        pid = next(int(line.split()[1]) for line in info.splitlines() if line.startswith("Pid:"))
        try:
            result["status"] = Path(f"/proc/{pid}/status").read_text(encoding="utf-8")
            result["cmdline"] = (
                Path(f"/proc/{pid}/cmdline")
                .read_bytes()
                .replace(b"\0", b" ")
                .decode("utf-8", errors="replace")
            )
            caught = next(
                int(line.split()[1], 16)
                for line in result["status"].splitlines()
                if line.startswith("SigCgt:")
            )
            if caught & (1 << (signal.SIGUSR1 - 1)):
                result["traceback"] = self.trace_before_kill(descriptor)
                sys.stdout.write("FIXTURE-NATIVE-TRACE " + json.dumps(result) + "\n")
                sys.stdout.flush()
        except FileNotFoundError:
            result["after_read"] = "process exited during diagnostic read"
        return result

    def trace_before_kill(self, descriptor: int) -> str:
        before = {path: path.stat().st_size for path in self.run.glob("*.log")}
        signal.pidfd_send_signal(descriptor, signal.SIGUSR1)
        with (
            owned_subprocess._timer(WAIT_S) as deadline,
            owned_subprocess._timer(
                owned_subprocess.HANDOFF_TICK_S, interval=owned_subprocess.HANDOFF_TICK_S
            ) as tick,
        ):
            poller = select.poll()
            poller.register(deadline, select.POLLIN)
            poller.register(tick, select.POLLIN)
            while True:
                for path, size in before.items():
                    if path.stat().st_size > size:
                        text = path.read_text(encoding="utf-8", errors="replace")[-LOG_TAIL:]
                        if "Current thread" in text or "Stack (most recent call first)" in text:
                            return text
                for ready, _event in poller.poll():
                    if ready == deadline:
                        return "USR1 trace not observed within functional diagnostic wait"
                    os.read(tick, owned_subprocess.TIMER_BYTES)

    @staticmethod
    def host_sample() -> dict[str, str]:
        result = {"loadavg": Path("/proc/loadavg").read_text(encoding="utf-8")}
        try:
            result["cpu_stat"] = Path("/sys/fs/cgroup/cpu.stat").read_text(encoding="utf-8")
        except FileNotFoundError:
            result["cpu_stat"] = "cgroup cpu.stat absent"
        return result

    def close(self) -> None:
        try:
            self.stop()
        finally:
            try:
                if self.reading.is_alive():
                    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
                        sender.settimeout(WAIT_S)
                        sender.sendto(b"stop-test-reader", str(self.endpoint))
                    self.reading.join(WAIT_S)
                    assert not self.reading.is_alive()
            finally:
                self.socket.close()
                try:
                    self.stop()  # Include late enrollment accepted before reader exit.
                finally:
                    for descriptor in self.descriptors():
                        os.close(descriptor)
                    if self.env.get("FAKE_PUBLIC_DIAGNOSTIC") == "1":
                        sys.stdout.write(
                            json.dumps(
                                {
                                    "host_before": self.host_before,
                                    "host_after": self.host_sample(),
                                    "admissions": self.admissions,
                                    "reader_error": repr(self.error),
                                }
                            )
                            + "\n"
                        )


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
    for pid, descriptor in list(workers.handles.items()):
        if pid not in active:
            assert select.select([descriptor], [], [], WAIT_S)[0]
    assert not any(row["event"] == "duplicate" for row in workers.events)
    assert all((workers.counters / mode).read_text(encoding="utf-8") == "1" for mode in MODES)
    assert workers.inventory.read_bytes() == original
    assert stat.S_IMODE(workers.run.stat().st_mode) == PRIVATE_DIR
    assert stat.S_IMODE((workers.run / "startup.log").stat().st_mode) == PRIVATE_FILE


@pytest.mark.parametrize("_trial", range(5))
def test_one_worker_failure_retries_without_stopping_other_actual_workers(
    workers: Workers, _trial: int
) -> None:
    workers.install()
    workers.env.update(
        FAKE_PUBLIC_FAIL_MODE="ratios", FAKE_PUBLIC_FAIL_COUNT="2", FAKE_PUBLIC_DIAGNOSTIC="1"
    )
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


def test_late_rejected_interpreter_with_ignored_term_is_retired(workers: Workers) -> None:
    workers.install()
    workers.env["FAKE_INTERPRETER_IGNORE_TERM"] = "1"
    with workers.condition:
        workers.stopping = True
    process = workers.foreground("live")
    stdout, stderr = process.communicate(timeout=WAIT_S)
    assert process.returncode == 0, stdout + stderr
    assert not workers.events
    assert all(select.select([descriptor], [], [], 0)[0] for descriptor in workers.descriptors())


@pytest.mark.parametrize("interruption", ["refusal", "cancel"])
def test_partial_handoff_exception_retires_delegated_services_and_preserves_foreign_session(
    workers: Workers,
    monkeypatch: pytest.MonkeyPatch,
    interruption: str,
) -> None:
    workers.install()
    marker = workers.root / "partial-request.json"
    code = """import json,os,signal,sys
from pathlib import Path
held=os.fork()
if held==0:
    signal.pause();os._exit(0)
Path(sys.argv[2]).write_text(json.dumps({'held':held,'owner':os.getpid()}),encoding='utf-8')
delegated=os.fork()
if delegated==0:
    os.setsid()
    os.execv(b'/bin/sh',[b'/bin/sh',sys.argv[1].encode('utf-8'),b'run',b'live'])
print('public-market startup requested: live pid='+str(delegated),flush=True)
"""
    actual_run = run_owned
    actual_getsid = os.getsid
    interrupt = Event()
    state: dict[str, int] = {}

    def request(
        _command: object, *, env: dict[str, str], timeout_s: float, wait_for_handoff: bool
    ) -> subprocess.CompletedProcess[str]:
        return actual_run(
            [sys.executable, "-I", "-X", "utf8", "-c", code, str(SCRIPT), str(marker)],
            env=env,
            timeout_s=timeout_s,
            wait_for_handoff=wait_for_handoff,
        )

    def getsid(pid: int) -> int:
        if interrupt.is_set() and pid == state["held"]:
            if interruption == "cancel":
                raise KeyboardInterrupt("partial handoff canceled")
            raise PermissionError("partial handoff inspection refused")
        return actual_getsid(pid)

    monkeypatch.setattr(sys.modules[__name__], "run_owned", request)
    monkeypatch.setattr(os, "getsid", getsid)
    foreign = subprocess.Popen(
        [sys.executable, "-I", "-c", "import signal;signal.pause()"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    foreign_fd = os.pidfd_open(foreign.pid)
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(workers.start)
            ready = workers.ready(frozenset({"live"}))
            state.update(json.loads(marker.read_text(encoding="utf-8")))
            assert actual_getsid(state["held"]) == state["owner"]
            supervisor = ready[0]["parent"]
            assert supervisor in workers.handles  # Native FD arrived before real worker exec.
            delegated = workers.descriptors()
            assert not select.select([workers.handles[supervisor]], [], [], 0)[0]
            interrupt.set()
            expected = KeyboardInterrupt if interruption == "cancel" else PermissionError
            with pytest.raises(expected, match="partial handoff"):
                future.result(timeout=WAIT_S)
            assert all(select.select([descriptor], [], [], 0)[0] for descriptor in delegated)
            try:
                held_fd = os.pidfd_open(state["held"])
            except ProcessLookupError:
                pass
            else:
                try:
                    assert select.select([held_fd], [], [], 0)[0]
                finally:
                    os.close(held_fd)
            assert foreign.poll() is None
            assert not select.select([foreign_fd], [], [], 0)[0]
    finally:
        with contextlib.suppress(ProcessLookupError):
            signal.pidfd_send_signal(foreign_fd, signal.SIGKILL)
        foreign.wait(timeout=WAIT_S)
        os.close(foreign_fd)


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
