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
RECORDER_START = Path(__file__).resolve().parents[3] / "deploy/router/start-recorder.sh"
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
HISTORY_MODES = frozenset({"archive", "reconcile", "mirror", "venues", "roll"})
# One live worker per venue replaces the retired combined live (LIVE-DESIGN 12).
VENUE_MODES = frozenset({"live-binance", "live-bybit", "live-okx"})
MODES = HISTORY_MODES | VENUE_MODES | {"ratios", "history", "deribit", "liquidations"}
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

def descriptor_open(number):
    try:
        os.fstat(number)
    except OSError:
        return False
    return True

# The script's takeover, reload and launcher locks are its fds 7, 8 and 9. Sampled before this
# peer opens any descriptor of its own, so each field says whether the worker INHERITED one: a
# venue worker opens one more lock (the shared .live.lock), which puts its own wake pipe on fd 7.
inherited = {number: descriptor_open(number) for number in (7, 8, 9)}
parser = argparse.ArgumentParser()
parser.add_argument("mode", nargs="?")
parser.add_argument("--root", type=Path)
parser.add_argument("--live-root", type=Path)
parser.add_argument("--archive-root", type=Path)
parser.add_argument("--output-root", type=Path)
parser.add_argument("--inventory", type=Path)
parser.add_argument("--initial-plan", type=Path)
parser.add_argument("--config", type=Path)
parser.add_argument("--run-dir", type=Path)
parser.add_argument("--venue", choices=("binance", "bybit", "okx"))
args, _unknown = parser.parse_known_args()
mode = {"public_market_reconcile.py": "reconcile", "public_deribit_recorder.py": "deribit",
    "public_liquidation_recorder.py": "liquidations", "public_market_history.py": "archive",
    "mirror.py": "mirror", "venues.py": "venues", "history_move.py": "roll",
}.get(Path(__file__).name, args.mode if args.venue is None else "live-" + args.venue)
endpoint = os.environ["FAKE_PUBLIC_ENDPOINT"]
transport = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)

def emit(event):
    transport.sendto(json.dumps({"event": event, "mode": mode, "pid": os.getpid(),
        "parent": os.getppid(), "uid": os.getuid(), "group": os.getpgrp(),
        "session": os.getsid(0), "args": sys.argv[1:], "launcher_fd": inherited[9],
        "reload_fd": inherited[8], "takeover_fd": inherited[7],
        "attempt": attempt}).encode(), endpoint)

# Like the real history tools, the history workers lock in the run directory, before any
# history disk check; history_move.py reads its run directory from the config.
run_dir = args.run_dir or Path(os.environ["PUBLIC_MARKET_RUN_DIR"])
if mode in {"archive", "mirror", "venues"}:
    lock_path = run_dir / f"{mode}.worker.lock"
elif mode == "roll":
    lock_path = run_dir / "history-move.lock"
else:
    root = args.output_root if mode == "reconcile" else args.root
    root.mkdir(parents=True, exist_ok=True)
    lock_path = root / f".{mode}.lock"
attempt = 0
if mode == "archive" and os.environ.get("FAKE_BEFORE_HISTORY_LOCK_GATE"):
    emit("before-history-lock")
    with Path(os.environ["FAKE_BEFORE_HISTORY_LOCK_GATE"]).open("r", encoding="utf-8") as gate:
        fcntl.flock(gate,fcntl.LOCK_SH)
