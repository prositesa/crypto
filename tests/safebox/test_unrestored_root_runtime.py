"""Actual Linux root-only boot/peers; no init, vault, role or deployment approval."""

import json
import os
import signal
import socket
import stat
import subprocess
import sys
import threading
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import TextIO

import pytest
from scripts.linux_uid_peer_fixture import FILESYSTEM_ROOT, start_sender

from tests.safebox.vault.test_process_output import process_output_state as process_output_state  # noqa: PLC0414 -- Opt-in exact process-global restoration.
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox import bootstrap, sbx
from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.gate.server import Listener, ListenerRetirementError, ServerError
from trader_safebox.vault.clock import SystemClock
from trader_safebox.vault.import_legacy import ImportOwner
from trader_safebox.vault.init_owner import InitOwner
from trader_safebox.vault.process_output import ProcessOutput, install_process_output
from trader_safebox.vault.tls_owner import TlsInitOwner
from trader_safebox.vault.vaultkey import KeyIntake, VaultKey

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


@pytest.fixture
def native_root_target() -> Iterator[Path]:
    parent = FILESYSTEM_ROOT / ("si5-peer-fs-" + uuid.uuid4().hex)
    parent.mkdir(mode=0o700)
    try:
        yield parent / "root.sock"
    finally:
        # Only this fresh test directory and the actual runtime's one empty lock.
        lock = parent / ".root-maintenance.lock"
        if lock.exists():
            info = lock.lstat()
            assert stat.S_ISREG(info.st_mode)
            assert (info.st_uid, info.st_gid, info.st_nlink) == (1000, 1000, 1)
            assert stat.S_IMODE(info.st_mode) == 0o600
            assert lock.read_bytes() == b""
            lock.unlink()
        parent.rmdir()


@pytest.mark.parametrize(
    "verb", ["init", "restore", "vault.import_legacy", "mail.set", "gate.write"]
)
def test_native_root_and_unlisted_uid_never_reach_caller_handler_or_init_ack(  # noqa: PLR0915 -- One native peer/listener lifetime with explicit cleanup.
    native_root_target: Path, verb: str
) -> None:
    assert os.getresuid() == (1000, 1000, 1000)
    target = native_root_target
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


def test_foreign_path_survives_root_maintenance_refusal(tmp_path: Path) -> None:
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

    attempted: list[threading.Thread] = []

    def refuse(thread: threading.Thread) -> None:
        attempted.append(thread)
        raise RuntimeError("native fixture thread start refused")

    monkeypatch.setattr(threading.Thread, "start", refuse)
    with pytest.raises(RuntimeError, match="native fixture thread start refused"):
        listener.start_root_maintenance(SystemClock())
    listener.stop()
    assert not address.exists()
    assert listener._socket is None or listener._socket.fileno() == -1
    assert len(attempted) == 1
    assert attempted[0].ident is None
    assert not attempted[0].is_alive()
    assert {p.name for p in Path("/proc/self/fd").iterdir()} == before


def maintenance(path: Path) -> Listener:
    return Listener(
        "root.sock",
        str(path),
        handler=no_handler,
        events=sbx._MaintenanceEvents(),
        clock=SystemClock(),
        mode=0o700,
    )


def reachable(listener: socket.socket, path: Path) -> None:
    listener.settimeout(2)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(2)
        client.connect(str(path))
        accepted, _ = listener.accept()
        accepted.close()


def test_second_live_maintenance_owner_and_failed_stop_retain_first_inode(tmp_path: Path) -> None:
    path = tmp_path / "root.sock"
    first, second = maintenance(path), maintenance(path)
    first.start_root_maintenance(SystemClock())
    before = path.stat()
    try:
        with pytest.raises(ServerError, match="owner already active"):
            second.start_root_maintenance(SystemClock())
        second.stop()
        assert (path.stat().st_dev, path.stat().st_ino) == (before.st_dev, before.st_ino)
        assert first._socket is not None
        assert first._socket.fileno() >= 0
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(2)
            client.connect(str(path))  # Reachability only; native uid1000 is not Root admission.
    finally:
        second.stop()
        first.stop()
    assert not path.exists()


