"""Actual Linux root-only boot/peers; no init, vault, role or deployment approval."""

import json
import os
import signal
import stat
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import cast

import pytest
from scripts.linux_uid_peer_fixture import start_sender

from trader_safebox import sbx
from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.gate.server import Listener, Protected, ProtectError, ServerError
from trader_safebox.vault.clock import SystemClock

CHILD = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from trader_safebox import sbx
state, run = Path(sys.argv[2]), Path(sys.argv[3])
sbx.production_layout = lambda: sbx.Layout(
 state, run, str(run/'sbox.sock'), str(run/'root.sock'),
 str(run/'web.sock'), str(run/'attest.sock'))
def forbidden(*a, **k): raise AssertionError('mutable startup must not run')
sbx.selftest.run = forbidden
sbx.Ledger = forbidden
sbx.Journal = forbidden
sbx.production_seams = forbidden
sys.exit(sbx.main(['serve']))
"""


def census(root: Path) -> dict[str, tuple[int, int, int, int, bytes | None]]:
    result = {}
    for path in (root, *root.rglob("*")):
        info = path.lstat()
        result[path.relative_to(root).as_posix()] = (
            info.st_dev,
            info.st_ino,
            info.st_mode,
            info.st_size,
            None if path.is_dir() else path.read_bytes(),
        )
    return result


def wait_for(predicate: Callable[[], bool], child: subprocess.Popen[str] | None = None) -> None:
    clock = SystemClock()
    deadline = clock.monotonic_ns() + 10_000_000_000
    while not predicate():
        if child is not None and child.poll() is not None:
            raise AssertionError("actual main exited before root socket")
        if clock.monotonic_ns() >= deadline:
            raise AssertionError("native fixture did not reach observed condition")
        threading.Event().wait(0.01)


@contextmanager
def running_main(state: Path, run: Path) -> Iterator[subprocess.Popen[str]]:
    source = Path(__file__).resolve().parents[2] / "src"
    child = subprocess.Popen(
        [sys.executable, "-I", "-B", "-c", CHILD, str(source), str(state), str(run)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        yield child
    finally:
        if child.poll() is None:
            child.send_signal(signal.SIGTERM)
        try:
            child.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.communicate(timeout=10)
            raise


@pytest.mark.parametrize("state_kind", ["missing", "empty", "corrupt"])
def test_actual_main_unrestored_keeps_only_root_socket_and_never_initializes(
    tmp_path: Path, state_kind: str
) -> None:
    state, run = tmp_path / "private", tmp_path / "run"
    state.mkdir(mode=0o700)
    run.mkdir(mode=0o700)
    if state_kind != "missing":
        (state / "sbox.db").write_bytes(b"" if state_kind == "empty" else b"not SQLite DATA")
    before = census(state)
    with running_main(state, run) as child:
        wait_for((run / "root.sock").is_socket, child)
        wait_for((run / "status.json").is_file, child)
        assert child.poll() is None
        assert stat.S_IMODE((run / "root.sock").stat().st_mode) == 0o700
        assert json.loads((run / "status.json").read_bytes())["word"] == "UNRESTORED"
        assert {p.name for p in run.iterdir() if p.is_socket()} == {"root.sock"}
        assert census(state) == before
        assert not (state / "journal").exists()
        assert not (state / "pins.json").exists()
        assert not (state / "STATE").exists()
        child.send_signal(signal.SIGTERM)
        child.wait(timeout=10)
        assert child.returncode == 78
    assert not (run / "root.sock").exists()
    assert census(state) == before


class Events:
    def __init__(self) -> None:
        self.rows: list[dict[str, str | int]] = []

    def record(self, kind: str, fields: Mapping[str, str | int]) -> None:
        assert kind == "SECURITY_EVENT"
        self.rows.append(dict(fields))


def no_handler(_lease: object) -> None:
    raise AssertionError("caller handler must not be retained in maintenance mode")


@pytest.mark.parametrize(
    "verb", ["init", "restore", "vault.import_legacy", "mail.set", "gate.write"]
)
def test_native_root_and_unlisted_uid_never_reach_caller_handler_or_init_ack(  # noqa: PLR0915 -- One native peer/listener lifetime with explicit cleanup.
    tmp_path: Path, verb: str
) -> None:
    assert os.getresuid() == (1000, 1000, 1000)
    target = tmp_path / "root.sock"
    events = Events()
    listener = Listener(
        "root.sock", str(target), handler=no_handler, events=events, clock=SystemClock(), mode=0o700
    )
    body = json.dumps({"v": 1, "verb": verb, "payload": {}}).encode()
    frame = len(body).to_bytes(4, "big") + body
    listener.start_root_maintenance(SystemClock())
    actual_handler = listener._handler
    completed = threading.Event()
    observed: list[tuple[int, int]] = []

    def observe(lease: AcceptedConnection) -> None:
        observed.append((lease.uid, lease.pid))
        try:
            actual_handler(lease)
        finally:
            completed.set()

    listener._handler = observe
    try:
        root = start_sender(0, str(target), frame, (), 0, finish_write=True)
        try:
            root_pid = root.ready()
            wait_for(completed.is_set)
            wait_for(lambda: listener.connection_count == 0)
            assert observed == [(0, root_pid)]
        finally:
            root.close()
        listener.refusals.flush(force=True)
        assert events.rows == []  # Real kernel root admitted; unknown/missing handlers close.

        def foreign_refused() -> bool:
            listener.refusals.flush(force=True)
            return bool(events.rows)

        foreign = start_sender(1000, str(target), frame, (), 0, finish_write=True)
        try:
            assert foreign.ready() > 0
            wait_for(foreign_refused)
            assert observed == [(0, root_pid)]
        finally:
            foreign.close()
        listener.refusals.flush(force=True)
        assert len(events.rows) == 1
        assert events.rows[0]["uid"] == 1000
        assert listener.connection_count == 0
    finally:
        listener.stop()
    assert not target.exists()
    assert listener._socket is not None
    assert listener._socket.fileno() == -1
    assert listener._thread is not None
    assert not listener._thread.is_alive()
    assert listener.connection_count == 0


@pytest.mark.parametrize("socket_name", ["sbox.sock", "web.sock", "attest.sock", "sbgk.sock"])
def test_maintenance_api_cannot_start_another_listener(tmp_path: Path, socket_name: str) -> None:
    target = tmp_path / "root.sock"
    listener = Listener(
        socket_name,
        str(target),
        handler=no_handler,
        events=sbx._MaintenanceEvents(),
        clock=SystemClock(),
        mode=0o700,
    )
    with pytest.raises(ServerError, match=r"root\.sock only"):
        listener.start_root_maintenance(SystemClock())
    assert not target.exists()


def test_original_protected_gate_guard_and_foreign_path_survive(tmp_path: Path) -> None:
    target = tmp_path / "root.sock"
    target.write_bytes(b"foreign DATA")
    listener = Listener(
        "root.sock",
        str(target),
        handler=no_handler,
        events=sbx._MaintenanceEvents(),
        clock=SystemClock(),
        mode=0o700,
    )
    with pytest.raises(ProtectError, match="listen only after protect"):
        listener.start(cast("Protected", object()))
    with pytest.raises(ServerError, match="foreign entry"):
        listener.start_root_maintenance(SystemClock())
    assert target.read_bytes() == b"foreign DATA"
    listener.stop()
    assert target.read_bytes() == b"foreign DATA"


def test_invalid_runtime_parent_and_bounded_diagnostics_do_not_create_state(tmp_path: Path) -> None:
    state, run = tmp_path / "private", tmp_path / "absent-run"
    layout = sbx.Layout(state, run, str(run / "sbox.sock"), str(run / "root.sock"))
    assert sbx.serve_unrestored(layout, clock=SystemClock(), stop=threading.Event()) == 78
    assert not state.exists()
    assert not run.exists()
    events = sbx._MaintenanceEvents()
    for _ in range(100):
        events.record("DATA", {"secret": "not retained"})
    assert vars(events) == {"observed": 32}


@pytest.mark.parametrize("shape", ["mode", "relative", "abstract", "name"])
def test_maintenance_refuses_wrong_socket_shape_before_binding(tmp_path: Path, shape: str) -> None:
    address = str(tmp_path / "root.sock")
    if shape == "relative":
        address = "root.sock"
    elif shape == "abstract":
        address = "\0maintenance-forbidden"
    elif shape == "name":
        address = str(tmp_path / "sbox.sock")
    listener = Listener(
        "root.sock",
        address,
        handler=no_handler,
        events=sbx._MaintenanceEvents(),
        clock=SystemClock(),
        mode=0o666 if shape == "mode" else 0o700,
    )
    with pytest.raises(ServerError, match=r"root\.sock only"):
        listener.start_root_maintenance(SystemClock())
    assert not list(tmp_path.iterdir())


def test_maintenance_thread_start_failure_closes_owned_fd_and_socket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    address = tmp_path / "root.sock"
    listener = Listener(
        "root.sock",
        str(address),
        handler=no_handler,
        events=sbx._MaintenanceEvents(),
        clock=SystemClock(),
        mode=0o700,
    )
    before = {p.name for p in Path("/proc/self/fd").iterdir()}

    def refuse(_thread: threading.Thread) -> None:
        raise RuntimeError("native fixture thread start refused")

    monkeypatch.setattr(threading.Thread, "start", refuse)
    with pytest.raises(RuntimeError, match="native fixture thread start refused"):
        listener.start_root_maintenance(SystemClock())
    listener.stop()
    assert not address.exists()
    assert listener._socket is None
    assert listener._thread is None
    assert {p.name for p in Path("/proc/self/fd").iterdir()} == before
