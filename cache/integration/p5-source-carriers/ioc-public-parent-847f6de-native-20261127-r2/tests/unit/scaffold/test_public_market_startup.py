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

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import (
    SIGNAL_NOTIFICATION,
    DescendantOwner,
    _setup_resources,
    run_owned,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

SCRIPT = Path(__file__).resolve().parents[3] / "deploy/router/start-public-market.sh"
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
MODES = frozenset({"live", "ratios", "history", "archive", "reconcile", "deribit", "liquidations"})
PRIVATE_FILE = 0o600
PRIVATE_DIR = 0o700
FD_COUNT = 2
LOG_TAIL = 6000


class _FaultSocket(socket.socket):
    """Actual native event/control socket with injectable allocation failure."""


INTERPRETER = """import array,fcntl,json,os,select,signal,socket,sys
if os.environ.get('FAKE_INTERPRETER_IGNORE_TERM')=='1':
    signal.signal(signal.SIGTERM,signal.SIG_IGN)
if os.environ.get('FAKE_BEFORE_ADMISSION_GATE'):
    gate=os.open(os.environ['FAKE_BEFORE_ADMISSION_GATE'],os.O_RDONLY)
    with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as notice:
        notice.sendto(b'{"event":"before-admission"}',os.environ['FAKE_PUBLIC_ENDPOINT'])
    fcntl.flock(gate,fcntl.LOCK_SH)
    os.close(gate)
sid=os.getsid(0);group=os.getpgid(0)
if sid==group and sid>1 and os.getpid()!=sid and os.getppid()==sid:
    fds=array.array('i',[os.pidfd_open(sid),os.pidfd_open(os.getpid())])
    with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as channel:
        channel.settimeout(float(os.environ['FAKE_PUBLIC_WAIT_S']))
        channel.bind('\\0fixture-python-'+str(os.getpid()))
        channel.connect(os.environ['FAKE_PUBLIC_ENDPOINT'])
        channel.sendmsg([json.dumps({'control':'own','supervisor':sid}).encode('utf-8')],
            [(socket.SOL_SOCKET,socket.SCM_RIGHTS,fds)])
        admitted=channel.recv(16)==b'owned'
    for fd in fds:os.close(fd)
    if not admitted:raise SystemExit('fixture ownership refused')
elif '-c' not in sys.argv:
    raise SystemExit('fixture worker has no live supervisor')
argv=[os.environ['FAKE_REAL_PYTHON'],*sys.argv[1:]]
os.execv(argv[0].encode('utf-8'),[arg.encode('utf-8') for arg in argv])
"""

PEER = (
    """from __future__ import annotations
import argparse, fcntl, json, os, select, signal, socket, sys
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
elif Path(__file__).name == "public_liquidation_recorder.py":
    mode = "liquidations"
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
attempt = 0
if mode == "archive" and os.environ.get("FAKE_BEFORE_HISTORY_LOCK_GATE"):
    emit("before-history-lock")
    with Path(os.environ["FAKE_BEFORE_HISTORY_LOCK_GATE"]).open("r", encoding="utf-8") as gate:
        fcntl.flock(gate,fcntl.LOCK_SH)
handle = lock_path.open("a", encoding="utf-8")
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
wake_read,wake_write=os.pipe2(os.O_NONBLOCK|os.O_CLOEXEC)
previous_wakeup=signal.set_wakeup_fd(wake_write)
"""
    + SIGNAL_NOTIFICATION
    + """
signal.signal(signal.SIGTERM,notify)
signal.signal(signal.SIGINT,notify)
emit("ready")
while not stopped:
    select.select([wake_read],[],[])
    os.read(wake_read,4096)
signal.set_wakeup_fd(previous_wakeup)
os.close(wake_read);os.close(wake_write)
emit("stopped")
transport.close()
handle.close()
"""
)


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
        with _setup_resources() as setup:
            self.socket = setup.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM))
            self.socket.bind(str(self.endpoint))
            self.condition = Condition()
            self.events: list[dict[str, Any]] = []
            self.error: BaseException | None = None
            self.handles: dict[int, int] = {}
            self.delegates: list[int] = []
            self.stopping = False
            self.closed = False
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
            self.owner = DescendantOwner()  # Established after files, before every startup launch.
            setup.callback(self.owner.close)
            try:
                self.reading.start()
            except BaseException as original:
                try:
                    self.close()
                except BaseException as cleanup:  # noqa: BLE001 -- Preserve initialization and ownership cleanup failure.
                    raise BaseExceptionGroup(
                        "fixture setup and cleanup failed", [original, cleanup]
                    ) from None
                raise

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
        (self.recorder / "public_liquidation_recorder.py").write_text(PEER, encoding="utf-8")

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
                owner=self.owner,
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

    def restart_archive(self) -> subprocess.CompletedProcess[str]:
        return self.restart("archive")

    def restart(self, mode: str) -> subprocess.CompletedProcess[str]:
        # The script finds its own worker; no PID is passed (manifest restart argv).
        assert mode in {"archive", "liquidations"}
        return run_owned(
            ["/bin/sh", str(SCRIPT), "restart", mode],
            env=self.env,
            timeout_s=WAIT_S,
        )

    def stop(self) -> None:
        # PID descriptors bind actual processes, including detached launcher candidates.
        # Never infer ownership from pgrep or signal a PID record after it is reused.
        with self.condition:
            self.stopping = True
        for descriptor in self.descriptors():
            with contextlib.suppress(ProcessLookupError):
                signal.pidfd_send_signal(descriptor, signal.SIGTERM)
        overdue = []
        for descriptor in self.descriptors():
            readable, _, _ = select.select([descriptor], [], [], WAIT_S)
            if not readable:
                with contextlib.suppress(ProcessLookupError):
                    signal.pidfd_send_signal(descriptor, signal.SIGKILL)
                assert select.select([descriptor], [], [], WAIT_S)[0]
                overdue.append(descriptor)
        for process in self.processes:
            process.communicate(timeout=WAIT_S)
        self.owner.stop()  # Includes detached supervisors before the first worker datagram.
        assert not overdue, f"owned startup process descriptors exceeded stop wait: {overdue}"

    def close(self) -> None:
        if self.closed:
            return
        failures: list[BaseException] = []
        try:
            self.stop()
        except BaseException as error:  # noqa: BLE001 -- Report all original/cleanup failures after joining.
            failures.append(error)
        try:
            self.owner.close()  # Drain/reap before closing the event reader.
        except BaseException as error:  # noqa: BLE001 -- Preserve ownership failures as well as request failures.
            failures.append(error)
        try:
            if self.reading.is_alive():
                with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
                    sender.settimeout(WAIT_S)
                    sender.sendto(b"stop-test-reader", str(self.endpoint))
                self.reading.join(WAIT_S)
                assert not self.reading.is_alive()
        except BaseException as error:  # noqa: BLE001 -- Reader must join without hiding earlier cleanup failures.
            failures.append(error)
        finally:
            self.socket.close()
            try:
                self.stop()  # Include late enrollment accepted before reader exit.
            except BaseException as error:  # noqa: BLE001 -- Report late cleanup together with prior errors.
                failures.append(error)
            finally:
                for descriptor in self.descriptors():
                    os.close(descriptor)
                self.closed = True
        if self.error is not None:
            failures.append(self.error)
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise BaseExceptionGroup("startup fixture cleanup failed", failures)