def test_live_listener_without_the_maintenance_lease_is_never_cleared(tmp_path: Path) -> None:
    path = tmp_path / "root.sock"
    owner = maintenance(path)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as foreign:
        foreign.bind(str(path))
        foreign.listen(4)
        before = path.stat()
        try:
            with pytest.raises(ServerError, match="socket is live"):
                owner.start_root_maintenance(SystemClock())
            owner.stop()
            assert path.stat().st_ino == before.st_ino
            reachable(foreign, path)  # The rejected owner's native liveness probe queued first.
        finally:
            owner.stop()
    path.unlink()


@pytest.mark.parametrize("when", ["stop", "thread_start"])
def test_cleanup_retains_unrelated_replacement_inode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, when: str
) -> None:
    path = tmp_path / "root.sock"
    owner = maintenance(path)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as replacement:

        def replace() -> None:
            path.unlink()
            replacement.bind(str(path))
            replacement.listen(1)

        def refuse(_thread: threading.Thread) -> None:
            replace()
            raise RuntimeError("replacement start refusal")

        try:
            if when == "stop":
                owner.start_root_maintenance(SystemClock())
                replace()
            else:
                with monkeypatch.context() as patch:
                    patch.setattr(threading.Thread, "start", refuse)
                    with pytest.raises(RuntimeError, match="replacement start refusal"):
                        owner.start_root_maintenance(SystemClock())
            identity = path.stat().st_dev, path.stat().st_ino
            owner.stop()
            owner.stop()
            assert (path.stat().st_dev, path.stat().st_ino) == identity
            reachable(replacement, path)
        finally:
            owner.stop()
    path.unlink()


def test_stale_native_endpoint_recovers_and_the_runtime_lock_remains_reusable(
    tmp_path: Path,
) -> None:
    path = tmp_path / "root.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stale:
        stale.bind(str(path))
    descriptor = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    old = os.fstat(descriptor)
    owner = maintenance(path)
    try:
        owner.start_root_maintenance(SystemClock())
        assert path.stat().st_ino != old.st_ino
        lock = tmp_path / ".root-maintenance.lock"
        lock_inode = lock.stat().st_ino
        assert stat.S_IMODE(lock.stat().st_mode) == 0o600
        assert lock.read_bytes() == b""
        owner.stop()
        later = maintenance(path)
        try:
            later.start_root_maintenance(SystemClock())
            assert lock.stat().st_ino == lock_inode
        finally:
            later.stop()
        assert not path.exists()
    finally:
        owner.stop()
        os.close(descriptor)


def test_parent_swap_start_failure_cleans_only_retained_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime, retained = tmp_path / "run", tmp_path / "retained"
    runtime.mkdir(mode=0o700)
    path = runtime / "root.sock"
    owner = maintenance(path)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as replacement:

        def refuse(_thread: threading.Thread) -> None:
            runtime.rename(retained)
            runtime.mkdir(mode=0o700)
            replacement.bind(str(path))
            replacement.listen(1)
            raise RuntimeError("parent swap start refusal")

        try:
            with monkeypatch.context() as patch:
                patch.setattr(threading.Thread, "start", refuse)
                with pytest.raises(RuntimeError, match="parent swap start refusal"):
                    owner.start_root_maintenance(SystemClock())
            identity = path.stat().st_ino
            owner.stop()
            assert path.stat().st_ino == identity
            assert not (retained / "root.sock").exists()
            reachable(replacement, path)
        finally:
            owner.stop()
    path.unlink()


@pytest.mark.parametrize("phase", ["constructor", "bind", "listen"])
def test_native_socket_start_failures_close_fds_release_lock_and_allow_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    path = tmp_path / "root.sock"
    owner = maintenance(path)
    before = {p.name for p in Path("/proc/self/fd").iterdir()}

    class RefusedSocket(socket.socket):
        def __init__(self, family: int, kind: int) -> None:
            if phase == "constructor":
                raise OSError("fixture native socket constructor refused")
            super().__init__(family, kind)

        def bind(self, address: object) -> None:
            if phase == "bind":
                raise OSError("fixture native socket bind refused")
            assert isinstance(address, (str, bytes))
            super().bind(address)

        def listen(self, backlog: int = 0) -> None:  # noqa: ARG002 -- Preserve native fault-injection signature.
            raise OSError("fixture native socket listen refused")

    with monkeypatch.context() as patch:
        patch.setattr(socket, "socket", RefusedSocket)
        with pytest.raises(OSError, match="fixture native socket"):
            owner.start_root_maintenance(SystemClock())
    owner.stop()
    assert {p.name for p in Path("/proc/self/fd").iterdir()} == before
    assert owner._socket is None
    assert owner._thread is None
    later = maintenance(path)
    try:
        later.start_root_maintenance(
            SystemClock()
        )  # Includes genuine stale recovery after listen failed.
    finally:
        later.stop()
    assert not path.exists()


