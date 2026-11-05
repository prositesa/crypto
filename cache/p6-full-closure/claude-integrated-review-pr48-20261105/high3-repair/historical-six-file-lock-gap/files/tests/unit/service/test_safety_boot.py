"""Real prior-boot files/SQLite and actual current kernel boot; no Root/entry grant."""

import asyncio
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from types import MethodType

import pytest

from tests.unit.execution.test_ejournal import safety_record
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_server import FakePublicHub, health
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
