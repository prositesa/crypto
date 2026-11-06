"""Deferred E17 actual Store/server lifecycle DATA; no native peer/effect/target proof.

Retained full f194 tests remain preserved. Actual endpoint checks do not connect a
client; direct UID1002 API calls and the declared lifecycle server seam are DATA.
"""

import asyncio
import grp
import hashlib
import io
import json
import os
import sqlite3
import sys
import threading
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from types import FrameType, SimpleNamespace

import pytest

from tests.unit.execution.test_journal_model import make_record
from tests.unit.service.test_execution_store import configured
from tests.unit.service.test_server import FakePublicHub, health
from trader.admin.api.api import AdminApi
from trader.config.settings import Settings
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.service import admin_composition as composition
from trader.sys.service import app
from trader.sys.service.admin_reads import StoreAdminReads
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.safety_runtime import SafetyRuntime
from trader.sys.service.server import CoreServer, PublicMarketHub
from trader_domain.admin_wire import (
    AdminReply,
    LiveStopRequest,
    OrdersListRequest,
    ReadReply,
    RefusalCode,
    RefusedReply,
)
from trader_domain.clock import ManualClock
from trader_domain.health_wire import CoreHealth
from trader_domain.risk_intent import RiskBook

type DiagnosticTrace = Callable[[FrameType, str, object], DiagnosticTrace | None]