@pytest.mark.parametrize("damage", ["symlink", "hardlink", "mode", "nonempty"])
def test_untrusted_runtime_lock_metadata_never_creates_a_root_listener(
    tmp_path: Path, damage: str
) -> None:
    lock = tmp_path / ".root-maintenance.lock"
    if damage == "symlink":
        other = tmp_path / "other"
        other.write_bytes(b"foreign DATA")
        lock.symlink_to(other)
    else:
        lock.write_bytes(b"foreign DATA" if damage == "nonempty" else b"")
        lock.chmod(0o644 if damage == "mode" else 0o600)
        if damage == "hardlink":
            os.link(lock, tmp_path / "alias")
    before = census(tmp_path)
    owner = maintenance(tmp_path / "root.sock")
    try:
        with pytest.raises((OSError, ServerError)):
            owner.start_root_maintenance(SystemClock())
        owner.stop()
        assert census(tmp_path) == before
    finally:
        owner.stop()


def test_failure_after_actual_thread_start_contains_owned_thread_and_fds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "root.sock"
    owner = maintenance(path)
    actual_start = threading.Thread.start
    owned: list[threading.Thread] = []
    before = {p.name for p in Path("/proc/self/fd").iterdir()}

    def started_then_refused(thread: threading.Thread) -> None:
        actual_start(thread)
        owned.append(thread)
        raise RuntimeError("fixture failure after actual thread start")

    try:
        with monkeypatch.context() as patch:
            patch.setattr(threading.Thread, "start", started_then_refused)
            with pytest.raises(RuntimeError, match="fixture failure after actual thread start"):
                owner.start_root_maintenance(SystemClock())
        assert len(owned) == 1
        assert not owned[0].is_alive()
        assert not path.exists()
        assert {p.name for p in Path("/proc/self/fd").iterdir()} == before
    finally:
        owner._stopping.set()
        owner.stop()
        for thread in owned:
            thread.join(10)


def test_stale_recovery_rechecks_retained_inode_after_actual_native_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "root.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stale:
        stale.bind(str(path))
    owner = maintenance(path)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as replacement:

        class ReplacedProbe(socket.socket):
            def connect(self, address: object) -> None:
                assert isinstance(address, (str, bytes))
                try:
                    super().connect(address)
                except ConnectionRefusedError:
                    path.unlink()
                    replacement.bind(str(path))
                    replacement.listen(1)
                    raise

        try:
            with monkeypatch.context() as patch:
                patch.setattr(socket, "socket", ReplacedProbe)
                with pytest.raises(ServerError, match="stale identity changed"):
                    owner.start_root_maintenance(SystemClock())
            inode = path.stat().st_ino
            owner.stop()
            assert path.stat().st_ino == inode
            reachable(replacement, path)
        finally:
            owner.stop()
    path.unlink()


@pytest.mark.parametrize("damage", ["symlink", "mode"])
def test_runtime_parent_custody_refuses_alias_or_public_directory(
    tmp_path: Path, damage: str
) -> None:
    actual = tmp_path / "actual"
    actual.mkdir(mode=0o700)
    parent = actual
    if damage == "symlink":
        parent = tmp_path / "alias"
        parent.symlink_to(actual, target_is_directory=True)
    else:
        actual.chmod(0o755)
    owner = maintenance(parent / "root.sock")
    try:
        with pytest.raises(ServerError, match="maintenance runtime"):
            owner.start_root_maintenance(SystemClock())
        owner.stop()
        assert not list(actual.iterdir())
    finally:
        owner.stop()