@pytest.fixture
def workers(tmp_path: Path) -> Iterator[Workers]:
    assert os.getuid() == 1000  # Official Linux gate's actual unprivileged process identity.
    rig = Workers(tmp_path)
    try:
        yield rig
    finally:
        rig.close()


def test_event_reader_start_failure_retires_the_prelaunch_private_owner(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actual_owner = DescendantOwner
    observed: list[DescendantOwner] = []
    retained: list[int] = []

    def factory() -> DescendantOwner:
        owner = actual_owner()
        observed.append(owner)
        retained.append(os.dup(owner.descriptor))
        return owner

    def refuse(_thread: Thread) -> None:
        raise RuntimeError("event reader resource refused")

    monkeypatch.setattr(sys.modules[__name__], "DescendantOwner", factory)
    monkeypatch.setattr(Thread, "start", refuse)
    try:
        with pytest.raises(RuntimeError, match="event reader resource refused"):
            Workers(tmp_path)
        assert len(observed) == 1
        assert observed[0].closed
        assert observed[0].process.returncode == 0
        assert select.select(retained, [], [], 0)[0] == retained
    finally:
        for descriptor in retained:
            os.close(descriptor)


@pytest.mark.parametrize("stage", ["owner-popen", "bind", "owner-popen-cleanup"])
def test_failed_fixture_initialization_closes_bound_socket_with_live_traceback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    sockets: list[socket.socket] = []

    def refuse_bind(_address: object) -> None:
        raise PermissionError(errno.EACCES, "event bind refused")

    def create(*args: Any, **kwargs: Any) -> socket.socket:
        channel = _FaultSocket(*args, **kwargs)
        if not sockets:
            if stage == "bind":
                monkeypatch.setattr(channel, "bind", refuse_bind)
            elif stage == "owner-popen-cleanup":
                close = channel.close

                def refuse_close() -> None:
                    close()
                    raise OSError(errno.EIO, "event cleanup refused")

                monkeypatch.setattr(channel, "close", refuse_close)
        sockets.append(channel)
        return channel

    def refuse_owner(*_args: Any, **_kwargs: Any) -> subprocess.Popen[bytes]:
        raise OSError(errno.EMFILE, "prelaunch owner creation refused")

    monkeypatch.setattr(socket, "socket", create)
    monkeypatch.setattr(subprocess, "Popen", refuse_owner)
    with pytest.raises((OSError, BaseExceptionGroup)) as failure:
        Workers(tmp_path)
    assert failure.value.__traceback__ is not None  # Failed self/thread cycle remains held here.
    assert sockets
    assert all(channel.fileno() == -1 for channel in sockets)
    if stage == "owner-popen-cleanup":
        assert isinstance(failure.value, BaseExceptionGroup)
        original, cleanup = failure.value.exceptions
        assert isinstance(original, OSError)
        assert original.errno == errno.EMFILE
        assert isinstance(cleanup, OSError)
        assert cleanup.errno == errno.EIO
    else:
        assert isinstance(failure.value, OSError)
        assert failure.value.errno == (errno.EACCES if stage == "bind" else errno.EMFILE)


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
                if row["mode"] in {"deribit", "liquidations"}
                else "loop"
                if row["mode"] == "archive"
                else row["mode"]
            )
        expected_root = workers.data / (
            "archive" if row["mode"] == "archive" else "tape/public-market"
        )
        if row["mode"] != "reconcile":
            assert args[args.index("--root") + 1] == str(expected_root)
        if row["mode"] in {"live", "archive", "reconcile"}:
            assert args[args.index("--inventory") + 1] == str(workers.inventory)
        else:
            assert "--inventory" not in args  # These workers never read the inventory.
        if row["mode"] == "archive":
            assert args[args.index("--initial-plan") + 1] == str(
                workers.recorder / "aggTrades-seed-plan.json"
            )
        assert_held(workers.run / f"{row['mode']}.launcher.lock")
        assert stat.S_IMODE((workers.run / f"{row['mode']}.log").stat().st_mode) == PRIVATE_FILE
    second = workers.start()
    assert second.stdout.count("startup requested") == 7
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