@pytest.fixture
def runtime(tmp_path: Path) -> Iterator[ExecutionStoreRuntime]:
    settings = configured(tmp_path)
    store = ExecutionStoreRuntime(ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=777)
    try:
        store.open_writer(
            core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        yield store
    finally:
        store.close()


def orders() -> OrdersListRequest:
    return OrdersListRequest(
        v=1, request_id="orders", verb="orders.list", book=RiskBook.LIVE, limit=1
    )


def sequence(store: ExecutionStoreRuntime) -> int:
    return store.core_writer.call(lambda writer: AuditLog(writer, store.clock).head().sequence)


def test_core_writer_getter_returns_only_the_same_open_native_owner(tmp_path: Path) -> None:
    settings = configured(tmp_path)
    store = ExecutionStoreRuntime(ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=777)
    try:
        with pytest.raises(WriterClosedError, match="NOT_OPEN"):
            _ = store.core_writer
        assert not (settings.bootstrap.data_path() / "core.db").exists()
        store.open_writer(
            core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        first = store.core_writer
        assert store.core_writer is first
        assert first.clock is store.clock
        assert first.settings.path.name == "core.db"
        before = sequence(store)
        assert store.core_writer is first
        assert sequence(store) == before
        first.close()
        with pytest.raises(WriterClosedError, match="WRITER_CLOSED"):
            _ = store.core_writer
    finally:
        store.close()
    with pytest.raises(WriterClosedError, match="NOT_OPEN"):
        _ = store.core_writer


def test_factory_is_deferred_and_actual_server_owns_endpoint_without_closing_store(
    tmp_path: Path,
) -> None:
    settings = configured(tmp_path)
    store = ExecutionStoreRuntime(ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=777)
    factory = composition.AdminServerFactory(store)
    path = Path(settings.bootstrap.paths.run_dir) / "a.sock"
    try:
        with pytest.raises(WriterClosedError, match="NOT_OPEN"):
            factory(
                FakePublicHub(),
                health,
                path=path,
                socket_gid=os.getgid(),
                allowed_uids=frozenset({0, 1002, 1003}),
            )
        assert not path.exists()
        assert not (settings.bootstrap.data_path() / "core.db").exists()
        store.open_writer(
            core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        owner = store.core_writer
        server = factory(
            FakePublicHub(),
            health,
            path=path,
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        assert type(server) is CoreServer

        async def case() -> None:
            await server.start()
            try:
                assert path.is_socket()
                assert store.core_writer is owner
            finally:
                await server.close()

        asyncio.run(case())
        assert not path.exists()
        assert store.core_writer is owner
    finally:
        store.close()


def test_composed_api_uses_real_rows_reads_and_audit_on_that_single_owner(
    runtime: ExecutionStoreRuntime,
) -> None:
    runtime.journal.reserve(make_record())
    api = composition.compose_admin(runtime)
    # Explicit structural DATA inspection, never a proof of a native authenticated peer.
    ports = api._ports
    assert type(ports.reads) is StoreAdminReads
    assert type(ports.audit) is StoreControlAudit
    before = sequence(runtime)
    reply = asyncio.run(api.handle(1002, orders()))
    assert isinstance(reply, ReadReply)
    assert dict(reply.rows[0])["client_id"] == str(make_record().client_id)
    assert sequence(runtime) == before
    row_id = ports.audit.append_first("limits.set", {"key": "test.DATA"}, "uid-1002")
    assert row_id == f"core.db:{before + 1}"
    assert sequence(runtime) == before + 1
    assert ports.desk is None
    assert ports.resumer is None
    assert ports.limits is None
    assert ports.recon is None
    assert ports.run_id is None


def test_production_ports_bind_same_unopened_runtime_to_deferred_factory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = configured(tmp_path)

    def group(name: str) -> SimpleNamespace:
        assert name == "coresock"
        return SimpleNamespace(gr_gid=os.getegid())

    monkeypatch.setattr(grp, "getgrnam", group)  # DATA group lookup, not UID proof.
    ports = app.production_ports(settings, app.KeyDescriptor(None), app.JsonLog(io.StringIO()))
    try:
        assert type(ports.server_factory) is composition.AdminServerFactory
        assert type(ports.store) is ExecutionStoreRuntime
        assert ports.store.journal_timeout_ms == 777
        with pytest.raises(WriterClosedError):
            _ = ports.store.core_writer
        ports.store.open_writer(
            core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        directory = tmp_path / "emergency-DATA"
        directory.mkdir(mode=0o700)
        monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", directory)
        SafetyRuntime.provision_fresh(settings, ports.store, directory).close()
        owner = ports.store.core_writer
        server = ports.server_factory(
            FakePublicHub(),
            health,
            path=tmp_path / "p.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        assert type(server) is CoreServer
        assert ports.store.core_writer is owner
        asyncio.run(server.close())
    finally:
        ports.store.close()
        ports.vault.close()


@pytest.mark.parametrize("phase", ["normal", "constructor", "start", "cancel"])
def test_real_service_lifetime_closes_composed_server_before_same_store_on_every_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    phase: str,
) -> None:
    settings = configured(tmp_path)
    events: list[str] = []
    from tests.unit.service.test_execution_store import actual_ports  # noqa: PLC0415

    ports = actual_ports(settings, events, io.StringIO())
    assert type(ports.store) is ExecutionStoreRuntime
    store = ports.store
    stop = asyncio.Event()
    replies: list[AdminReply] = []

    class DataServer:
        """Only the native endpoint is replaced; Store and AdminApi below remain actual."""

        def __init__(
            self,
            hub: PublicMarketHub,
            health_: Callable[[], CoreHealth],
            *,
            path: Path,
            socket_gid: int,
            allowed_uids: frozenset[int],
            admin: AdminApi,
        ) -> None:
            del hub, path, socket_gid
            assert allowed_uids <= {0, 1002, 1003}
            assert health_().service_state == "STARTING"
            self.owner = store.core_writer
            self.admin = admin
            events.append("admin.constructed-after-store")
            if phase == "constructor":
                raise OSError("synthetic constructor refusal")

        async def start(self) -> None:
            replies.append(await self.admin.handle(1002, orders()))
            events.append("admin.actual-read")
            if phase == "start":
                raise OSError("synthetic start refusal")
            if phase == "cancel":
                raise asyncio.CancelledError
            stop.set()

        async def close(self) -> None:
            assert store.core_writer is self.owner
            events.append("admin.close-before-store")

    monkeypatch.setattr(composition, "CoreServer", DataServer)
    ports = replace(ports, server_factory=composition.AdminServerFactory(store))
    if phase == "normal":
        assert asyncio.run(app.run_service(settings, ports, stop=stop)) == 0
    elif phase == "cancel":
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(app.run_service(settings, ports, stop=stop))
    else:
        with pytest.raises(OSError, match="synthetic"):
            asyncio.run(app.run_service(settings, ports, stop=stop))
    assert "admin.constructed-after-store" in events
    if phase != "constructor":
        assert isinstance(replies[0], ReadReply)
        assert "admin.close-before-store" in events
        assert events.index("admin.close-before-store") < events.index("transports.close")
    assert "vault.close" in events
    with pytest.raises(WriterClosedError):
        _ = store.core_writer
    reopened = ExecutionStoreRuntime(store.clock, journal_timeout_ms=777)
    try:
        reopened.open_writer(
            core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        assert reopened.core_writer.settings.path.name == "core.db"
    finally:
        reopened.close()


def test_uncomposed_live_stop_is_unavailable_before_audit(runtime: ExecutionStoreRuntime) -> None:
    before = sequence(runtime)
    reply = asyncio.run(
        composition.compose_admin(runtime).handle(
            1002, LiveStopRequest(v=1, request_id="stop", verb="live.stop")
        )
    )
    assert reply == RefusedReply(
        v=1, request_id="stop", verb="refused", code=RefusalCode.UNAVAILABLE
    )
    assert sequence(runtime) == before


def _safety_file_pins(directory: Path) -> dict[str, tuple[int, int, int, int, str]]:
    pins = {}
    for path in directory.iterdir():
        stat = path.stat()
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        pins[path.name] = (stat.st_dev, stat.st_ino, stat.st_mode, stat.st_size, digest)
    return pins


def _assert_sql_held_server(server: CoreServer, store: ExecutionStoreRuntime, path: Path) -> None:
    owner = store.core_writer
    assert server._health().preflight_state == "SAFETY_HELD"
    assert server._owned_shutdown is None
    assert server._before_shutdown is None
    api = server._admin
    assert type(api) is AdminApi
    reads = api._ports.reads
    assert type(reads) is StoreAdminReads
    assert reads._authority is None
    assert api._ports.desk is None
    assert api._ports.resumer is None
    assert not path.exists()
    audit_before = sequence(store)
    reply = asyncio.run(
        api.handle(1002, LiveStopRequest(v=1, request_id="sql-held", verb="live.stop"))
    )
    assert reply == RefusedReply(
        v=1, request_id="sql-held", verb="refused", code=RefusalCode.UNAVAILABLE
    )
    assert sequence(store) == audit_before
    assert store.core_writer is owner
    assert owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


@pytest.mark.parametrize("phase", ["prepare", "open"])
def test_real_sqlite_failure_in_safety_factory_keeps_held_health_without_healing_or_ipc(  # noqa: C901, PLR0915 -- Bounded passive diagnostic inside original fixture lifetime.
    phase: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = configured(tmp_path)
    store = ExecutionStoreRuntime(ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=777)
    directory = tmp_path / "safety-SQL-DATA"
    directory.mkdir(mode=0o700)
    monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", directory)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    server: CoreServer | None = None
    before: dict[str, tuple[int, int, int, int, str]] | None = None
    entered: list[str] = []

    def fail_sql(value: ExecutionStoreRuntime, root: Path) -> None:
        nonlocal before
        assert value is store
        assert root == directory
        before = _safety_file_pins(root)
        entered.append(phase)
        value.core_writer.call(lambda writer: writer.query("SELECT FROM held_factory_DATA"))
        raise AssertionError("native SQLite syntax failure did not occur")

    def prepare_failure(value: Settings, runtime: ExecutionStoreRuntime, root: Path) -> None:
        assert value is settings
        fail_sql(runtime, root)

    def open_failure(
        cls: type[SafetyRuntime],
        value: Settings,
        runtime: ExecutionStoreRuntime,
        root: Path,
    ) -> SafetyRuntime:
        assert cls is SafetyRuntime
        assert value is settings
        fail_sql(runtime, root)
        raise AssertionError("unreachable native SQL failure")

    path = tmp_path / "held-SQL.sock"
    try:
        SafetyRuntime.provision_fresh(settings, store, directory).close()
        if phase == "prepare":
            monkeypatch.setattr(composition, "prepare_existing", prepare_failure)
        else:
            monkeypatch.setattr(SafetyRuntime, "open_existing", classmethod(open_failure))
        owner = store.core_writer
        diagnostic_events: list[dict[str, object]] = []
        diagnostic_overflow = False

        def diagnostic_trace(frame: FrameType, event: str, argument: object) -> DiagnosticTrace:
            nonlocal diagnostic_overflow
            if event in {"call", "return", "exception"}:
                code = frame.f_code
                filename = code.co_filename.replace("\\", "/")
                allowed = (
                    "trader/sys/service/admin_composition.py",
                    "trader/sys/service/safety_boot.py",
                    "trader/store/runtime.py",
                )
                match = next((value for value in allowed if filename.endswith(value)), None)
                if match is not None and len(diagnostic_events) >= 32:
                    diagnostic_overflow = True
                elif match is not None:
                    entry: dict[str, object] = {
                        "file": match,
                        "function": code.co_qualname,
                        "line": frame.f_lineno,
                        "stage": event,
                        "thread": threading.get_ident(),
                    }
                    if event == "exception" and isinstance(argument, tuple) and len(argument) == 3:
                        error = argument[1]
                        if isinstance(error, BaseException):
                            cls = type(error)
                            module = type.__getattribute__(cls, "__module__")
                            class_name = type.__getattribute__(cls, "__name__")
                            safe = module in {"builtins", "sqlite3"} or module.startswith(
                                ("trader.", "trader_domain.")
                            )
                            entry["exception_class"] = (
                                module + "." + class_name if safe else "OTHER_EXCEPTION"
                            )
                            if isinstance(error, sqlite3.Error):
                                error_code = getattr(error, "sqlite_errorcode", None)
                                if type(error_code) is int:
                                    entry["sqlite_errorcode"] = error_code
                    diagnostic_events.append(entry)
            return diagnostic_trace

        previous_trace = sys.gettrace()
        if previous_trace is None:
            sys.settrace(diagnostic_trace)
        else:
            diagnostic_events.append({"capture": "DIAGNOSTIC_UNAVAILABLE_EXISTING_TRACE"})
        try:
            server = composition.AdminServerFactory(store, settings=settings)(
                FakePublicHub(),
                health,
                path=path,
                socket_gid=os.getgid(),
                allowed_uids=frozenset({0, 1002, 1003}),
            )
        finally:
            if previous_trace is None:
                sys.settrace(previous_trace)
            sys.stdout.write(
                "UNQUALIFIED-SQL-OPEN-STAGES "
                + json.dumps(
                    {
                        "events": diagnostic_events,
                        "overflow": diagnostic_overflow,
                        "completeness": "TRUNCATED_UNKNOWN"
                        if diagnostic_overflow
                        else "BOUNDED_OBSERVED",
                    },
                    sort_keys=True,
                )
                + "\n"
            )
            sys.stdout.flush()
        assert entered == [phase]
        assert before is not None
        assert _safety_file_pins(directory) == before
        assert store.core_writer is owner
        _assert_sql_held_server(server, store, path)
    finally:
        if server is not None:
            asyncio.run(server.close())
        store.close()
    assert not path.exists()