def test_bootstrap_entry_always_uses_unrestored_path_even_when_private_files_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Branch-selection DATA only, not Root/UID/key/slot approval."""
    layout = replace(sbx.production_layout(), state=tmp_path)
    (tmp_path / "sbox.db").write_bytes(b"existing private bytes must remain untouched")
    before = census(tmp_path)
    observed: list[sbx.Layout] = []
    monkeypatch.setattr(sbx, "production_layout", lambda: layout)

    def maintenance(candidate: sbx.Layout, _clock: SystemClock) -> int:
        observed.append(candidate)
        return 78

    monkeypatch.setattr(sbx, "_unrestored_main", maintenance)
    assert sbx.bootstrap_maintenance() == 78
    assert observed == [layout]
    assert census(tmp_path) == before


@pytest.mark.usefixtures("process_output_state")
def test_bootstrap_retains_actual_owners_while_a_listener_worker_is_unretired(  # noqa: PLR0915 -- One owner lifetime and its physical retirement stay together.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The test-owned blocked handler is real; no native Root or credentials are claimed."""
    entered, release = threading.Event(), threading.Event()
    current, following = VaultKey(b"Q" * 32), VaultKey(b"R" * 32)
    intake = KeyIntake(current, following, ())
    owned: list[tuple[ImportOwner, InitOwner, TlsInitOwner]] = []
    closes: list[bool] = []
    actual_close = bootstrap._close_owners

    def handler(_lease: AcceptedConnection) -> None:
        entered.set()
        release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    listener = Listener(
        "sbox.sock", "\0retirement-" + uuid.uuid4().hex,
        handler=handler, events=sbx._MaintenanceEvents(), clock=SystemClock(),
    )  # fmt: skip
    peer, raw = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    lease = listener._admission._reserve(raw, listener._admission.policy.peers[1001], os.getpid())
    worker: threading.Thread | None = None

    def close_owners(
        tls: TlsInitOwner | None, initializer: InitOwner | None, importer: ImportOwner | None
    ) -> None:
        closes.append(True)
        actual_close(tls, initializer, importer)

    def run_with_listener(
        _intake: KeyIntake,
        _metadata: object,
        importer: ImportOwner,
        initializer: InitOwner,
        tls: TlsInitOwner,
        *,
        setup_only: bool,
    ) -> int:
        assert not setup_only
        owned.append((importer, initializer, tls))
        try:
            listener.stop()
        except ListenerRetirementError as error:
            raise BaseExceptionGroup(
                "startup and retirement", [RuntimeError("startup"), error]
            ) from None
        raise AssertionError("an active worker was reported retired")

    try:
        listener._spawn(lease)
        worker = listener._live[lease]
        assert entered.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        monkeypatch.setattr(bootstrap, "_native_process", lambda: None)
        monkeypatch.setattr(bootstrap, "read_key_intake", lambda _fd: intake)
        monkeypatch.setattr(sys, "argv", ["bootstrap.py"])
        monkeypatch.setattr(bootstrap, "_close_owners", close_owners)
        monkeypatch.setattr(bootstrap, "_start", run_with_listener)
        with pytest.raises(BaseExceptionGroup, match="startup and retirement"):
            bootstrap.main()
        assert len(owned) == 1
        assert worker.is_alive()
        importer, initializer, tls = owned[0]
        assert not importer._closed
        assert not initializer._closed
        assert not tls._closed
        assert not current.is_wiped
        assert not following.is_wiped
        assert closes == []
        output = install_process_output(sys.stdout, sys.stderr)
        assert output.masker.mask(current.render_text()) == "***"
        assert output.masker.mask(following.render_text()) == "***"
        output.check()
    finally:
        release.set()
        if worker is not None:
            worker.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        peer.close()
        if not lease.closed and (worker is None or not worker.is_alive()):
            lease.close()
        if owned:
            importer, initializer, tls = owned[0]
            actual_close(tls, initializer, importer)
        current.wipe()
        following.wipe()
    assert worker is not None
    assert not worker.is_alive()