def test_one_worker_failure_retries_without_stopping_other_actual_workers(workers: Workers) -> None:
    workers.install()
    workers.env.update(FAKE_PUBLIC_FAIL_MODE="ratios", FAKE_PUBLIC_FAIL_COUNT="2")
    workers.start()
    healthy = workers.ready(MODES - {"ratios"})
    first_pids = {row["mode"]: row["pid"] for row in healthy}
    ready = workers.ready()
    assert next(row for row in ready if row["mode"] == "ratios")["attempt"] == 3
    assert {row["mode"]: row["pid"] for row in ready if row["mode"] != "ratios"} == first_pids
    failures = [row for row in workers.events if row["event"] == "failed"]
    assert [row["attempt"] for row in failures] == [1, 2]
    log = (workers.run / "ratios.log").read_text(encoding="utf-8")
    assert "status=7 retry_seconds=1" in log
    assert "status=7 retry_seconds=2" in log


def test_archive_restart_joins_old_worker_and_keeps_every_other_mode_and_supervisor(
    workers: Workers,
) -> None:
    workers.install()
    workers.start()
    original = workers.ready()
    archive = next(row for row in original if row["mode"] == "archive")
    old_worker = os.pidfd_open(archive["pid"])
    try:
        ownership: dict[str, Any] = {"supervisor_pid": archive["parent"]}
        try:
            launcher = workers.run / "archive.launcher.lock"
            expected_lock = launcher.stat()
            ownership["launcher"] = {
                "path": str(launcher),
                "dev": expected_lock.st_dev,
                "ino": expected_lock.st_ino,
            }
            process = Path("/proc") / str(archive["parent"])
            opened_lock = (process / "fd/9").stat()
            ownership["fd9"] = {"dev": opened_lock.st_dev, "ino": opened_lock.st_ino}
            ownership["fd9_fdinfo"] = (process / "fdinfo/9").read_text(encoding="utf-8")
        except OSError as error:
            ownership["capture_error"] = repr(error)
        result = workers.restart_archive()
        assert result.returncode == 0, {"stderr": result.stderr, "ownership": ownership}
        assert "worker retired" in result.stdout
        assert select.select([old_worker], [], [], 0)[0]
        rows = workers.observe(
            lambda events: any(
                row["event"] == "ready" and row["mode"] == "archive" and row["attempt"] == 2
                for row in events
            )
        )
        replacement = next(
            row
            for row in rows
            if row["event"] == "ready" and row["mode"] == "archive" and row["attempt"] == 2
        )
        assert replacement["pid"] != archive["pid"]
        assert replacement["parent"] == archive["parent"]
        assert {row["mode"]: row["pid"] for row in rows if row["event"] == "ready"} == {
            row["mode"]: replacement["pid"] if row["mode"] == "archive" else row["pid"]
            for row in original
        }
        assert not any(row["event"] == "duplicate" for row in rows)
        assert_held(workers.run / "archive.launcher.lock")
        assert_held(workers.data / "archive/manifests/public-history/history.lock")
    finally:
        os.close(old_worker)