shared = None
if args.venue is not None:
    # Like the recorder's venue workers: a shared .live.lock first, which the retired combined
    # live (an exclusive .live.lock) refuses and is refused by.
    shared = (args.root / ".live.lock").open("a", encoding="utf-8")
    try:
        fcntl.flock(shared, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        emit("duplicate")
        raise SystemExit(51)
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
    raise SystemExit(int(os.environ.get("FAKE_PUBLIC_FAIL_STATUS", "7")))
if mode == os.environ.get("FAKE_PUBLIC_ONESHOT_MODE"):
    emit("finished")  # One step, then a normal exit, as history_move.py roll does.
    raise SystemExit(0)
wake_read,wake_write=os.pipe2(os.O_NONBLOCK|os.O_CLOEXEC)
previous_wakeup=signal.set_wakeup_fd(wake_write)
"""
    + SIGNAL_NOTIFICATION
    + """
signal.signal(signal.SIGTERM,notify)
signal.signal(signal.SIGINT,notify)
# A history tool whose disk guard fails stays alive and waits; it never exits for that.
emit("waiting" if mode == os.environ.get("FAKE_PUBLIC_WAIT_MODE") else "ready")
while not stopped:
    select.select([wake_read],[],[])
    os.read(wake_read,4096)
signal.set_wakeup_fd(previous_wakeup)
os.close(wake_read);os.close(wake_write)
if os.environ.get("FAKE_STOP_GATE"):
    # A worker whose stop outlasts the reload stop wait: it exits only once the test opens the gate.
    emit("stop-gated")
    with Path(os.environ["FAKE_STOP_GATE"]).open("r", encoding="utf-8") as gate:
        fcntl.flock(gate,fcntl.LOCK_SH)
emit("stopped")
transport.close()
handle.close()
if shared is not None:
    shared.close()
"""
)

# Runs argv[2:] with stdout and stderr on a pipe whose read end is already closed, as after the
# deploy ssh client died; argv[1] chooses the SIGPIPE disposition the command inherits.
CLOSED_OUTPUT = """import os,signal,sys
read_end,write_end=os.pipe()
os.close(read_end)
os.dup2(write_end,1)
os.dup2(write_end,2)
os.close(write_end)
signal.signal(signal.SIGPIPE,signal.SIG_DFL if sys.argv[1]=='default' else signal.SIG_IGN)
os.execv(sys.argv[2],sys.argv[2:])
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
        # Named by the venue workers' argv only; the fixture peer never reads it.
        self.live_config = self.recorder / "live.json"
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
        for name in (
            "public_market_history.py",
            "public_market_reconcile.py",
            "public_deribit_recorder.py",
            "public_liquidation_recorder.py",
            "mirror.py",
            "venues.py",
            "history_move.py",
            "public_market.py",
        ):
            (self.recorder / name).write_text(PEER, encoding="utf-8")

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

    def foreground(
        self, mode: str, script: Path = SCRIPT, *, takeover: bool = False
    ) -> subprocess.Popen[str]:
        # takeover: the replacement a reload starts after a stop timeout (it waits for the lock).
        process = subprocess.Popen(
            ["/bin/sh", str(script), "run", mode],
            env={**self.env, "PUBLIC_MARKET_TAKEOVER": "1"} if takeover else self.env,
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

    def reload(self, *modes: str, script: Path = SCRIPT) -> subprocess.CompletedProcess[str]:
        # The manifest restart argv (one or several modes); each started supervisor detaches
        # into its own session and the fixture owner adopts it. run_owned bounds the whole
        # reload by WAIT_S, inside the design's 75 s per deploy call.
        return run_owned(
            ["/bin/sh", str(script), "reload", *modes],
            env=self.env,
            timeout_s=WAIT_S,
            wait_for_handoff=True,
            owner=self.owner,
        )

    def reload_closed_output(self, mode: str, *, sigpipe: str) -> subprocess.CompletedProcess[str]:
        # The same reload as the deploy's, whose ssh client died: sshd closed its pipes.
        assert sigpipe in {"default", "ignored"}
        closed = [sys.executable, "-I", "-c", CLOSED_OUTPUT, sigpipe]
        return run_owned(
            [*closed, "/bin/sh", str(SCRIPT), "reload", mode],
            env=self.env,
            timeout_s=WAIT_S,
            wait_for_handoff=True,
            owner=self.owner,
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


def expected_args(workers: Workers, mode: str) -> list[str]:
    """The exact worker argv of each mode (history tools: HISTORY-DESIGN 3.3 and the PR2 CLI)."""
    tape = str(workers.data / "tape/public-market")
    config = str(workers.recorder / "history.json")
    if mode in {"archive", "mirror", "venues"}:
        return [mode, "loop", "--config", config, "--run-dir", str(workers.run)]
    if mode == "roll":
        return [mode, "--config", config]
    if mode == "reconcile":
        return [
            mode,
            "loop",
            "--config",
            config,
            "--run-dir",
            str(workers.run),
            "--live-root",
            tape,
            "--output-root",
            tape,
            "--live-config",
            str(workers.live_config),
        ]
    if mode in {"deribit", "liquidations"}:
        return [mode, "--root", tape]
    if mode in VENUE_MODES | {"live"}:
        return live_args(workers, mode)
    return [mode, "--root", tape]


def live_args(workers: Workers, mode: str) -> list[str]:
    """A venue worker's argv (LIVE-DESIGN 12), or the retired combined live's of the old script."""
    tape = str(workers.data / "tape/public-market")
    if mode == "live":
        return ["live", "--root", tape, "--inventory", str(workers.inventory)]
    venue = mode.removeprefix("live-")
    live = ["live", "--venue", venue, "--root", tape, "--config", str(workers.live_config)]
    # Only the pinned Binance state reads the inventory.
    return [*live, "--inventory", str(workers.inventory)] if venue == "binance" else live


def worker_lock(workers: Workers, mode: str) -> Path:
    """The lock each fixture worker holds for its life; history tools lock in the run dir.

    A venue worker also holds the shared .live.lock, like the recorder (LIVE-DESIGN 12).
    """
    if mode in {"archive", "mirror", "venues"}:
        return workers.run / f"{mode}.worker.lock"
    if mode == "roll":
        return workers.run / "history-move.lock"
    return workers.data / "tape/public-market" / f".{mode}.lock"


def ready_rows(rows: list[dict[str, Any]], mode: str) -> list[dict[str, Any]]:
    return [row for row in rows if row["event"] == "ready" and row["mode"] == mode]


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
        # No worker inherits a lock fd of the script; a plain start involves no reload, so this
        # also checks the fixture's own probe for every mode, venue workers included.
        assert row["launcher_fd"] is False
        assert row["reload_fd"] is False
        assert row["takeover_fd"] is False
        # Exact argv: only live-binance (pinned) reads the inventory; reconcile (LIVE-DESIGN 9.1)
        # and the other history tools read the config.
        assert row["args"] == expected_args(workers, row["mode"])
        assert_held(workers.run / f"{row['mode']}.launcher.lock")
        assert stat.S_IMODE((workers.run / f"{row['mode']}.log").stat().st_mode) == PRIVATE_FILE
    # The three venue workers run side by side, each with its own lock and the shared live
    # lock that the retired combined live would need exclusively; no combined live starts.
    for mode in VENUE_MODES:
        assert_held(worker_lock(workers, mode))
    assert_held(workers.data / "tape/public-market/.live.lock")
    assert not (workers.run / "live.launcher.lock").exists()
    second = workers.start()
    assert second.stdout.count("startup requested") == len(MODES)
    assert "startup requested: live pid=" not in second.stdout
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
    # No supervisor or history worker writes the retired NVMe archive.
    assert not (workers.data / "archive").exists()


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
        assert_held(workers.run / "archive.worker.lock")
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
    assert_held(workers.run / "archive.worker.lock")
    workers.stop()
    assert_free(workers.run / "archive.worker.lock")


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
    lock = workers.run / "archive.worker.lock"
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


@pytest.mark.parametrize("replacement", ["regular-file", "directory"])
def test_archive_restart_refuses_a_replaced_run_dir_worker_lock_without_signalling(
    workers: Workers, replacement: str
) -> None:
    workers.install()
    workers.foreground("archive")
    original = workers.ready(frozenset({"archive"}))[0]
    lock = workers.run / "archive.worker.lock"
    aside = workers.run / "archive.worker.lock.aside"
    target = os.pidfd_open(original["pid"])
    try:
        # The worker keeps its flock on the original inode; the path now names another object.
        lock.rename(aside)
        try:
            if replacement == "directory":
                lock.mkdir()
            else:
                lock.write_bytes(b"")
            result = workers.restart_archive()
            assert result.returncode == 1
            assert "refused" in result.stderr
            assert "worker retired" not in result.stdout
            assert not select.select([target], [], [], 0)[0]
        finally:
            if lock.is_dir():
                lock.rmdir()
            else:
                lock.unlink(missing_ok=True)
            aside.rename(lock)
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
        assert_held(workers.run / "archive.worker.lock")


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
                str(workers.recorder / "public_market.py"),
                *expected_args(workers, "archive"),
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
    assert_held(workers.run / "archive.worker.lock")


def test_restart_rejects_other_modes_before_touching_their_workers(workers: Workers) -> None:
    workers.install()
    workers.foreground("live-binance")
    original = workers.ready(frozenset({"live-binance"}))[0]
    # A venue mode and the retired combined live alike: restart is only archive|liquidations.
    for mode in ("live-binance", "live"):
        result = run_owned(
            ["/bin/sh", str(SCRIPT), "restart", mode],
            env=workers.env,
            timeout_s=WAIT_S,
        )
        assert result.returncode == 1, mode
        assert "supports only archive" in result.stderr
    assert (workers.counters / "live-binance").read_text(encoding="utf-8") == "1"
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
    assert_free(worker_lock(workers, mode))
    if mode in VENUE_MODES:
        assert_free(workers.data / "tape/public-market/.live.lock")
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
    # The retired combined live is never started, not even in the foreground form.
    retired = workers.foreground("live")
    stdout, stderr = retired.communicate(timeout=WAIT_S)
    assert retired.returncode == 1
    assert "retired mode: live" in stdout + stderr
    assert not (workers.run / "live.launcher.lock").exists()
    unowned = run_owned(
        ["/bin/sh", str(SCRIPT), "run", "live-binance"],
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
    process = workers.foreground("live-binance")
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
    os.execv(b'/bin/sh',[b'/bin/sh',sys.argv[1].encode('utf-8'),b'run',b'live-binance'])
print('public-market startup requested: live-binance pid='+str(delegated),flush=True)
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
        ready = workers.ready(frozenset({"live-binance"}))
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
    (workers.run / "live-binance.log").symlink_to(preserved)
    process = workers.foreground("live-binance")
    stdout, stderr = process.communicate(timeout=WAIT_S)
    assert process.returncode == 1
    assert "symlink" in stdout + stderr
    assert preserved.read_bytes() == b"owned history must stay unchanged"
    assert not workers.events
    assert_free(workers.run / "live-binance.launcher.lock")


def test_reload_replaces_owned_supervisor_twice_and_keeps_every_other_mode(
    workers: Workers,
) -> None:
    workers.install()
    workers.start()
    original = workers.ready()
    target = next(row for row in original if row["mode"] == "mirror")
    old_supervisor = os.pidfd_open(target["parent"])
    old_worker = os.pidfd_open(target["pid"])
    try:
        first = workers.reload("mirror")
        assert first.returncode == 0, first.stderr
        assert "mirror supervisor stopped" in first.stdout
        assert "mirror supervisor running" in first.stdout
        # Supervisor and worker physically exited before the replacement was started.
        assert select.select([old_supervisor], [], [], 0)[0]
        assert select.select([old_worker], [], [], 0)[0]
    finally:
        os.close(old_worker)
        os.close(old_supervisor)
    rows = workers.observe(lambda events: len(ready_rows(events, "mirror")) >= 2)
    replacement = ready_rows(rows, "mirror")[-1]
    assert replacement["attempt"] == 2
    assert replacement["parent"] != target["parent"]
    assert replacement["parent"] == replacement["session"] == replacement["group"]
    assert replacement["args"] == expected_args(workers, "mirror")
    assert replacement["launcher_fd"] is False
    assert replacement["reload_fd"] is False
    assert any(row["event"] == "stopped" and row["pid"] == target["pid"] for row in rows)
    # A repeated deploy reloads again: the first request lock went with its command.
    second = workers.reload("mirror")
    assert second.returncode == 0, second.stderr
    rows = workers.observe(lambda events: len(ready_rows(events, "mirror")) >= 3)
    assert ready_rows(rows, "mirror")[-1]["attempt"] == 3
    latest = {row["mode"]: row["pid"] for row in rows if row["event"] == "ready"}
    assert {mode: pid for mode, pid in latest.items() if mode != "mirror"} == {
        row["mode"]: row["pid"] for row in original if row["mode"] != "mirror"
    }
    assert not any(row["event"] == "duplicate" for row in rows)
    assert_held(workers.run / "mirror.launcher.lock")
    assert_held(workers.run / "mirror.worker.lock")


def test_reload_without_a_supervisor_starts_one_in_its_own_session(workers: Workers) -> None:
    workers.install()
    result = workers.reload("venues")
    assert result.returncode == 0, result.stderr
    assert "venues supervisor not running" in result.stdout
    assert "venues supervisor running" in result.stdout
    ready = workers.ready(frozenset({"venues"}))
    assert len(ready) == 1
    row = ready[0]
    assert row["parent"] == row["session"] == row["group"]
    assert row["args"] == expected_args(workers, "venues")
    assert row["reload_fd"] is False
    assert_held(workers.run / "venues.launcher.lock")
    assert stat.S_IMODE((workers.run / "startup.log").stat().st_mode) == PRIVATE_FILE
    assert stat.S_IMODE((workers.run / "venues.reload.lock").stat().st_mode) == PRIVATE_FILE


def test_reload_refuses_a_foreign_launcher_lock_holder_without_signalling_it(
    workers: Workers,
) -> None:
    workers.install()
    workers.run.mkdir(mode=PRIVATE_DIR)
    lock = workers.run / "mirror.launcher.lock"
    with foreign_history_holder(lock) as (foreign, foreign_fd):
        assert foreign.stdout is not None
        assert select.select([foreign.stdout], [], [], WAIT_S)[0]
        assert foreign.stdout.readline() == "held\n"
        result = workers.reload("mirror")
        assert result.returncode == 1
        assert "mirror reload refused" in result.stderr
        assert "outside an owned supervisor" in result.stderr
        assert "supervisor running" not in result.stdout
        assert foreign.poll() is None
        assert not select.select([foreign_fd], [], [], 0)[0]
        assert_held(lock)
    assert not workers.events


def test_reload_reaches_a_supervisor_that_still_runs_the_replaced_script_text(
    workers: Workers,
) -> None:
    workers.install()
    installed = workers.recorder / "start-public-market.sh"
    current = SCRIPT.read_text(encoding="utf-8")
    new_argv = 'loop --config "$CONFIG" --run-dir "$RUN"\n    elif [ "$mode" = mirror ]'
    old_argv = 'loop --root "$DATA/archive" --inventory "$INVENTORY"\n    elif [ "$mode" = mirror ]'
    assert current.count(new_argv) == 1
    installed.write_text(current.replace(new_argv, old_argv), encoding="utf-8")
    old = workers.foreground("archive", script=installed)
    original = workers.ready(frozenset({"archive"}))[0]
    assert original["args"] == [
        "loop",
        "--root",
        str(workers.data / "archive"),
        "--inventory",
        str(workers.inventory),
    ]
    # The deploy replaces the file by a new inode; the running shell keeps reading the old text.
    staged = workers.recorder / ".start-public-market.sh.deploy"
    staged.write_text(current, encoding="utf-8")
    staged.replace(installed)
    result = workers.reload("archive", script=installed)
    assert result.returncode == 0, result.stderr
    assert "archive supervisor stopped" in result.stdout
    stdout, stderr = old.communicate(timeout=WAIT_S)
    assert old.returncode == 0, stdout + stderr
    rows = workers.observe(lambda events: len(ready_rows(events, "archive")) >= 2)
    replacement = ready_rows(rows, "archive")[-1]
    assert replacement["args"] == expected_args(workers, "archive")
    assert replacement["parent"] != original["parent"]
    assert replacement["attempt"] == 2
    assert_held(workers.run / "archive.launcher.lock")
    assert_held(workers.run / "archive.worker.lock")
    assert not (workers.data / "archive").exists()


def test_reload_refuses_unknown_mode_and_bad_arguments_before_any_supervisor(
    workers: Workers,
) -> None:
    workers.install()
    workers.foreground("live-binance")
    original = workers.ready(frozenset({"live-binance"}))[0]
    # An unknown mode anywhere in the list, or a mode listed twice, refuses the whole reload
    # before any file, lock or signal; the listed modes before it are not touched either.
    for arguments in (
        ["reload", "not-a-mode"],
        ["reload"],
        ["reload", "live-binance", "extra"],
        ["reload", "live-binance", "ratios", "not-a-mode"],
        ["reload", "live-binance", "live-binance"],
        ["reload", "live", "live-binance", "live"],
    ):
        result = run_owned(
            ["/bin/sh", str(SCRIPT), *arguments],
            env=workers.env,
            timeout_s=WAIT_S,
        )
        assert result.returncode == 1, arguments
        assert "public-market startup:" in result.stderr
    assert workers.events == [original]
    for mode in ("not-a-mode", "extra", "live-binance", "ratios", "live"):
        assert not (workers.run / f"{mode}.reload.lock").exists(), mode
    assert not (workers.run / "ratios.launcher.lock").exists()


def test_reload_whose_old_supervisor_outlasts_the_stop_wait_leaves_one_waiting_replacement(
    workers: Workers,
) -> None:
    workers.install()
    gate = workers.root / "stop.gate"
    gate.write_bytes(b"")
    takeover = workers.run / "mirror.takeover.lock"
    # The stop wait is the subject: the gate holds the old worker in its stop beyond it.
    workers.env.update(PUBLIC_MARKET_STOP_WAIT_S="1", FAKE_STOP_GATE=str(gate))
    with gate.open("a", encoding="utf-8") as closed_gate:
        fcntl.flock(closed_gate, fcntl.LOCK_EX)
        old = workers.foreground("mirror")
        original = workers.ready(frozenset({"mirror"}))[0]
        result = workers.reload("mirror")
        assert result.returncode == 1, result.stdout + result.stderr
        assert "mirror supervisor did not stop within 1 seconds; no forced kill" in result.stderr
        assert "mirror reload incomplete" in result.stderr
        assert "takes over when it exits" in result.stderr
        assert "reload replacement requested: mirror" in result.stdout
        assert "supervisor running" not in result.stdout
        workers.observe(
            lambda events: any(
                row["event"] == "stop-gated" and row["pid"] == original["pid"] for row in events
            )
        )
        # Nothing was killed: the old supervisor still holds its launcher lock while it stops,
        # and exactly one replacement waits for that lock without starting a worker.
        assert old.poll() is None
        assert_held(workers.run / "mirror.launcher.lock")
        assert_held(takeover)
        # A repeated reload sends one more TERM, which the stopping supervisor ignores, waits
        # the stop wait again and starts no second replacement.
        again = workers.reload("mirror")
        assert again.returncode == 1, again.stdout + again.stderr
        assert "an earlier replacement pid=" in again.stderr
        assert "already waits" in again.stderr
        assert old.poll() is None
        assert len(ready_rows(workers.events, "mirror")) == 1
    # The gate opens: the old worker and its supervisor exit by themselves, and the waiting
    # replacement takes the launcher lock and starts the worker with the deployed argv.
    stdout, stderr = old.communicate(timeout=WAIT_S)
    assert old.returncode == 0, stdout + stderr
    rows = workers.observe(lambda events: len(ready_rows(events, "mirror")) >= 2)
    replacement = ready_rows(rows, "mirror")[-1]
    assert replacement["attempt"] == 2
    assert replacement["parent"] != original["parent"]
    assert replacement["parent"] == replacement["session"] == replacement["group"]
    assert replacement["args"] == expected_args(workers, "mirror")
    assert replacement["launcher_fd"] is False
    assert replacement["reload_fd"] is False
    assert replacement["takeover_fd"] is False
    assert any(row["event"] == "stopped" and row["pid"] == original["pid"] for row in rows)
    assert not any(row["event"] == "duplicate" for row in rows)
    assert_held(workers.run / "mirror.launcher.lock")
    assert_free(takeover)
    # The replacement is an ordinary supervisor: the next reload, with the default stop wait,
    # stops and replaces it at once.
    del workers.env["PUBLIC_MARKET_STOP_WAIT_S"]
    confirmed = workers.reload("mirror")
    assert confirmed.returncode == 0, confirmed.stderr
    assert "mirror supervisor stopped" in confirmed.stdout
    assert "mirror supervisor running" in confirmed.stdout
    rows = workers.observe(lambda events: len(ready_rows(events, "mirror")) >= 3)
    assert ready_rows(rows, "mirror")[-1]["attempt"] == 3


@pytest.mark.parametrize("sigpipe", ["default", "ignored"])
@pytest.mark.parametrize("outcome", ["stopped", "still-stopping"])
def test_reload_whose_output_pipe_has_no_reader_still_leaves_a_supervisor(
    workers: Workers, outcome: str, sigpipe: str
) -> None:
    # The deploy ssh client can die while the reload waits for the old supervisor; sshd then
    # closes the reload's pipes. Neither the stop check nor the shell may then skip the start.
    workers.install()
    gate = workers.root / "stop.gate"
    gate.write_bytes(b"")
    takeover = workers.run / "mirror.takeover.lock"
    workers.env["FAKE_STOP_GATE"] = str(gate)
    if outcome == "still-stopping":
        # The stop wait is the subject: the closed gate holds the old worker in its stop beyond it.
        workers.env["PUBLIC_MARKET_STOP_WAIT_S"] = "1"
    with gate.open("a", encoding="utf-8") as gate_handle:
        if outcome == "still-stopping":
            fcntl.flock(gate_handle, fcntl.LOCK_EX)
        old = workers.foreground("mirror")
        original = workers.ready(frozenset({"mirror"}))[0]
        result = workers.reload_closed_output("mirror", sigpipe=sigpipe)
        # Every message went into the pipe without a reader; nothing reached the captures.
        assert result.stdout == result.stderr == ""
        if sigpipe == "default":
            # The shell's first write, which follows its start of the new supervisor, killed it.
            assert result.returncode == -signal.SIGPIPE
        if outcome == "still-stopping":
            workers.observe(
                lambda events: any(
                    row["event"] == "stop-gated" and row["pid"] == original["pid"] for row in events
                )
            )
            assert old.poll() is None  # No forced kill: it still stops behind the closed gate.
    stdout, stderr = old.communicate(timeout=WAIT_S)
    assert old.returncode == 0, stdout + stderr
    rows = workers.observe(lambda events: len(ready_rows(events, "mirror")) >= 2)
    replacement = ready_rows(rows, "mirror")[-1]
    assert replacement["attempt"] == 2
    assert replacement["parent"] != original["parent"]
    assert replacement["parent"] == replacement["session"] == replacement["group"]
    assert replacement["args"] == expected_args(workers, "mirror")
    assert replacement["launcher_fd"] is False
    assert replacement["reload_fd"] is False
    assert replacement["takeover_fd"] is False
    assert any(row["event"] == "stopped" and row["pid"] == original["pid"] for row in rows)
    assert not any(row["event"] == "duplicate" for row in rows)
    assert_held(workers.run / "mirror.launcher.lock")
    if outcome == "still-stopping":
        assert_free(takeover)
    else:
        assert not takeover.exists()  # A stop within the wait starts an ordinary supervisor.


def requested_pid(result: subprocess.CompletedProcess[str], mode: str) -> int:
    """The pid of the supervisor a reload started, from its own request line."""
    prefix = f"public-market reload requested: {mode} pid="
    lines = result.stdout.splitlines()
    found = [line.removeprefix(prefix) for line in lines if line.startswith(prefix)]
    assert len(found) == 1, result.stdout
    return int(found[0])


def test_reload_reports_success_only_for_the_supervisor_it_started(workers: Workers) -> None:
    workers.install()
    takeover = workers.run / "mirror.takeover.lock"
    old = workers.foreground("mirror")
    original = workers.ready(frozenset({"mirror"}))[0]
    # A replacement an earlier reload left waiting behind a healthy supervisor (a start
    # candidate won the launcher lock when the stopping supervisor exited): it holds the
    # takeover lock, waits for the launcher lock, and its script text may be older.
    left = workers.foreground("mirror", takeover=True)
    assert left.stdout is not None
    assert select.select([left.stdout], [], [], WAIT_S)[0]
    waiting = "public-market replacement waiting for the launcher lock: mirror\n"
    assert left.stdout.readline() == waiting
    assert_held(takeover)
    result = workers.reload("mirror")
    assert "mirror supervisor stopped" in result.stdout, result.stderr
    stdout, stderr = old.communicate(timeout=WAIT_S)
    assert old.returncode == 0, stdout + stderr
    started = requested_pid(result, "mirror")
    if result.returncode == 0:
        # The other order: the started supervisor won the lock, and the left replacement keeps
        # waiting behind it. The success names the started supervisor.
        assert f"mirror supervisor running: pid={started}\n" in result.stdout, result.stderr
        assert left.poll() is None
        assert_held(takeover)
        return
    # The left replacement, already waiting, woke first when the old supervisor exited and took
    # the launcher lock: the reload names it and reports itself incomplete, never running.
    assert result.returncode == 1, result.stdout + result.stderr
    assert "supervisor running" not in result.stdout
    assert (
        f"supervisor pid={left.pid} took the launcher lock before the started pid={started}"
        in result.stderr
    )
    assert "run reload mirror again" in result.stderr
    rows = workers.observe(lambda events: len(ready_rows(events, "mirror")) >= 2)
    taken = ready_rows(rows, "mirror")[-1]
    assert taken["parent"] == left.pid
    assert taken["parent"] != original["parent"]
    assert_free(takeover)
    # The repeated reload stops that supervisor, starts its own and reports that one.
    confirmed = workers.reload("mirror")
    assert confirmed.returncode == 0, confirmed.stdout + confirmed.stderr
    replacement = requested_pid(confirmed, "mirror")
    assert f"mirror supervisor running: pid={replacement}\n" in confirmed.stdout
    stdout, stderr = left.communicate(timeout=WAIT_S)
    assert left.returncode == 0, stdout + stderr
    rows = workers.observe(lambda events: len(ready_rows(events, "mirror")) >= 3)
    assert ready_rows(rows, "mirror")[-1]["parent"] == replacement


def stop_gated(events: list[dict[str, Any]]) -> set[str]:
    return {row["mode"] for row in events if row["event"] == "stop-gated"}


def ready_modes(events: list[dict[str, Any]]) -> set[str]:
    return {row["mode"] for row in events if row["event"] == "ready"}


def assert_replaced(
    workers: Workers,
    result: subprocess.CompletedProcess[str],
    rows: list[dict[str, Any]],
    old: dict[str, Any],
) -> None:
    """The last ready row of old's mode comes from the supervisor this reload started."""
    mode = old["mode"]
    replacement = ready_rows(rows, mode)[-1]
    assert replacement["parent"] == requested_pid(result, mode)
    assert replacement["parent"] != old["parent"]
    assert replacement["parent"] == replacement["session"] == replacement["group"]
    assert replacement["args"] == expected_args(workers, mode)
    assert replacement["launcher_fd"] is False
    assert replacement["reload_fd"] is False
    assert replacement["takeover_fd"] is False
    assert any(row["event"] == "stopped" and row["pid"] == old["pid"] for row in rows)
    assert_held(workers.run / f"{mode}.launcher.lock")
    assert_held(worker_lock(workers, mode))


def test_reload_of_several_modes_holds_every_listed_worker_in_its_stop_at_once(
    workers: Workers,
) -> None:
    # LIVE-DESIGN 12: one SIGTERM to every listed supervisor together and one stop wait for all.
    # The closed gate holds each old worker in its stop until every listed worker is there. A
    # reload that signalled one supervisor after another would wait for the first behind the
    # closed gate and never signal the second, so no clock is read to tell the two apart.
    workers.install()
    listed = ("live-binance", "live-bybit", "live-okx", "ratios", "history", "mirror")
    gate = workers.root / "stop.gate"
    gate.write_bytes(b"")
    workers.env["FAKE_STOP_GATE"] = str(gate)
    with gate.open("a", encoding="utf-8") as closed_gate:
        fcntl.flock(closed_gate, fcntl.LOCK_EX)
        workers.start()
        original = {row["mode"]: row for row in workers.ready()}
        del workers.env["FAKE_STOP_GATE"]  # Only the old workers stop behind the gate.
        with ThreadPoolExecutor(max_workers=1) as executor:
            request = executor.submit(workers.reload, *listed)
            rows = workers.observe(lambda events: stop_gated(events) >= set(listed))
            # Every listed worker is in its stop at once; none has stopped, no other mode stops.
            assert stop_gated(rows) == set(listed)
            assert not any(row["event"] == "stopped" for row in rows)
            fcntl.flock(closed_gate, fcntl.LOCK_UN)
            result = request.result(timeout=WAIT_S)
    assert result.returncode == 0, result.stdout + result.stderr
    for mode in listed:
        assert f"public-market {mode} supervisor stopped\n" in result.stdout
        started = requested_pid(result, mode)
        assert f"public-market {mode} supervisor running: pid={started}\n" in result.stdout
    rows = workers.observe(
        lambda events: all(len(ready_rows(events, mode)) >= 2 for mode in listed)
    )
    for mode in listed:
        assert ready_rows(rows, mode)[-1]["attempt"] == 2
        assert_replaced(workers, result, rows, original[mode])
    # Every mode not listed keeps its supervisor and its worker.
    latest = {row["mode"]: row["pid"] for row in rows if row["event"] == "ready"}
    unlisted = MODES - set(listed)
    assert {mode: latest[mode] for mode in unlisted} == {
        mode: original[mode]["pid"] for mode in unlisted
    }
    assert not any(row["event"] == "duplicate" for row in rows)


def test_reload_of_several_modes_whose_stops_outlast_the_wait_leaves_one_replacement_each(
    workers: Workers,
) -> None:
    workers.install()
    listed = ("mirror", "venues")
    gate = workers.root / "stop.gate"
    gate.write_bytes(b"")
    # The stop wait is the subject: the gate holds both old workers in their stop beyond it.
    workers.env.update(PUBLIC_MARKET_STOP_WAIT_S="1", FAKE_STOP_GATE=str(gate))
    with gate.open("a", encoding="utf-8") as closed_gate:
        fcntl.flock(closed_gate, fcntl.LOCK_EX)
        old = {mode: workers.foreground(mode) for mode in listed}
        # ready() returns every ready row so far; take each mode's own.
        original = {mode: ready_rows(workers.ready(frozenset({mode})), mode)[0] for mode in listed}
        result = workers.reload(*listed)
        assert result.returncode == 1, result.stdout + result.stderr
        assert "supervisor running" not in result.stdout
        for mode in listed:
            assert f"{mode} supervisor did not stop within 1 seconds; no forced kill" in (
                result.stderr
            )
            assert f"reload replacement requested: {mode} pid=" in result.stdout
            assert f"{mode} reload incomplete" in result.stderr
            # No kill: the old supervisor still stops, one replacement waits for its lock.
            assert old[mode].poll() is None
            assert_held(workers.run / f"{mode}.launcher.lock")
            assert_held(workers.run / f"{mode}.takeover.lock")
    for process in old.values():
        stdout, stderr = process.communicate(timeout=WAIT_S)
        assert process.returncode == 0, stdout + stderr
    rows = workers.observe(
        lambda events: all(len(ready_rows(events, mode)) >= 2 for mode in listed)
    )
    for mode in listed:
        replacement = ready_rows(rows, mode)[-1]
        assert replacement["attempt"] == 2
        assert replacement["parent"] != original[mode]["parent"]
        assert replacement["args"] == expected_args(workers, mode)
        assert replacement["takeover_fd"] is False
        assert_held(workers.run / f"{mode}.launcher.lock")
        assert_free(workers.run / f"{mode}.takeover.lock")
    assert not any(row["event"] == "duplicate" for row in rows)


def test_reload_of_several_modes_refuses_a_foreign_holder_before_any_signal(
    workers: Workers,
) -> None:
    workers.install()
    running = ("mirror", "ratios")
    original = []
    for mode in running:
        workers.foreground(mode)
        # ready() returns every ready row so far, so [0] would repeat mirror's; take this mode's.
        (row,) = ready_rows(workers.ready(frozenset({mode})), mode)
        original.append(row)
    supervisors = [os.pidfd_open(row["parent"]) for row in original]
    try:
        # Another reload of one listed mode holds its reload lock: the whole request is refused.
        with foreign_history_holder(workers.run / "ratios.reload.lock") as (holder, holder_fd):
            assert holder.stdout is not None
            assert select.select([holder.stdout], [], [], WAIT_S)[0]
            assert holder.stdout.readline() == "held\n"
            result = workers.reload("mirror", "ratios")
            assert result.returncode == 1
            assert "ratios reload refused: another reload of this mode is running" in (
                result.stderr
            )
            assert not select.select([holder_fd], [], [], 0)[0]
        # A foreign launcher-lock holder of one listed mode refuses the whole reload as well.
        lock = workers.run / "venues.launcher.lock"
        with foreign_history_holder(lock) as (foreign, foreign_fd):
            assert foreign.stdout is not None
            assert select.select([foreign.stdout], [], [], WAIT_S)[0]
            assert foreign.stdout.readline() == "held\n"
            result = workers.reload("mirror", "ratios", "venues")
            assert result.returncode == 1
            assert "venues reload refused" in result.stderr
            assert "outside an owned supervisor" in result.stderr
            assert "supervisor stopped" not in result.stdout
            assert "requested" not in result.stdout
            assert foreign.poll() is None
            assert not select.select([foreign_fd], [], [], 0)[0]
            assert_held(lock)
        # Neither listed supervisor nor its worker received a signal.
        assert not any(select.select([fd], [], [], 0)[0] for fd in supervisors)
        assert workers.events == original
        assert all((workers.counters / mode).read_text(encoding="utf-8") == "1" for mode in running)
    finally:
        for fd in supervisors:
            os.close(fd)


def install_script_before_the_switch(workers: Workers) -> Path:
    """The installed script with its text from before the switch, which ran the combined live."""
    installed = workers.recorder / "start-public-market.sh"
    text = SCRIPT.read_text(encoding="utf-8")
    combined = (
        '    elif [ "$mode" = live ]; then\n'
        '        exec "$PY" -I "$RECORDER/public_market_recorder.py" live'
        ' --root "$DATA/tape/public-market" \\\n'
        '            --inventory "$INVENTORY"\n'
    )
    venue_branch = '    elif [ "$mode" = live-binance ]; then\n'
    known = "        live-binance|live-bybit|live-okx|ratios|"
    for current, old in (
        ("        live) return 0 ;;\n", "        no-retired-mode) return 0 ;;\n"),
        (known, known.replace("live-binance|", "live|live-binance|", 1)),
        (venue_branch, combined + venue_branch),
    ):
        assert text.count(current) == 1, current
        text = text.replace(current, old)
    installed.write_text(text, encoding="utf-8")
    return installed


def deploy_current_script(workers: Workers, installed: Path) -> None:
    # The deploy replaces the file by a new inode; a running shell keeps reading its old text.
    staged = workers.recorder / ".start-public-market.sh.deploy"
    staged.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    staged.replace(installed)


def test_reload_retires_a_running_combined_live_before_it_starts_the_venue_workers(
    workers: Workers,
) -> None:
    workers.install()
    installed = install_script_before_the_switch(workers)
    old = workers.foreground("live", script=installed)
    original = workers.ready(frozenset({"live"}))[0]
    assert original["args"] == expected_args(workers, "live")
    assert_held(workers.data / "tape/public-market/.live.lock")
    deploy_current_script(workers, installed)
    result = workers.reload("live", *sorted(VENUE_MODES), script=installed)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "live supervisor stopped; live is retired and not started again" in result.stdout
    assert "reload requested: live pid=" not in result.stdout
    stdout, stderr = old.communicate(timeout=WAIT_S)
    assert old.returncode == 0, stdout + stderr
    rows = workers.observe(lambda events: ready_modes(events) >= VENUE_MODES)
    retired_at = next(
        index
        for index, row in enumerate(rows)
        if row["event"] == "stopped" and row["pid"] == original["pid"]
    )
    for mode in VENUE_MODES:
        started = requested_pid(result, mode)
        assert f"public-market {mode} supervisor running: pid={started}\n" in result.stdout
        (ready,) = ready_rows(rows, mode)
        assert ready["parent"] == started
        assert ready["args"] == expected_args(workers, mode)
        # Each venue worker started only after the combined live released its lock.
        assert rows.index(ready) > retired_at
        assert_held(workers.run / f"{mode}.launcher.lock")
        assert_held(worker_lock(workers, mode))
    assert not any(row["event"] == "duplicate" for row in rows)
    assert_free(workers.run / "live.launcher.lock")
    assert not (workers.run / "live.takeover.lock").exists()
    assert_held(workers.data / "tape/public-market/.live.lock")  # Shared by the venue workers.
    # A retired mode that is not running is a no-op: nothing is signalled or started.
    before = list(workers.events)
    again = workers.reload("live", script=installed)
    assert again.returncode == 0, again.stdout + again.stderr
    assert "live is retired and not running; nothing to start" in again.stdout
    assert "requested" not in again.stdout
    assert workers.events == before
    assert_free(workers.run / "live.launcher.lock")


def venue_refusals(events: list[dict[str, Any]]) -> set[str]:
    """Venue modes whose worker was refused by a held lock (the fixture's duplicate event)."""
    return {row["mode"] for row in events if row["event"] == "duplicate"} & VENUE_MODES


def test_reload_whose_retired_live_outlasts_the_stop_wait_starts_venue_supervisors_that_wait(
    workers: Workers,
) -> None:
    # Review finding 1: the venue modes get their supervisors at once; their workers never write
    # beside the combined live (its lock refuses them) and take over once it has exited.
    workers.install()
    installed = install_script_before_the_switch(workers)
    listed = ("live", *sorted(VENUE_MODES))
    gate = workers.root / "stop.gate"
    gate.write_bytes(b"")
    with gate.open("a", encoding="utf-8") as closed_gate:
        fcntl.flock(closed_gate, fcntl.LOCK_EX)
        workers.env["FAKE_STOP_GATE"] = str(gate)
        old = workers.foreground("live", script=installed)
        original = workers.ready(frozenset({"live"}))[0]
        del workers.env["FAKE_STOP_GATE"]
        deploy_current_script(workers, installed)
        # The stop wait is the subject: the gate holds the old live worker in its stop beyond it.
        workers.env["PUBLIC_MARKET_STOP_WAIT_S"] = "1"
        result = workers.reload(*listed, script=installed)
        assert result.returncode == 1, result.stdout + result.stderr
        assert "live supervisor did not stop within 1 seconds; no forced kill; live is retired" in (
            result.stderr
        )
        assert "reload requested: live pid=" not in result.stdout
        for mode in VENUE_MODES:
            started = requested_pid(result, mode)
            assert f"public-market {mode} supervisor running: pid={started}\n" in result.stdout
            assert f"public-market {mode}: the retired live has not stopped" in result.stderr
        # Every venue worker is refused by the lock the stopping combined live still holds.
        rows = workers.observe(lambda events: venue_refusals(events) == VENUE_MODES)
        assert not ready_modes(rows) & VENUE_MODES
        # No kill and no replacement for the retired mode; each venue mode has its supervisor.
        assert old.poll() is None
        assert_held(workers.run / "live.launcher.lock")
        assert not (workers.run / "live.takeover.lock").exists()
        for mode in VENUE_MODES:
            assert_held(workers.run / f"{mode}.launcher.lock")
            assert not (workers.counters / mode).exists()
    stdout, stderr = old.communicate(timeout=WAIT_S)
    assert old.returncode == 0, stdout + stderr
    # Once the combined live has exited, the supervisors this reload started run the workers.
    rows = workers.observe(lambda events: ready_modes(events) >= VENUE_MODES)
    retired_at = next(
        index
        for index, row in enumerate(rows)
        if row["event"] == "stopped" and row["pid"] == original["pid"]
    )
    for mode in VENUE_MODES:
        (ready,) = ready_rows(rows, mode)
        assert ready["parent"] == requested_pid(result, mode)
        assert ready["args"] == expected_args(workers, mode)
        assert ready["attempt"] == 1
        assert rows.index(ready) > retired_at
        assert_held(worker_lock(workers, mode))
    # Every refusal came while the combined live held its lock, none after it exited.
    assert all(
        index < retired_at
        for index, row in enumerate(rows)
        if row["event"] == "duplicate" and row["mode"] in VENUE_MODES
    )
    assert ready_rows(rows, "live") == [original]


def test_retiring_live_also_stops_a_replacement_an_old_reload_left_waiting(
    workers: Workers,
) -> None:
    # Review finding 2: a replacement an earlier old-script reload left waiting holds
    # live.takeover.lock and waits for the launcher lock with the old text, where live is still
    # a known mode. Unless it is stopped too, it starts the combined live again when the old
    # supervisor exits, after the reload reported live retired.
    workers.install()
    installed = install_script_before_the_switch(workers)
    old = workers.foreground("live", script=installed)
    original = workers.ready(frozenset({"live"}))[0]
    left = workers.foreground("live", script=installed, takeover=True)
    assert left.stdout is not None
    assert select.select([left.stdout], [], [], WAIT_S)[0]
    assert (
        left.stdout.readline() == "public-market replacement waiting for the launcher lock: live\n"
    )
    assert_held(workers.run / "live.takeover.lock")
    deploy_current_script(workers, installed)
    result = workers.reload("live", *sorted(VENUE_MODES), script=installed)
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"live waiting replacement pid={left.pid} stopped; live is retired" in result.stdout
    assert "live supervisor stopped; live is retired and not started again" in result.stdout
    stdout, stderr = left.communicate(timeout=WAIT_S)
    assert left.returncode == -signal.SIGTERM, stdout + stderr
    stdout, stderr = old.communicate(timeout=WAIT_S)
    assert old.returncode == 0, stdout + stderr
    rows = workers.observe(lambda events: ready_modes(events) >= VENUE_MODES)
    # The combined live never started again: its locks are free and no venue worker was refused.
    assert ready_rows(rows, "live") == [original]
    assert not any(row["event"] == "duplicate" for row in rows)
    assert_free(workers.run / "live.takeover.lock")
    assert_free(workers.run / "live.launcher.lock")
    for mode in VENUE_MODES:
        assert ready_rows(rows, mode)[-1]["parent"] == requested_pid(result, mode)
        assert_held(worker_lock(workers, mode))


@pytest.mark.parametrize("replacement", ["directory", "symlink"])
def test_reload_refuses_an_unusable_takeover_lock_path_before_any_signal(
    workers: Workers, replacement: str
) -> None:
    # Review finding 3: a takeover lock is only created after the signals, so a path that
    # private_file would refuse is refused for the whole reload before any signal.
    workers.install()
    running = ("mirror", "venues")
    original = []
    for mode in running:
        workers.foreground(mode)
        (row,) = ready_rows(workers.ready(frozenset({mode})), mode)
        original.append(row)
    takeover = workers.run / "venues.takeover.lock"
    if replacement == "directory":
        takeover.mkdir()
    else:
        takeover.symlink_to(workers.root / "elsewhere")
    supervisors = [os.pidfd_open(row["parent"]) for row in original]
    try:
        result = workers.reload(*running)
        assert result.returncode == 1
        assert "public-market startup:" in result.stderr
        assert "venues.takeover.lock" in result.stderr
        assert "supervisor stopped" not in result.stdout
        assert "requested" not in result.stdout
        assert not any(select.select([fd], [], [], 0)[0] for fd in supervisors)
        assert workers.events == original
        assert not (workers.root / "elsewhere").exists()
        for mode in running:
            assert_free(workers.run / f"{mode}.reload.lock")
    finally:
        for fd in supervisors:
            os.close(fd)


@pytest.mark.parametrize("replacement", ["directory", "symlink"])
def test_reload_refuses_an_unusable_retired_takeover_lock_path_before_any_signal(
    workers: Workers, replacement: str
) -> None:
    # Retiring live reads live.takeover.lock (a waiting replacement holds it). A path that
    # private_file would refuse there refuses the whole reload before any signal: otherwise the
    # venue modes would be started while live, never signalled, keeps their lock.
    workers.install()
    installed = install_script_before_the_switch(workers)
    old = workers.foreground("live", script=installed)
    original = workers.ready(frozenset({"live"}))[0]
    deploy_current_script(workers, installed)
    takeover = workers.run / "live.takeover.lock"
    if replacement == "directory":
        takeover.mkdir()
    else:
        takeover.symlink_to(workers.root / "elsewhere")
    supervisor = os.pidfd_open(original["parent"])
    try:
        result = workers.reload("live", *sorted(VENUE_MODES), script=installed)
        assert result.returncode == 1
        assert "public-market startup:" in result.stderr
        assert "live.takeover.lock" in result.stderr
        assert "requested" not in result.stdout
        assert "supervisor stopped" not in result.stdout
        # Nothing was signalled: the combined live keeps running and no venue mode started.
        assert not select.select([supervisor], [], [], 0)[0]
        assert old.poll() is None
        assert workers.events == [original]
        assert_held(workers.run / "live.launcher.lock")
        assert_held(workers.data / "tape/public-market/.live.lock")
        assert not (workers.root / "elsewhere").exists()
        for mode in VENUE_MODES:
            assert not (workers.counters / mode).exists()
    finally:
        os.close(supervisor)


@pytest.mark.parametrize("other", ["still-stopping", "stopped"])
def test_reload_whose_takeover_lock_cannot_be_created_still_starts_the_other_mode(
    workers: Workers, other: str
) -> None:
    # The start-loop failure path: venues' takeover lock passes the pre-signal check (a regular
    # file) but mode 000 refuses its create to this uid1000 shell once venues outlasts the stop
    # wait. Venues reports incomplete; mirror, listed after it, still gets its waiting
    # replacement ("still-stopping": its old supervisor stops behind the gate as well) or its
    # started supervisor ("stopped": no old mirror supervisor, so its stop returns at once and
    # no wall clock decides the branch).
    workers.install()
    gate = workers.root / "stop.gate"
    gate.write_bytes(b"")
    running = ("venues", "mirror") if other == "still-stopping" else ("venues",)
    workers.env["FAKE_STOP_GATE"] = str(gate)
    with gate.open("a", encoding="utf-8") as closed_gate:
        fcntl.flock(closed_gate, fcntl.LOCK_EX)
        old = {mode: workers.foreground(mode) for mode in running}
        del workers.env["FAKE_STOP_GATE"]  # Only the old workers stop behind the gate.
        original: dict[str, dict[str, Any]] = {}
        for mode in old:
            (original[mode],) = ready_rows(workers.ready(frozenset({mode})), mode)
        takeover = workers.run / "venues.takeover.lock"
        takeover.write_bytes(b"")
        takeover.chmod(0)
        # The stop wait is the subject: every old supervisor stops behind the closed gate.
        workers.env["PUBLIC_MARKET_STOP_WAIT_S"] = "1"
        result = workers.reload("venues", "mirror")
        assert result.returncode == 1, result.stdout + result.stderr
        assert "venues supervisor did not stop within 1 seconds" in result.stderr
        assert "venues reload incomplete: cannot prepare its takeover lock" in result.stderr
        assert "requested: venues" not in result.stdout
        assert stat.S_IMODE(takeover.stat().st_mode) == 0
        assert old["venues"].poll() is None
        if other == "still-stopping":
            assert "reload replacement requested: mirror pid=" in result.stdout
            assert "mirror reload incomplete" in result.stderr
            assert_held(workers.run / "mirror.takeover.lock")
        else:
            assert "public-market mirror supervisor not running; starting one" in result.stdout
            started = requested_pid(result, "mirror")
            assert f"public-market mirror supervisor running: pid={started}\n" in result.stdout
    for process in old.values():
        stdout, stderr = process.communicate(timeout=WAIT_S)
        assert process.returncode == 0, stdout + stderr
    attempts = 2 if other == "still-stopping" else 1
    rows = workers.observe(lambda events: len(ready_rows(events, "mirror")) >= attempts)
    replacement = ready_rows(rows, "mirror")[-1]
    assert replacement["attempt"] == attempts
    if other == "still-stopping":
        assert replacement["parent"] != original["mirror"]["parent"]
    else:
        assert replacement["parent"] == requested_pid(result, "mirror")
    assert replacement["args"] == expected_args(workers, "mirror")
    # Venues alone keeps no supervisor once its old one has exited; a rerun starts one.
    assert ready_rows(rows, "venues") == [original["venues"]]
    assert_free(workers.run / "venues.launcher.lock")


@pytest.mark.parametrize("damage", ["symlink", "directory", "unwritable"])
def test_reload_refuses_an_unusable_mode_log_before_any_signal(
    workers: Workers, damage: str
) -> None:
    # The supervisor a reload starts opens its mode's log only after the signals; a log
    # private_file would refuse there refuses the whole reload first, so no listed mode is left
    # without a supervisor. The bad log belongs to mirror, listed after ratios.
    workers.install()
    running = ("ratios", "mirror")
    original = []
    for mode in running:
        workers.foreground(mode)
        (row,) = ready_rows(workers.ready(frozenset({mode})), mode)
        original.append(row)
    log = workers.run / "mirror.log"
    if damage == "unwritable":
        log.chmod(0o400)  # The old supervisor keeps writing through the descriptor it holds.
    else:
        log.unlink()
        if damage == "directory":
            log.mkdir()
        else:
            log.symlink_to(workers.root / "elsewhere")
    supervisors = [os.pidfd_open(row["parent"]) for row in original]
    try:
        result = workers.reload(*running)
        assert result.returncode == 1
        assert "public-market startup:" in result.stderr
        assert "mirror.log" in result.stderr
        assert "supervisor stopped" not in result.stdout
        assert "requested" not in result.stdout
        # Nothing was signalled: both old supervisors and their workers keep running.
        assert not any(select.select([fd], [], [], 0)[0] for fd in supervisors)
        assert workers.events == original
        for mode in running:
            assert_held(workers.run / f"{mode}.launcher.lock")
            assert_held(worker_lock(workers, mode))
            assert_free(workers.run / f"{mode}.reload.lock")
        assert not (workers.root / "elsewhere").exists()
    finally:
        for fd in supervisors:
            os.close(fd)


@pytest.mark.parametrize("damage", ["symlink", "directory", "unwritable"])
def test_reload_skips_the_log_of_a_retired_mode_it_only_stops(
    workers: Workers, damage: str
) -> None:
    # A reload only stops a retired mode and starts nothing that would open its log, so an
    # unusable live.log must not refuse the reload that retires live and starts the venue modes.
    workers.install()
    installed = install_script_before_the_switch(workers)
    old = workers.foreground("live", script=installed)
    original = workers.ready(frozenset({"live"}))[0]
    deploy_current_script(workers, installed)
    log = workers.run / "live.log"
    if damage == "unwritable":
        log.chmod(0o400)  # The old supervisor keeps writing through the descriptor it holds.
    else:
        log.unlink()
        if damage == "directory":
            log.mkdir()
        else:
            log.symlink_to(workers.root / "elsewhere")
    result = workers.reload("live", *sorted(VENUE_MODES), script=installed)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "live.log" not in result.stderr
    assert "live supervisor stopped; live is retired and not started again" in result.stdout
    stdout, stderr = old.communicate(timeout=WAIT_S)
    assert old.returncode == 0, stdout + stderr
    rows = workers.observe(lambda events: ready_modes(events) >= VENUE_MODES)
    for mode in VENUE_MODES:
        (ready,) = ready_rows(rows, mode)
        assert ready["parent"] == requested_pid(result, mode)
        assert ready["args"] == expected_args(workers, mode)
    assert ready_rows(rows, "live") == [original]
    assert not any(row["event"] == "duplicate" for row in rows)
    assert_free(workers.run / "live.launcher.lock")
    assert not (workers.root / "elsewhere").exists()


def test_reload_holds_every_listed_reload_lock_until_it_ends(workers: Workers) -> None:
    # Review finding 4: the forked holder keeps every listed reload lock for the whole reload,
    # not only until its own parent exits.
    workers.install()
    listed = ("mirror", "ratios")
    gate = workers.root / "stop.gate"
    gate.write_bytes(b"")
    workers.env["FAKE_STOP_GATE"] = str(gate)
    with gate.open("a", encoding="utf-8") as closed_gate:
        fcntl.flock(closed_gate, fcntl.LOCK_EX)
        original: dict[str, dict[str, Any]] = {}
        for mode in listed:
            workers.foreground(mode)
            (original[mode],) = ready_rows(workers.ready(frozenset({mode})), mode)
        del workers.env["FAKE_STOP_GATE"]  # Only the old workers stop behind the gate.
        with ThreadPoolExecutor(max_workers=1) as executor:
            request = executor.submit(workers.reload, *listed)
            # The first reload waits in its stop: both old workers stop behind the closed gate.
            workers.observe(lambda events: stop_gated(events) >= set(listed))
            for mode in listed:
                assert_held(workers.run / f"{mode}.reload.lock")
            # A second reload naming any listed mode is refused whole, before any signal.
            for arguments in (("ratios",), ("venues", "mirror")):
                second = workers.reload(*arguments)
                assert second.returncode == 1, arguments
                assert "reload refused: another reload of this mode is running" in second.stderr
                assert "requested" not in second.stdout
            assert not (workers.counters / "venues").exists()
            assert_free(workers.run / "venues.launcher.lock")
            assert_free(workers.run / "venues.reload.lock")
            for mode in listed:
                assert_held(workers.run / f"{mode}.reload.lock")
            fcntl.flock(closed_gate, fcntl.LOCK_UN)
            result = request.result(timeout=WAIT_S)
    assert result.returncode == 0, result.stdout + result.stderr
    # The holder left with the reload: every lock is free again.
    for mode in listed:
        assert_free(workers.run / f"{mode}.reload.lock")
    rows = workers.observe(
        lambda events: all(len(ready_rows(events, mode)) >= 2 for mode in listed)
    )
    for mode in listed:
        assert_replaced(workers, result, rows, original[mode])
    assert not any(row["event"] == "duplicate" for row in rows)


@pytest.mark.parametrize("wait", ["0", "-3", "1.5", "soon"])
def test_reload_stop_wait_must_be_a_positive_whole_number(workers: Workers, wait: str) -> None:
    workers.install()
    workers.env["PUBLIC_MARKET_STOP_WAIT_S"] = wait
    result = run_owned(
        ["/bin/sh", str(SCRIPT), "reload", "mirror"],
        env=workers.env,
        timeout_s=WAIT_S,
    )
    assert result.returncode == 1
    assert "stop wait" in result.stderr
    assert not workers.events
    assert not workers.run.exists()


def test_roll_failure_is_logged_and_the_next_step_waits_the_daily_interval(
    workers: Workers,
) -> None:
    workers.install()
    workers.env.update(
        PUBLIC_MARKET_ROLL_INTERVAL_S="3",
        FAKE_PUBLIC_FAIL_MODE="roll",
        FAKE_PUBLIC_FAIL_COUNT="1",
        FAKE_PUBLIC_FAIL_STATUS="1",
    )
    workers.start()
    healthy = workers.ready(MODES - {"roll"})
    first_pids = {row["mode"]: row["pid"] for row in healthy}
    ready = workers.ready()
    roll = next(row for row in ready if row["mode"] == "roll")
    assert roll["attempt"] == 2
    assert roll["args"] == expected_args(workers, "roll")
    # A failed rolling-years step never stops or restarts another mode.
    assert {row["mode"]: row["pid"] for row in ready if row["mode"] != "roll"} == first_pids
    failures = [row for row in workers.events if row["event"] == "failed"]
    assert [(row["mode"], row["attempt"]) for row in failures] == [("roll", 1)]
    log = (workers.run / "roll.log").read_text(encoding="utf-8")
    assert "public-market roll step ended: status=1 next_step_seconds=3" in log
    assert "retry_seconds" not in log


def test_roll_step_that_ends_normally_runs_again_after_the_interval(workers: Workers) -> None:
    workers.install()
    workers.env.update(PUBLIC_MARKET_ROLL_INTERVAL_S="2", FAKE_PUBLIC_ONESHOT_MODE="roll")
    process = workers.foreground("roll")
    rows = workers.observe(lambda events: sum(row["event"] == "finished" for row in events) >= 2)
    steps = [row for row in rows if row["event"] == "finished"]
    assert [row["attempt"] for row in steps[:2]] == [1, 2]
    assert all(row["args"] == expected_args(workers, "roll") for row in steps)
    assert all(row["parent"] == process.pid for row in steps)
    log = (workers.run / "roll.log").read_text(encoding="utf-8")
    assert "public-market roll step ended: status=0 next_step_seconds=2" in log
    assert "retry_seconds" not in log
    process.terminate()
    process.communicate(timeout=WAIT_S)
    assert process.returncode == 0
    assert_free(workers.run / "roll.launcher.lock")


@pytest.mark.parametrize("interval", ["0", "-3", "1.5", "daily"])
def test_roll_interval_must_be_a_positive_whole_number(workers: Workers, interval: str) -> None:
    workers.install()
    workers.env["PUBLIC_MARKET_ROLL_INTERVAL_S"] = interval
    process = workers.foreground("roll")
    stdout, stderr = process.communicate(timeout=WAIT_S)
    assert process.returncode == 1
    assert "roll interval" in stdout + stderr
    assert not workers.events
    assert not workers.run.exists()


def test_archive_restart_reaches_a_worker_waiting_for_the_disk_by_its_run_dir_lock(
    workers: Workers,
) -> None:
    # The subject is restart: a worker waiting for the history disk holds only its run-dir
    # lock, and the restart finds and retires it through that lock. (The fixture worker never
    # exits while it waits, so this does not test the supervisor's own restart policy.)
    workers.install()
    workers.env["FAKE_PUBLIC_WAIT_MODE"] = "archive"
    workers.foreground("archive")
    rows = workers.observe(lambda events: any(row["event"] == "waiting" for row in events))
    waiting = next(row for row in rows if row["event"] == "waiting")
    assert waiting["attempt"] == 1
    assert waiting["args"] == expected_args(workers, "archive")
    assert_held(workers.run / "archive.worker.lock")
    result = workers.restart_archive()
    assert result.returncode == 0, result.stderr
    assert "worker retired" in result.stdout
    rows = workers.observe(
        lambda events: any(row["event"] == "waiting" and row["attempt"] == 2 for row in events)
    )
    replacement = next(row for row in rows if row["event"] == "waiting" and row["attempt"] == 2)
    assert replacement["parent"] == waiting["parent"]
    # Exactly one replacement, the one the restart requested, under the same supervisor.
    assert [row["attempt"] for row in rows if row["event"] == "waiting"] == [1, 2]
    assert not any(row["event"] in {"failed", "duplicate"} for row in rows)
    assert (workers.counters / "archive").read_text(encoding="utf-8") == "2"
    # Nothing of the history goes to the NVMe data volume while the disk is absent.
    assert not workers.data.exists()


# The block the switch deploy removed from start-recorder.sh (lines wrapped, commands unchanged).
OLD_MIRROR_BLOCK = """if [ -f /data/archive/mirror.py ]; then
  if [ ! -f /data/archive/manifests/stage1.complete ]; then
    if held /data/archive/.lock; then
      echo "archive fetch already running"
    else
      nohup setsid "$PY" -I /data/archive/mirror.py fetch 1 \\
        >> /data/archive/mirror.out 2>&1 < /dev/null &
      echo "archive stage 1 fetch started (pid $!)"
    fi
  fi
  if held /data/archive/.loop.lock; then
    echo "archive sync loop already running"
  else
    nohup setsid "$PY" -I /data/archive/mirror.py loop \\
      >> /data/archive/mirror.out 2>&1 < /dev/null &
    echo "archive sync loop started"
  fi
fi
"""
OLD_WRITER = """import os,socket
with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as channel:
    channel.sendto(b'{"event":"old-writer","mode":"old-mirror"}',os.environ['FAKE_PUBLIC_ENDPOINT'])
"""


@pytest.mark.parametrize("startup", ["switch-deploy", "control-old-mirror-block"])
def test_boot_after_the_switch_deploy_starts_only_new_supervisors_and_no_old_writer(
    workers: Workers, startup: str
) -> None:
    workers.install()
    # The retired NVMe archive still holds the old mirror program with an unfinished stage 1,
    # which the old start-recorder.sh resumed at every boot.
    archive = workers.data / "archive"
    (archive / "manifests").mkdir(parents=True)
    (archive / "mirror.py").write_text(OLD_WRITER, encoding="utf-8")
    before = sorted(path.relative_to(archive) for path in archive.rglob("*"))
    venv = workers.recorder / "venv/bin"
    venv.mkdir(parents=True)
    (venv / "python").symlink_to(sys.executable)
    text = RECORDER_START.read_text(encoding="utf-8")
    anchor = "# Public streams, ratios, history tools and reconciliation have independent owners.\n"
    assert text.count(anchor) == 1
    if startup == "control-old-mirror-block":
        # Positive control: the old block must start the old writer, or this test proves nothing.
        text = text.replace(anchor, OLD_MIRROR_BLOCK + anchor)
    # Only relocate the volume paths of the original script; its startup logic stays exact.
    text = (
        text.replace("/data/recorder", "@RECORDER@")
        .replace("/data", str(workers.data))
        .replace("@RECORDER@", str(workers.recorder))
    )
    script = workers.recorder / "start-recorder.sh"
    script.write_text(text, encoding="utf-8")
    (workers.recorder / "start-public-market.sh").write_bytes(SCRIPT.read_bytes())
    tape = workers.data / "tape"
    tape.mkdir()
    with (tape / ".lock").open("a", encoding="utf-8") as recorder_lock:
        # The tape recorder already runs; this boot must not start another one.
        fcntl.flock(recorder_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = run_owned(
            ["/bin/sh", str(script)],
            env=workers.env,
            timeout_s=WAIT_S,
            wait_for_handoff=True,
            owner=workers.owner,
        )
    assert result.returncode == 0, result.stderr
    assert "recorder already running" in result.stdout
    assert result.stdout.count("public-market startup requested") == len(MODES)
    # The container start starts the three venue workers and never the retired combined live.
    for mode in VENUE_MODES:
        assert f"public-market startup requested: {mode} pid=" in result.stdout
    assert "public-market startup requested: live pid=" not in result.stdout
    ready = workers.ready()
    assert {row["mode"] for row in ready} == MODES
    assert all(row["args"] == expected_args(workers, row["mode"]) for row in ready)
    if startup == "control-old-mirror-block":
        workers.observe(lambda events: any(row["event"] == "old-writer" for row in events))
        assert "archive sync loop started" in result.stdout
        assert (archive / "mirror.out").exists()
        return
    assert not any(line.startswith("archive") for line in result.stdout.splitlines())
    assert not any(row["event"] == "old-writer" for row in workers.events)
    assert sorted(path.relative_to(archive) for path in archive.rglob("*")) == before