@pytest.mark.usefixtures("process_output_state")
@pytest.mark.parametrize("failure", ["maintenance", "owner-close"])
def test_retained_import_intake_wipes_both_masters_on_owned_failure(
    monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Key lifetime DATA only; native process guard is deliberately not approval."""
    current, following = VaultKey(b"Q" * 32), VaultKey(b"R" * 32)
    intake = KeyIntake(current, following, ())
    observed: list[ImportOwner] = []
    monkeypatch.setattr(bootstrap, "_native_process", lambda: None)
    monkeypatch.setattr(bootstrap, "read_key_intake", lambda _fd: intake)
    monkeypatch.setattr(sys, "argv", ["bootstrap.py"])

    def fail_maintenance(
        *, import_owner: ImportOwner, init_owner: InitOwner, tls_owner: TlsInitOwner
    ) -> int:
        assert type(import_owner) is ImportOwner
        assert type(init_owner) is InitOwner
        assert type(tls_owner) is TlsInitOwner
        observed.append(import_owner)
        assert not current.is_wiped
        assert not following.is_wiped
        raise RuntimeError("public import lifetime DATA failure")

    def fail_close(_owner: ImportOwner) -> None:
        raise RuntimeError("public import lifetime DATA failure")

    monkeypatch.setattr(sbx, "bootstrap_maintenance", fail_maintenance)
    if failure == "owner-close":
        monkeypatch.setattr(ImportOwner, "close", fail_close)
    if failure == "maintenance":
        with pytest.raises(RuntimeError, match=r"^public import lifetime DATA failure$"):
            bootstrap.main()
    else:
        with pytest.raises(
            BaseExceptionGroup, match="SBOX_BOOTSTRAP_AND_RETIREMENT_FAILED"
        ) as failed:
            bootstrap.main()
        assert len(failed.value.exceptions) == 2
        assert all(isinstance(error, RuntimeError) for error in failed.value.exceptions)
        assert all(
            str(error) == "public import lifetime DATA failure" for error in failed.value.exceptions
        )
    assert len(observed) == 1
    assert current.is_wiped
    assert following.is_wiped


@pytest.mark.usefixtures("process_output_state")
def test_bootstrap_installs_before_fd3_and_preserves_all_original_cleanup_failures(  # noqa: PLR0915 -- One genuine startup/three-owner cleanup and key-wipe lifetime.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    current, following = VaultKey(b"Q" * 32), VaultKey(b"R" * 32)
    intake = KeyIntake(current, following, ())
    current_text, following_text = current.render_text(), following.render_text()
    installations: list[ProcessOutput] = []
    reads: list[int] = []
    closes: list[str] = []
    primary = RuntimeError("synthetic original startup failure")
    tls_error = OSError("synthetic tls cleanup failure")
    init_error = ValueError("synthetic init cleanup failure")
    import_error = RuntimeError("synthetic import cleanup failure")
    original_install = install_process_output
    original_tls = TlsInitOwner.close
    original_init = InitOwner.close
    original_import = ImportOwner.close

    def install(stdout: TextIO, stderr: TextIO) -> ProcessOutput:
        output = original_install(stdout, stderr)
        installations.append(output)
        return output

    def native() -> None:
        assert len(installations) == 1

    def read(descriptor: int) -> KeyIntake:
        assert len(installations) == 1
        reads.append(descriptor)
        return intake

    def start(
        _intake: KeyIntake,
        _metadata: object,
        importer: ImportOwner,
        initializer: InitOwner,
        tls: TlsInitOwner,
        *,
        setup_only: bool,
    ) -> int:
        assert not setup_only
        output = installations[0]
        assert output.masker.mask(current.render_text()) == "***"
        assert output.masker.mask(following.render_text()) == "***"
        assert not importer._closed
        assert not initializer._closed
        assert not tls._closed
        raise primary

    def close_tls(value: TlsInitOwner) -> None:
        original_tls(value)
        closes.append("tls")
        raise tls_error

    def close_init(value: InitOwner) -> None:
        original_init(value)
        closes.append("init")
        raise init_error

    def close_import(value: ImportOwner) -> None:
        original_import(value)
        closes.append("import")
        raise import_error

    monkeypatch.setattr(bootstrap, "install_process_output", install)
    monkeypatch.setattr(bootstrap, "_native_process", native)
    monkeypatch.setattr(bootstrap, "read_key_intake", read)
    monkeypatch.setattr(bootstrap, "_start", start)
    monkeypatch.setattr(TlsInitOwner, "close", close_tls)
    monkeypatch.setattr(InitOwner, "close", close_init)
    monkeypatch.setattr(ImportOwner, "close", close_import)
    monkeypatch.setattr(sys, "argv", ["bootstrap.py"])
    try:
        with pytest.raises(
            BaseExceptionGroup, match="SBOX_BOOTSTRAP_AND_RETIREMENT_FAILED"
        ) as failed:
            bootstrap.main()
        assert failed.value.exceptions[0] is primary
        cleanup = failed.value.exceptions[1]
        assert isinstance(cleanup, BaseExceptionGroup)
        assert cleanup.exceptions == (tls_error, init_error, import_error)
        assert reads == [3]
        assert closes == ["tls", "init", "import"]
        assert current.is_wiped
        assert following.is_wiped
        output = install_process_output(sys.stdout, sys.stderr)
        assert output is installations[0]
        assert output.masker.mask(current_text) == "***"
        assert output.masker.mask(following_text) == "***"
        output.check()
    finally:
        current.wipe()
        following.wipe()