def test_concurrent_archive_restart_requests_preserve_one_real_worker(workers: Workers) -> None:
    workers.install()
    workers.foreground("archive")
    original = workers.ready(frozenset({"archive"}))[0]
    with ThreadPoolExecutor(max_workers=2) as executor:
        requests = [executor.submit(workers.restart_archive) for _ in range(2)]
        results = [request.result(timeout=WAIT_S) for request in requests]
    assert all(result.returncode in {0, 1} for result in results), [
        (result.stdout, result.stderr) for result in results
    ]
    assert any(result.returncode == 0 and "worker retired" in result.stdout for result in results)
    for result in results:
        if result.returncode == 1:
            assert "refused" in result.stderr
            assert "worker retired" not in result.stdout

    def active_replacement(events: list[dict[str, Any]]) -> bool:
        stopped = {row["pid"] for row in events if row["event"] == "stopped"}
        active = [row for row in events if row["event"] == "ready" and row["pid"] not in stopped]
        return len(active) == 1 and active[0]["attempt"] >= 2

    rows = workers.observe(active_replacement)
    assert all(row["parent"] == original["parent"] for row in rows if row["event"] == "ready")
    assert not any(row["event"] == "duplicate" for row in rows)
    assert_held(workers.run / "archive.launcher.lock")
    assert_held(workers.data / "archive/manifests/public-history/history.lock")
    workers.stop()
    assert_free(workers.data / "archive/manifests/public-history/history.lock")


def test_liquidations_restart_joins_only_collector_and_preserves_original_supervisor_and_modes(
    workers: Workers,
) -> None:
    workers.install()
    workers.start()
    original = workers.ready()
    collector = next(row for row in original if row["mode"] == "liquidations")
    old_worker = os.pidfd_open(collector["pid"])
    try:
        result = workers.restart("liquidations")
        assert result.returncode == 0, result.stderr
        assert "worker retired" in result.stdout
        assert select.select([old_worker], [], [], 0)[0]
        rows = workers.observe(
            lambda events: any(
                row["event"] == "ready" and row["mode"] == "liquidations" and row["attempt"] == 2
                for row in events
            )
        )
        replacement = next(
            row
            for row in rows
            if row["event"] == "ready" and row["mode"] == "liquidations" and row["attempt"] == 2
        )
        assert replacement["pid"] != collector["pid"]
        assert replacement["parent"] == collector["parent"]
        assert {row["mode"]: row["pid"] for row in rows if row["event"] == "ready"} == {
            row["mode"]: replacement["pid"] if row["mode"] == "liquidations" else row["pid"]
            for row in original
        }
        assert not any(row["event"] == "duplicate" for row in rows)
        assert_held(workers.run / "liquidations.launcher.lock")
        assert_held(workers.data / "tape/public-market/.liquidations.lock")
    finally:
        os.close(old_worker)


