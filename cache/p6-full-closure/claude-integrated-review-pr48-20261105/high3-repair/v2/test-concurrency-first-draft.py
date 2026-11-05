"""Real prior-boot files/SQLite and actual current kernel boot; no Root/entry grant."""

import asyncio
import os
import sqlite3
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event
from types import MethodType

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.execution.test_ejournal import safety_record
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.store.support import timeout_s
from trader.config.settings import Settings
from trader.execution.ejournal import EmergencyJournal
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import admin_composition as composition
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.control_fallback import ControlFallback
from trader.sys.service.kernel_boot import kernel_boot_id
from trader.sys.service.safety_runtime import SafetyRuntime
from trader.sys.service.server import CORE_PEER_UIDS, CoreServer
from trader_domain.clock import ManualClock
from trader_domain.exec_journal import SinkFailureError

PRIOR = "fixture-previous-boot"
type Inputs = tuple[Settings, ExecutionStoreRuntime, Path]


@pytest.fixture
def inputs(tmp_path: Path) -> Iterator[Inputs]:
    settings = settings_at(tmp_path)
    store = ExecutionStoreRuntime(ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=500)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    directory = settings.bootstrap.data_path() / "emergency"
    directory.mkdir(mode=0o700)
    try:
        yield settings, store, directory
    finally:
        store.close()


def previous(inputs: Inputs) -> bytes:
    settings, store, directory = inputs
    assert kernel_boot_id() != PRIOR
    prealloc = settings.values["exec.ejournal.prealloc_mb"]
    spares = settings.values["exec.ejournal.spare_files"]
    assert type(prealloc) is int
    assert type(spares) is int
    with closing(
        EmergencyJournal(
            directory,
            PRIOR,
            store.clock,
            owner_uid=os.geteuid(),
            prealloc_mb=prealloc,
            spare_files=spares,
        )
    ) as journal:
        ControlFallback.provision(
            journal, StoreControlAudit(store.core_writer, timeout_ms=500), timeout_ms=500
        ).close()
        journal.reserve(safety_record())
    return (directory / (PRIOR + ".ejl")).read_bytes()


def server(inputs: Inputs, monkeypatch: pytest.MonkeyPatch) -> CoreServer:
    settings, store, directory = inputs
    monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", directory)
    return composition.AdminServerFactory(store, settings=settings)(
        FakePublicHub(),
        health,
        path=directory.parent / "boot.sock",
        socket_gid=os.getgid(),
        allowed_uids=CORE_PEER_UIDS,
    )


@pytest.mark.parametrize("torn", [False, True])
def test_actual_factory_recovers_previous_boot_before_opening_actual_current_boot(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch, torn: bool
) -> None:
    _settings, store, directory = inputs
    original = previous(inputs)
    if torn:
        path = directory / (PRIOR + ".ejl")
        end = original.index(b"\0")
        with path.open("r+b") as stream:
            stream.seek(end)
            stream.write(b'{"incomplete":')
            stream.flush()
            os.fsync(stream.fileno())
        original = path.read_bytes()
    current = directory / (kernel_boot_id() + ".ejl")
    assert not current.exists()
    built = server(inputs, monkeypatch)
    try:
        callback = built._owned_shutdown
        assert isinstance(callback, MethodType)
        owner = callback.__self__
        assert type(owner) is SafetyRuntime
        assert owner.boot_id == kernel_boot_id()
        assert not owner.control.authority.live_authorized
        assert owner.emergency.clock is store.clock
        assert current.exists()
        imported = store.core_writer.call(
            lambda writer: writer.query("SELECT dk,state FROM dispatch")
        )
        assert len(imported) == 1
        assert imported[0][1] == "CREATED"
        archived = directory / "archive" / (PRIOR + ".merged.ejl")
        assert archived.is_file()
        prefix = original.split(b"\0", 1)[0]
        if torn:
            raw = list((directory / "archive").glob(PRIOR + ".raw-*.ejl"))
            assert len(raw) == 1
            assert raw[0].read_bytes() == original
            prefix = prefix[: prefix.rfind(b"\n") + 1]
        assert archived.read_bytes().startswith(prefix)
        assert not (directory / (PRIOR + ".ejl")).exists()
    finally:
        asyncio.run(built.close())
    reopened = server(inputs, monkeypatch)
    try:
        callback = reopened._owned_shutdown
        assert isinstance(callback, MethodType)
        owner = callback.__self__
        assert type(owner) is SafetyRuntime
        assert not owner.control.authority.live_authorized
        assert (
            store.core_writer.call(lambda writer: writer.query("SELECT dk,state FROM dispatch"))
            == imported
        )
    finally:
        asyncio.run(reopened.close())