def test_concurrent_liquidations_restarts_keep_one_collector_under_original_supervisor(
    workers: Workers,
) -> None:
    workers.install()
    workers.foreground("liquidations")
    original = workers.ready(frozenset({"liquidations"}))[0]
    with ThreadPoolExecutor(max_workers=2) as executor:
        requests = [executor.submit(workers.restart, "liquidations") for _ in range(2)]
        results = [request.result(timeout=WAIT_S) for request in requests]
    assert all(result.returncode in {0, 1} for result in results), [
        (result.stdout, result.stderr) for result in results
    ]
    assert any(result.returncode == 0 and "worker retired" in result.stdout for result in results)
    for result in results:
        if result.returncode == 1:
            assert "refused" in result.stderr
            assert "worker retired" not in result.stdout

    def active_replacement(events: list[dict[str, Any]]) -> bool:
        stopped = {row["pid"] for row in events if row["event"] == "stopped"}
        active = [row for row in events if row["event"] == "ready" and row["pid"] not in stopped]
        return len(active) == 1 and active[0]["attempt"] >= 2

    rows = workers.observe(active_replacement)
    assert all(row["parent"] == original["parent"] for row in rows if row["event"] == "ready")
    assert not any(row["event"] == "duplicate" for row in rows)
    assert_held(workers.run / "liquidations.launcher.lock")
    assert_held(workers.data / "tape/public-market/.liquidations.lock")
    workers.stop()
    assert_free(workers.data / "tape/public-market/.liquidations.lock")


def retire_foreign_holder(process: subprocess.Popen[str]) -> None:
    # This unreaped direct child belongs to this fixture from the Popen allocation.
    # Popen.kill checks its return code before signalling; no foreign PID lookup.
    with contextlib.ExitStack() as captures:
        for stream in (process.stdout, process.stderr):
            if stream is not None:
                captures.callback(stream.close)
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        try:
            process.communicate(timeout=WAIT_S)
        finally:
            process.wait(timeout=WAIT_S)


@contextlib.contextmanager
def foreign_history_holder(
    lock: Path, *, nondumpable: bool = False
) -> Iterator[tuple[subprocess.Popen[str], int]]:
    code = """import ctypes,fcntl,signal,sys
with open(sys.argv[1], 'a', encoding='utf-8') as handle:
    fcntl.flock(handle,fcntl.LOCK_EX)
    if sys.argv[2]=='1':
        library=ctypes.CDLL(None,use_errno=True)
        if library.prctl(4,0,0,0,0):
            raise OSError(ctypes.get_errno(),'PR_SET_DUMPABLE failed')
    print('held',flush=True)
    signal.pause()
"""
    with _setup_resources() as owned:
        foreign = subprocess.Popen(
            [sys.executable, "-I", "-c", code, str(lock), str(int(nondumpable))],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            start_new_session=True,
        )
        owned.callback(retire_foreign_holder, foreign)
        foreign_fd = os.pidfd_open(foreign.pid)
        owned.callback(os.close, foreign_fd)
        yield foreign, foreign_fd
        owned.close()


@pytest.mark.parametrize("failure", ["pidfd", "communicate"])
def test_foreign_holder_setup_or_capture_failure_reaps_child_and_closes_resources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    actual_popen = subprocess.Popen
    actual_pidfd_open = os.pidfd_open
    processes: list[subprocess.Popen[str]] = []
    descriptors: list[int] = []

    def create(*args: Any, **kwargs: Any) -> subprocess.Popen[str]:
        process = actual_popen(*args, **kwargs)
        processes.append(process)
        return process

    def descriptor(pid: int, flags: int = 0) -> int:
        if failure == "pidfd":
            raise OSError(errno.EMFILE, "foreign pidfd allocation refused")
        result = actual_pidfd_open(pid, flags)
        descriptors.append(result)
        return result

    def refuse_capture(
        _process: subprocess.Popen[str], *_args: Any, **_kwargs: Any
    ) -> tuple[str, str]:
        raise subprocess.TimeoutExpired("foreign fixture capture", WAIT_S)

    monkeypatch.setattr(subprocess, "Popen", create)
    monkeypatch.setattr(os, "pidfd_open", descriptor)
    if failure == "communicate":
        monkeypatch.setattr(actual_popen, "communicate", refuse_capture)
    expected = OSError if failure == "pidfd" else subprocess.TimeoutExpired
    with pytest.raises(expected), foreign_history_holder(tmp_path / "history.lock"):
        pass
    assert len(processes) == 1
    process = processes[0]
    assert process.returncode is not None
    assert process.stdout is not None
    assert process.stdout.closed
    assert process.stderr is not None
    assert process.stderr.closed
    for retained in descriptors:
        with pytest.raises(OSError, match="Bad file descriptor") as closed:
            os.fstat(retained)
        assert closed.value.errno == errno.EBADF


def test_archive_restart_refuses_foreign_history_lock_holder_without_signalling_it(
    workers: Workers,
) -> None:
    workers.install()
    lock = workers.data / "archive/manifests/public-history/history.lock"
    lock.parent.mkdir(parents=True)
    with foreign_history_holder(lock) as (foreign, foreign_fd):
        assert foreign.stdout is not None
        assert select.select([foreign.stdout], [], [], WAIT_S)[0]
        assert foreign.stdout.readline() == "held\n"
        workers.foreground("archive")
        workers.observe(lambda rows: any(row["event"] == "duplicate" for row in rows))
        result = workers.restart_archive()
        assert result.returncode == 1
        assert "refused" in result.stderr
        assert "worker retired" not in result.stdout
        assert foreign.poll() is None
        assert not select.select([foreign_fd], [], [], 0)[0]
        workers.stop()


def test_liquidations_restart_refuses_foreign_lock_holder_and_preserves_its_real_collector_lock(
    workers: Workers,
) -> None:
    workers.install()
    lock = workers.data / "tape/public-market/.liquidations.lock"
    lock.parent.mkdir(parents=True)
    with foreign_history_holder(lock) as (foreign, foreign_fd):
        assert foreign.stdout is not None
        assert select.select([foreign.stdout], [], [], WAIT_S)[0]
        assert foreign.stdout.readline() == "held\n"
        workers.foreground("liquidations")
        workers.observe(lambda rows: any(row["event"] == "duplicate" for row in rows))
        result = workers.restart("liquidations")
        assert result.returncode == 1
        assert "refused" in result.stderr
        assert "worker retired" not in result.stdout
        assert foreign.poll() is None
        assert not select.select([foreign_fd], [], [], 0)[0]
        assert_held(lock)
        workers.stop()


def test_archive_restart_ignores_unrelated_same_uid_nondumpable_child(workers: Workers) -> None:
    workers.install()
    lock = workers.root / "unrelated.lock"
    with foreign_history_holder(lock, nondumpable=True) as (foreign, foreign_fd):
        assert foreign.stdout is not None
        assert select.select([foreign.stdout], [], [], WAIT_S)[0]
        assert foreign.stdout.readline() == "held\n"
        process = Path("/proc") / str(foreign.pid)
        status = (process / "status").read_text(encoding="utf-8")
        uid_row = next(line for line in status.splitlines() if line.startswith("Uid:"))
        _, real_uid, effective_uid, *_ = uid_row.split()
        assert int(real_uid) == os.getuid()
        assert int(effective_uid) == os.getuid()
        with pytest.raises(PermissionError):
            list((process / "fd").iterdir())
        assert_held(lock)
        workers.foreground("archive")
        original = workers.ready(frozenset({"archive"}))[0]
        result = workers.restart_archive()
        assert result.returncode == 0, result.stderr
        rows = workers.observe(
            lambda events: any(
                row["event"] == "ready" and row["mode"] == "archive" and row["attempt"] == 2
                for row in events
            )
        )
        replacement = next(
            row
            for row in rows
            if row["event"] == "ready" and row["mode"] == "archive" and row["attempt"] == 2
        )
        assert replacement["pid"] != original["pid"]
        assert replacement["parent"] == original["parent"]
        assert foreign.poll() is None
        assert not select.select([foreign_fd], [], [], 0)[0]
        assert_held(lock)
        workers.stop()