@pytest.mark.parametrize(
    "fault", ["missing-lock", "missing-notes", "malformed", "unknown", "orphan", "replay"]
)
def test_unknown_history_keeps_public_health_and_refuses_safety_without_current_creation(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    _settings, _store, directory = inputs
    previous(inputs)
    if fault == "missing-lock":
        (directory / ".journal.lock").unlink()
    elif fault == "missing-notes":
        (directory / ".control-notes.head").unlink()
    elif fault == "malformed":
        path = directory / (PRIOR + ".ejl")
        raw = path.read_bytes()
        path.write_bytes(b"!" + raw[1:])
    elif fault == "unknown":
        (directory / "unrecognised").write_bytes(b"preserve")
    elif fault == "orphan":
        archive = directory / "archive"
        archive.mkdir(mode=0o700)
        (archive / "unreceipted").write_bytes(b"preserve")
    else:
        # Deliberate native corruption outside the product authorizer in this
        # fresh owned fixture only. Never bypass the production write guard.
        with closing(
            sqlite3.connect(_store.core_writer.settings.path, isolation_level=None)
        ) as connection:
            connection.execute("DROP TABLE audit_log")
    before = {p: p.read_bytes() for p in directory.rglob("*") if p.is_file()}
    built = server(inputs, monkeypatch)
    try:
        assert built._owned_shutdown is None
        assert built._health().preflight_state == "SAFETY_HELD"
        assert not (directory / (kernel_boot_id() + ".ejl")).exists()
        assert all(p.read_bytes() == raw for p, raw in before.items())
    finally:
        asyncio.run(built.close())


def test_missing_all_boot_history_is_not_fresh_initialisation(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    _settings, _store, directory = inputs
    previous(inputs)
    (directory / (PRIOR + ".ejl")).unlink()
    built = server(inputs, monkeypatch)
    try:
        assert built._health().preflight_state == "SAFETY_HELD"
        assert not (directory / (kernel_boot_id() + ".ejl")).exists()
    finally:
        asyncio.run(built.close())


def test_same_kernel_flock_survives_history_to_allocation_barrier(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trader.execution.ejournal import StateDirectory  # noqa: PLC0415
    from trader.sys.service.safety_boot import prepare_existing  # noqa: PLC0415

    settings, store, directory = inputs
    previous(inputs)
    entered, release = Event(), Event()
    original = EmergencyJournal._open_active

    def blocked(journal: EmergencyJournal) -> int:
        entered.set()
        assert release.wait(timeout_s())
        return original(journal)

    monkeypatch.setattr(EmergencyJournal, "_open_active", blocked)
    probe = (
        "import os,fcntl,sys; fd=os.open("
        + repr(str(directory / ".journal.lock"))
        + ",os.O_RDWR|os.O_NOFOLLOW);\ntry: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)"
        + "\nexcept BlockingIOError: sys.exit(0)\nelse: sys.exit(2)\nfinally: os.close(fd)"
    )
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(prepare_existing, settings, store, directory)
        try:
            assert entered.wait(timeout_s())
            competitor = subprocess.run(
                [sys.executable, "-I", "-c", probe], check=False, timeout=timeout_s()
            )
            assert competitor.returncode == 0
        finally:
            release.set()
            future.result(timeout_s())
    with closing(StateDirectory(directory, os.geteuid())) as native:
        descriptor = native.acquire(".journal.lock", existing_only=True)
        os.close(descriptor)


def test_native_custody_rejects_wrong_file_and_reuse(inputs: Inputs) -> None:
    from trader.execution.ejournal import JournalCustody, StateDirectory  # noqa: PLC0415

    _settings, _store, directory = inputs
    previous(inputs)
    with closing(StateDirectory(directory, os.geteuid())) as native:
        wrong = native.file(".spare-0.ejl", os.O_RDWR)
        try:
            with pytest.raises(SinkFailureError):
                JournalCustody.duplicate(native, wrong)
        finally:
            os.close(wrong)
    with closing(JournalCustody(directory, os.geteuid())) as custody:
        with pytest.raises(SinkFailureError, match="JOURNAL_CUSTODY_REFUSED"):
            custody.take(owner_uid=True)
        native, descriptor = custody.take(os.geteuid())
        try:
            with pytest.raises(SinkFailureError, match="JOURNAL_CUSTODY_CONSUMED"):
                custody.take(os.geteuid())
        finally:
            os.close(descriptor)
            native.close()


def test_crash_during_current_preallocation_keeps_partial_state_held(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, store, directory = inputs
    previous(inputs)
    store.close()  # Child owns a fresh real Store; never fork an active writer thread.
    current = directory / (kernel_boot_id() + ".ejl")
    code = (
        "import sys,os; sys.path.insert(0," + repr(str(PROJECT_ROOT / "src")) + ");\n"
        "from trader.config.settings import load_settings\n"
        "from trader.store import core_database_settings\n"
        "from trader.store.runtime import ExecutionStoreRuntime\n"
        "from trader.sys.service.safety_boot import prepare_existing\n"
        "from trader_domain.clock import ManualClock\n"
        "from pathlib import Path\n"
        "settings=load_settings(Path("
        + repr(str(directory.parent.parent / "bootstrap.toml"))
        + "))\n"
        "store=ExecutionStoreRuntime(ManualClock(1800000000000000000),journal_timeout_ms=500)\n"
        "store.open_writer(core_database_settings(settings.bootstrap.data_path()),wait_for_dead_holder=True)\n"
        "original=os.posix_fallocate\n"
        "def crash(fd,start,length):\n"
        "    if os.readlink('/proc/self/fd/'+str(fd))==" + repr(str(current)) + ": os._exit(79)\n"
        "    return original(fd,start,length)\n"
        "os.posix_fallocate=crash\n"
        "prepare_existing(settings,store,Path(" + repr(str(directory)) + "))\n"
    )
    child = subprocess.run([sys.executable, "-I", "-c", code], check=False, timeout=timeout_s())
    assert child.returncode == 79
    assert current.exists()
    assert current.stat().st_size == 0
    reopened = ExecutionStoreRuntime(ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=500)
    try:
        reopened.open_writer(
            core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        built = server((settings, reopened, directory), monkeypatch)
        try:
            assert built._owned_shutdown is None
            assert built._health().preflight_state == "SAFETY_HELD"
            assert current.stat().st_size == 0
        finally:
            asyncio.run(built.close())
    finally:
        reopened.close()


@pytest.mark.parametrize("contender", ["take", "close"])
def test_native_custody_one_use_is_serialized_across_real_syscalls(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch, contender: str
) -> None:
    from threading import Lock  # noqa: PLC0415

    from trader.execution.ejournal import JournalCustody, StateDirectory  # noqa: PLC0415

    _settings, _store, directory = inputs
    previous(inputs)
    custody = JournalCustody(directory, os.geteuid())
    watched, descriptor = custody._directory, custody._lock
    assert type(watched) is StateDirectory
    held = os.fstat(descriptor)
    entered, second_started, second_checked, release, native_closed = (
        Event(),
        Event(),
        Event(),
        Event(),
        Event(),
    )
    observations = Lock()
    checks = 0
    closes: list[tuple[int, int]] = []
    original_check, original_close = StateDirectory.file_check, os.close

    def checked(native: StateDirectory, name: str, fd: int) -> None:
        nonlocal checks
        original_check(native, name, fd)  # Always actual inode/owner/path checks.
        if native is watched and name == ".journal.lock" and fd == descriptor:
            with observations:
                checks += 1
                first = checks == 1
            if first:
                entered.set()
            else:
                second_checked.set()
            assert release.wait(timeout_s())

    def closed(fd: int) -> None:
        identity = None
        if fd == descriptor:
            info = os.fstat(fd)
            identity = info.st_dev, info.st_ino
        original_close(fd)  # Never fake a close or its return value.
        if identity is not None and identity == (held.st_dev, held.st_ino):
            with observations:
                closes.append(identity)
            native_closed.set()

    def attempt(action: str, started: Event | None = None) -> tuple[str, object]:
        if started is not None:
            started.set()
        try:
            if action == "take":
                return "taken", custody.take(os.geteuid())
            custody.close()
        except (OSError, SinkFailureError) as error:
            return "error", error
        else:
            return "closed", None

    monkeypatch.setattr(StateDirectory, "file_check", checked)
    monkeypatch.setattr(os, "close", closed)
    outcomes: list[tuple[str, object]] = []
    taken: list[tuple[StateDirectory, int]] = []
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(attempt, "take")
            pending = [first]
            try:
                assert entered.wait(timeout_s())
                pending.append(pool.submit(attempt, contender, second_started))
                assert second_started.wait(timeout_s())
                # Real bounded observation: old take/take reaches the second
                # actual file check; old take/close closes the actual retained FD.
                # Correct locking blocks those operations until first consumes.
                gate_observed = second_checked if contender == "take" else native_closed
                gate_observed.wait(timeout_s() / 2)
            finally:
                release.set()
                outcomes = [future.result(timeout_s()) for future in pending]
        for kind, value in outcomes:
            if kind == "taken":
                assert isinstance(value, tuple)
                assert len(value) == 2
                native, fd = value
                assert type(native) is StateDirectory
                assert type(fd) is int
                taken.append((native, fd))
        assert len(taken) == 1
        errors = [value for kind, value in outcomes if kind == "error"]
        if contender == "take":
            assert len(errors) == 1
            assert isinstance(errors[0], SinkFailureError)
            assert str(errors[0]) == "JOURNAL_CUSTODY_CONSUMED"
        else:
            assert errors == []
            assert [kind for kind, _value in outcomes].count("closed") == 1
        assert closes == []
        final_stat = os.fstat(taken[0][1])
        assert (final_stat.st_dev, final_stat.st_ino) == (held.st_dev, held.st_ino)
    finally:
        custody.close()
        # The old race can return the same actual owner twice. Cleanup deduplicates
        # that real ownership, never double-closes a reused numeric descriptor.
        seen: set[tuple[int, int]] = set()
        for native, fd in taken:
            identity = id(native), fd
            if identity not in seen:
                seen.add(identity)
                original_close(fd)
                native.close()
        watched.close()