def test_archive_restart_refuses_inaccessible_target_history_directory(workers: Workers) -> None:
    workers.install()
    workers.foreground("archive")
    original = workers.ready(frozenset({"archive"}))[0]
    lock = workers.data / "archive/manifests/public-history/history.lock"
    directory = lock.parent
    original_mode = stat.S_IMODE(directory.stat().st_mode)
    target = os.pidfd_open(original["pid"])
    try:
        try:
            directory.chmod(0)
            result = workers.restart_archive()
            assert result.returncode == 1
            assert "refused" in result.stderr
            assert "worker retired" not in result.stdout
            assert not select.select([target], [], [], 0)[0]
        finally:
            directory.chmod(original_mode)
        assert_held(lock)
    finally:
        os.close(target)


def test_archive_restart_refuses_prelock_target_without_claiming_retirement(
    workers: Workers,
) -> None:
    workers.install()
    gate_path = workers.root / "before-history-lock.lock"
    with gate_path.open("a", encoding="utf-8") as gate:
        fcntl.flock(gate, fcntl.LOCK_EX)
        workers.env["FAKE_BEFORE_HISTORY_LOCK_GATE"] = str(gate_path)
        workers.foreground("archive")
        rows = workers.observe(
            lambda events: any(row["event"] == "before-history-lock" for row in events)
        )
        before_lock = next(row for row in rows if row["event"] == "before-history-lock")
        target = os.pidfd_open(before_lock["pid"])
        try:
            result = workers.restart_archive()
            assert result.returncode == 1
            assert "refused" in result.stderr
            assert "worker retired" not in result.stdout
            assert not select.select([target], [], [], 0)[0]
            assert not (workers.counters / "archive").exists()
        finally:
            os.close(target)
            fcntl.flock(gate, fcntl.LOCK_UN)
        ready = workers.ready(frozenset({"archive"}))[0]
        assert ready["pid"] == before_lock["pid"]
        assert ready["attempt"] == 1
        assert_held(workers.data / "archive/manifests/public-history/history.lock")


def test_archive_restart_refuses_a_second_same_command_process_without_signalling_either(
    workers: Workers,
) -> None:
    workers.install()
    workers.foreground("archive")
    original = workers.ready(frozenset({"archive"}))[0]
    gate_path = workers.root / "twin-before-history-lock.lock"
    with gate_path.open("a", encoding="utf-8") as gate:
        fcntl.flock(gate, fcntl.LOCK_EX)
        # Same uid and the exact worker argv, outside the supervisor: the worker is ambiguous.
        twin = subprocess.Popen(
            [
                sys.executable,
                "-I",
                str(workers.recorder / "public_market_history.py"),
                "loop",
                "--root",
                str(workers.data / "archive"),
                "--inventory",
                str(workers.inventory),
                "--initial-plan",
                str(workers.recorder / "aggTrades-seed-plan.json"),
            ],
            env={**workers.env, "FAKE_BEFORE_HISTORY_LOCK_GATE": str(gate_path)},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            start_new_session=True,
        )
        try:
            workers.observe(
                lambda rows: any(
                    row["event"] == "before-history-lock" and row["pid"] == twin.pid for row in rows
                )
            )
            result = workers.restart_archive()
            assert result.returncode == 1
            assert "refused" in result.stderr
            assert "exactly one running archive worker" in result.stderr
            assert "worker retired" not in result.stdout
            assert twin.poll() is None
            assert not any(row["event"] == "stopped" for row in workers.events)
        finally:
            retire_foreign_holder(twin)
            fcntl.flock(gate, fcntl.LOCK_UN)
    assert workers.ready(frozenset({"archive"}))[0]["pid"] == original["pid"]
    assert_held(workers.data / "archive/manifests/public-history/history.lock")


def test_restart_rejects_other_modes_before_touching_their_workers(workers: Workers) -> None:
    workers.install()
    workers.foreground("live")
    original = workers.ready(frozenset({"live"}))[0]
    result = run_owned(
        ["/bin/sh", str(SCRIPT), "restart", "live"],
        env=workers.env,
        timeout_s=WAIT_S,
    )
    assert result.returncode == 1
    assert "supports only archive" in result.stderr
    assert (workers.counters / "live").read_text(encoding="utf-8") == "1"
    assert workers.events == [original]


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


def interrupt_partial_request(
    workers: Workers, monkeypatch: pytest.MonkeyPatch, interruption: str
) -> tuple[Event, dict[str, int], Path, Callable[[int], int]]:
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
        _command: object,
        *,
        env: dict[str, str],
        timeout_s: float,
        wait_for_handoff: bool,
        owner: DescendantOwner,
    ) -> subprocess.CompletedProcess[str]:
        return actual_run(
            [sys.executable, "-I", "-X", "utf8", "-c", code, str(SCRIPT), str(marker)],
            env=env,
            timeout_s=timeout_s,
            wait_for_handoff=wait_for_handoff,
            owner=owner,
        )

    def getsid(pid: int) -> int:
        if interrupt.is_set() and pid == state["held"]:
            if interruption in {"cancel", "early-cancel"}:
                raise KeyboardInterrupt("partial handoff canceled")
            raise PermissionError("partial handoff inspection refused")
        return actual_getsid(pid)

    monkeypatch.setattr(sys.modules[__name__], "run_owned", request)
    monkeypatch.setattr(os, "getsid", getsid)
    return interrupt, state, marker, actual_getsid


def observe_partial_handoff(workers: Workers, *, early: bool) -> list[int]:
    if not early:
        ready = workers.ready(frozenset({"live"}))
        supervisor = ready[0]["parent"]
        assert supervisor in workers.handles  # Native FD arrived before real worker exec.
        assert not select.select([workers.handles[supervisor]], [], [], 0)[0]
        return []
    workers.observe(lambda rows: any(row["event"] == "before-admission" for row in rows))
    assert not workers.handles
    assert not workers.delegates
    retained = workers.owner.handles()
    assert retained
    assert not all(select.select([fd], [], [], 0)[0] for fd in retained)
    return retained


@pytest.mark.parametrize("interruption", ["refusal", "cancel", "early-cancel"])
def test_partial_handoff_exception_retires_delegated_services_and_preserves_foreign_session(
    workers: Workers,
    monkeypatch: pytest.MonkeyPatch,
    interruption: str,
) -> None:
    workers.install()
    early = interruption == "early-cancel"
    gate = (workers.root / "before-admission.lock").open("a", encoding="utf-8")
    if early:
        fcntl.flock(gate, fcntl.LOCK_EX)
        workers.env["FAKE_BEFORE_ADMISSION_GATE"] = str(workers.root / "before-admission.lock")
    interrupt, state, marker, actual_getsid = interrupt_partial_request(
        workers, monkeypatch, interruption
    )
    foreign = subprocess.Popen(
        [sys.executable, "-I", "-c", "import signal;signal.pause()"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    foreign_fd = os.pidfd_open(foreign.pid)
    retained: list[int] = []
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(workers.start)
            retained = observe_partial_handoff(workers, early=early)
            state.update(json.loads(marker.read_text(encoding="utf-8")))
            assert actual_getsid(state["held"]) == state["owner"]
            delegated = workers.descriptors()
            interrupt.set()
            expected = (
                KeyboardInterrupt if interruption in {"cancel", "early-cancel"} else PermissionError
            )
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
            if early:
                # Close the reader and owner while first worker admission is still held.
                workers.close()
                assert workers.owner.process.returncode == 0
                assert all(select.select([fd], [], [], 0)[0] for fd in retained)
                fcntl.flock(gate, fcntl.LOCK_UN)  # Release only after terminal fixture cleanup.
                assert not any(row["event"] == "ready" for row in workers.events)
                assert foreign.poll() is None
                assert not select.select([foreign_fd], [], [], 0)[0]
    finally:
        gate.close()
        for fd in retained:
            os.close(fd)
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
