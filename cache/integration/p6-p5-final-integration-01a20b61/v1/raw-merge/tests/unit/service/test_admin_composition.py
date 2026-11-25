"""Deferred E17 actual Store/server lifecycle DATA; no native peer/effect/target proof.

Retained full f194 tests remain preserved. Actual endpoint checks do not connect a
client; direct UID1002 API calls and the declared lifecycle server seam are DATA.
"""

import asyncio
import grp
import hashlib
import io
import os
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from threading import Event, Thread
from types import SimpleNamespace

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row
from tests.unit.execution.test_journal_model import make_record
from tests.unit.service.test_execution_store import configured
from tests.unit.service.test_server import FakePublicHub, health
from trader.admin.api.api import AdminApi, AdminApiError
from trader.config import build_settings
from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.config.settings import Settings
from trader.store import DatabaseSettings, SynchronousMode, core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.journal_db import DbJournal
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.service import admin_composition as composition
from trader.sys.service import app
from trader.sys.service.admin_reads import SchemaReads, StoreAdminReads
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.runtime_inputs import RuntimeInputsPendingError
from trader.sys.service.safety_boot import prepare_existing
from trader.sys.service.safety_runtime import SafetyRuntime
from trader.sys.service.server import CoreServer, PublicMarketHub
from trader_domain.admin_wire import (
    AdminReply,
    AdminRequest,
    LiveStatusRequest,
    LiveStopRequest,
    OrdersListRequest,
    ReadReply,
    RefusalCode,
    RefusedReply,
    ReleaseSchemasRequest,
    RiskStatusRequest,
)
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.exec_journal import SinkFailureError
from trader_domain.health_wire import CoreHealth
from trader_domain.risk_intent import RiskBook


@pytest.fixture
def runtime(tmp_path: Path) -> Iterator[ExecutionStoreRuntime]:
    settings = configured(tmp_path)
    store = ExecutionStoreRuntime(
        ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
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
    store = ExecutionStoreRuntime(
        ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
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
    store = ExecutionStoreRuntime(
        ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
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

        async def actual_lifetime() -> None:
            assert type(ports.server_factory) is composition.AdminServerFactory
            ports.server_factory.bind_lifetime(asyncio.Event())
            server = ports.server_factory(
                FakePublicHub(),
                health,
                path=tmp_path / "p.sock",
                socket_gid=os.getgid(),
                allowed_uids=frozenset({0, 1002, 1003}),
            )
            assert type(server) is CoreServer
            assert type(ports.store) is ExecutionStoreRuntime
            assert ports.store.core_writer is owner
            try:
                await server.close()
            finally:
                await ports.server_factory.reap()

        asyncio.run(actual_lifetime())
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
    reopened = ExecutionStoreRuntime(store.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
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


@pytest.mark.parametrize(
    "request_",
    [
        LiveStatusRequest(v=1, request_id="l", verb="live.status"),
        RiskStatusRequest(v=1, request_id="r", verb="risk.status"),
    ],
)
def test_composition_never_invents_authority_or_financial_state(
    runtime: ExecutionStoreRuntime,
    request_: AdminRequest,
) -> None:
    """Ported from PR83 f194f8482: without their actual owners both reads stay UNAVAILABLE."""
    before = sequence(runtime)
    reply = asyncio.run(composition.compose_admin(runtime).handle(0, request_))
    assert reply == RefusedReply(
        v=1, request_id=request_.request_id, verb="refused", code=RefusalCode.UNAVAILABLE
    )
    assert sequence(runtime) == before


def test_composed_native_publication_serves_risk_status_on_the_same_store(
    tmp_path: Path,
) -> None:
    from tests.unit.execution.test_reservations_handoff import handoff_rig  # noqa: PLC0415

    with handoff_rig(tmp_path) as rig:
        expected = rig.durable.repository.read(RiskBook.LIVE)
        assert expected is not None
        seen: list[str] = []
        api = composition.compose_admin(rig.runtime, publication=rig.durable, integrity=seen.append)
        before = sequence(rig.runtime)
        reply = asyncio.run(
            api.handle(1002, RiskStatusRequest(v=1, request_id="risk", verb="risk.status"))
        )
        assert isinstance(reply, ReadReply)
        assert [dict(row)["scope"] for row in reply.rows] == [
            state.scope.kind.value for state in expected.states
        ]
        assert sequence(rig.runtime) == before
        assert seen == []
        with pytest.raises(ValueError, match="ADMIN_NATIVE_RISK_OWNER_REQUIRED"):
            composition.compose_admin(rig.runtime, publication=object())  # type: ignore[arg-type]


def _safety_file_pins(directory: Path) -> dict[str, tuple[int, int, int, int, str]]:
    pins = {}
    for path in directory.rglob("*"):
        stat = path.stat()
        if path.is_dir():
            digest = "DIRECTORY"
        else:
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
        pins[path.relative_to(directory).as_posix()] = (
            stat.st_dev,
            stat.st_ino,
            stat.st_mode,
            stat.st_size,
            digest,
        )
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
def test_real_sqlite_failure_in_safety_factory_keeps_held_health_without_healing_or_ipc(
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
        server = composition.AdminServerFactory(store, settings=settings)(
            FakePublicHub(),
            health,
            path=path,
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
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


def native_admin_settings(directory: Path) -> Settings:
    base = configured(directory)
    key = next(k for k in PHASE_5_JOURNAL_KEYS if k.name == "exec.journal.db_timeout_ms")
    return build_settings(base.bootstrap, (row(key, str(FUNCTIONAL_JOURNAL_WAIT_MS)),))


def current_admin(lifetime: composition._AdminLifetime) -> AdminApi | None:
    """Read the actual mutable loop owner after an await, without stale type narrowing."""
    return lifetime._api


def current_safety_owner(lifetime: composition._AdminLifetime) -> SafetyRuntime | None:
    """Observe the same native resource after an await, without stale type narrowing."""
    return lifetime._safety_owner


@pytest.mark.parametrize("corrupt", [False, True])
def test_actual_native_metadata_snapshot_and_integrity_retirement(  # noqa: PLR0915 -- One genuine native owner/integrity/retirement schedule.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    corrupt: bool,
) -> None:
    """Real Store/Safety owners; direct UID API and public hub are declared DATA.

    No authenticated peer, live consent, installed slot or executable factory is
    proved here. Original order integrity failure must withdraw this same owner.
    """
    settings = native_admin_settings(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    directory = tmp_path / "native-emergency-DATA"
    directory.mkdir(mode=0o700)
    monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", directory)
    SafetyRuntime.provision_fresh(settings, store, directory).close()
    store.journal.reserve(make_record())
    owner = store.core_writer
    bootstrap = ProductionExecutionBootstrap(settings, store)
    factory = composition.AdminServerFactory(store, settings=settings, bootstrap=bootstrap)

    async def case() -> None:
        halted = asyncio.Event()
        factory.bind_lifetime(halted)
        server = factory(
            FakePublicHub(),
            health,
            path=tmp_path / "m.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        try:
            await asyncio.shield(lifetime._startup)
            snapshot = lifetime._safety
            assert type(snapshot) is composition._SafetySnapshot
            assert type(snapshot.owner) is SafetyRuntime
            assert lifetime._safety_owner is snapshot.owner
            assert await factory.require_execution_safety(bootstrap) is snapshot.owner
            assert snapshot.authority is await asyncio.to_thread(
                lambda: snapshot.owner.control.authority
            )
            assert lifetime._publication is None
            assert bootstrap.inputs is None
            assert bootstrap.metadata_publication() is None
            assert current_admin(lifetime) is snapshot.api
            assert snapshot.api._ports.desk is None
            assert snapshot.api._ports.limits is None
            assert snapshot.api._ports.recon is None
            assert snapshot.api._ports.resumer is None
            assert isinstance(await lifetime.handle(1002, orders()), ReadReply)
            assert not halted.is_set()
            if corrupt:
                await asyncio.to_thread(
                    owner.call,
                    lambda writer: writer.execute(
                        'UPDATE "order" SET cum_qty=9,revision=revision+1'
                    ),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                reply = await lifetime.handle(1002, orders())
                assert isinstance(reply, RefusedReply)
                assert reply.code is RefusalCode.UNAVAILABLE
                assert halted.is_set()
                assert bootstrap.closed_now()
                assert current_admin(lifetime) is None
                assert lifetime._integrity_failed
            else:
                reply = await lifetime.handle(
                    1002, LiveStatusRequest(v=1, request_id="actual-status", verb="live.status")
                )
                assert isinstance(reply, ReadReply)
                assert dict(reply.rows[0]) == {
                    "live_authorized": False,
                    "stop_live_this_process": False,
                    "emergency_this_process": False,
                }
                assert not bootstrap.closed_now()
            await factory.reap()
            assert all(job.physical_reaped for job in lifetime._jobs)
            assert snapshot.authority.status_nowait() == (False, False, False)
            assert not owner.closed
            assert isinstance(await lifetime.handle(1002, orders()), RefusedReply)
        finally:
            await server.close()
            await factory.reap()
            await bootstrap.reap()

    try:
        asyncio.run(case())
    finally:
        store.close()


def test_native_metadata_pending_close_retains_same_job_and_store_until_reaped(  # noqa: PLR0915 -- One held native writer/caller cancellation/physical reap schedule.
    tmp_path: Path,
) -> None:
    """Actual writer hold; cancellation only ends the observer, not borrowed work."""
    settings = native_admin_settings(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    owner = store.core_writer
    entered, release = Event(), Event()
    errors: list[BaseException] = []
    wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1000

    def hold_writer() -> None:
        try:

            def hold(_writer: object) -> None:
                entered.set()
                assert release.wait(wait_s)

            owner.call(hold, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        except BaseException as error:  # noqa: BLE001 -- Preserve real DATA worker failure for the main test.
            errors.append(error)

    holder = Thread(target=hold_writer)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    factory = composition.AdminServerFactory(store, settings=settings, bootstrap=bootstrap)

    async def case() -> None:
        holder.start()
        assert await asyncio.to_thread(entered.wait, wait_s)
        factory.bind_lifetime(asyncio.Event())
        server = factory(
            FakePublicHub(),
            health,
            path=tmp_path / "pending.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        try:
            for _ in range(32):
                await asyncio.sleep(  # guard-ok: 32 turns; worker held
                    0
                )
            assert len(lifetime._jobs) == 1
            assert lifetime._jobs[0].pending
            assert isinstance(await lifetime.handle(1002, orders()), RefusedReply)
            assert not owner.closed
            close = asyncio.create_task(factory.reap())
            for _ in range(32):
                await asyncio.sleep(  # guard-ok: 32 turns; worker held
                    0
                )
            assert not close.done()
            close.cancel()
            with pytest.raises(asyncio.CancelledError):
                await close
            assert not owner.closed
            assert not all(job.physical_reaped for job in lifetime._jobs)
            release.set()
            await factory.reap()
            assert len(lifetime._jobs) == 1
            assert all(job.physical_reaped for job in lifetime._jobs)
            assert current_admin(lifetime) is None
            assert lifetime._safety is None
            assert not owner.closed
        finally:
            release.set()
            await server.close()
            await factory.reap()
            await bootstrap.reap()
            await asyncio.to_thread(holder.join, wait_s)

    try:
        asyncio.run(case())
        assert not holder.is_alive()
        assert not errors
    finally:
        release.set()
        if holder.ident is not None:
            holder.join(wait_s)
        store.close()


@pytest.mark.parametrize(
    "condition", ["absent", "corrupt_head", "partial", "symlink", "wrong_mode", "foreign_parent"]
)
def test_native_safety_absence_is_distinct_from_existing_integrity_failure(  # noqa: PLR0915 -- One real custody/classification/retirement schedule.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    condition: str,
) -> None:
    settings = native_admin_settings(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    directory = settings.bootstrap.data_path() / "emergency"
    if condition == "foreign_parent":
        from uuid import uuid4  # noqa: PLC0415 -- Native root-owned parent metadata only, no payload is opened.

        directory = Path("/tmp") / ("si5-safety-foreign-" + uuid4().hex)  # noqa: S108 -- Fixed native foreign-parent negative; no file is created.
        assert directory.parent.lstat().st_uid != os.geteuid()
    monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", directory)
    if condition not in {"absent", "symlink", "foreign_parent"}:
        directory.mkdir(mode=0o700)
        SafetyRuntime.provision_fresh(settings, store, directory).close()
        if condition == "corrupt_head":
            from trader.sys.service.control_fallback_files import HEAD  # noqa: PLC0415 -- Exact public test artifact name.

            (directory / HEAD).write_bytes(b"corrupt-DATA")
        elif condition == "partial":
            from trader.sys.service.control_fallback_files import HEAD  # noqa: PLC0415 -- Exact public test artifact name.

            (directory / HEAD).unlink()
        else:
            directory.chmod(0o755)
    elif condition == "symlink":
        target = settings.bootstrap.data_path() / "foreign-DATA"
        target.mkdir(mode=0o700)
        directory.symlink_to(target, target_is_directory=True)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    factory = composition.AdminServerFactory(store, settings=settings, bootstrap=bootstrap)

    async def case() -> None:
        halted = asyncio.Event()
        factory.bind_lifetime(halted)
        server = factory(
            FakePublicHub(),
            health,
            path=tmp_path / "classified.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        try:
            if condition == "absent":
                await asyncio.shield(lifetime._startup)
                assert not directory.exists()
                assert lifetime._safety is None
                assert lifetime._safety_owner is None
                assert not halted.is_set()
                assert not bootstrap.closed_now()
                assert isinstance(await lifetime.handle(1002, orders()), ReadReply)
                with pytest.raises(
                    RuntimeInputsPendingError, match="NATIVE_SAFETY_OWNER_UNAVAILABLE"
                ):
                    await factory.require_execution_safety(bootstrap)
                await factory.reap()
            else:
                with pytest.raises((SinkFailureError, OSError, ValueError)):
                    await asyncio.shield(lifetime._startup)
                await asyncio.sleep(0)
                assert halted.is_set()
                assert bootstrap.closed_now()
                assert current_admin(lifetime) is None
                assert lifetime._safety_owner is None
                with pytest.raises((SinkFailureError, OSError, ValueError)):
                    await factory.require_execution_safety(bootstrap)
                with pytest.raises(BaseExceptionGroup):
                    await factory.reap()
            assert all(job.physical_reaped for job in lifetime._jobs)
        finally:
            await server.close()
            if condition == "absent":
                await factory.reap()
            else:
                with pytest.raises(BaseExceptionGroup):
                    await factory.reap()
            await bootstrap.reap()

    try:
        asyncio.run(case())
    finally:
        store.close()


def test_pending_native_safety_keeps_public_reads_and_retains_one_open_on_cancel(  # noqa: PLR0915 -- Same actual native open, public read and cancellation/reap lifetime.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = native_admin_settings(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    directory = settings.bootstrap.data_path() / "emergency"
    directory.mkdir(mode=0o700)
    monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", directory)
    SafetyRuntime.provision_fresh(settings, store, directory).close()
    entered, release = Event(), Event()
    wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    original = prepare_existing
    calls = 0

    def held_prepare(settings: Settings, runtime: ExecutionStoreRuntime, path: Path) -> None:
        nonlocal calls
        calls += 1
        entered.set()
        assert release.wait(wait_s)
        original(settings, runtime, path)

    monkeypatch.setattr(composition, "prepare_existing", held_prepare)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    factory = composition.AdminServerFactory(store, settings=settings, bootstrap=bootstrap)

    async def case() -> None:
        halted = asyncio.Event()
        factory.bind_lifetime(halted)
        server = factory(
            FakePublicHub(),
            health,
            path=tmp_path / "pending-safety.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        try:
            assert await asyncio.to_thread(entered.wait, wait_s)
            assert calls == 1
            assert len(lifetime._jobs) == 2
            assert lifetime._jobs[-1].pending
            assert lifetime._safety_owner is None
            assert isinstance(await lifetime.handle(1002, orders()), ReadReply)
            observer = asyncio.create_task(factory.require_execution_safety(bootstrap))
            for _ in range(32):
                await asyncio.sleep(  # guard-ok: 32 turns; worker held
                    0
                )
            assert not observer.done()
            observer.cancel()
            with pytest.raises(asyncio.CancelledError):
                await observer
            assert lifetime._jobs[-1].pending
            assert calls == 1
            close = asyncio.create_task(factory.reap())
            for _ in range(32):
                await asyncio.sleep(  # guard-ok: 32 turns; worker held
                    0
                )
            assert not close.done()
            assert not all(job.physical_reaped for job in lifetime._jobs)
            release.set()
            await close
            assert calls == 1
            assert current_admin(lifetime) is None
            closed_owner = current_safety_owner(lifetime)
            assert closed_owner is not None
            assert closed_owner._closed
            assert all(job.physical_reaped for job in lifetime._jobs)
            with pytest.raises(RuntimeError, match="ADMIN_SAFETY_LIFETIME_REVOKED"):
                await factory.require_execution_safety(bootstrap)
        finally:
            release.set()
            await server.close()
            await factory.reap()
            await bootstrap.reap()

    try:
        asyncio.run(case())
    finally:
        release.set()
        store.close()


def test_post_open_held_parent_close_fault_retains_actual_safety_owner_for_retirement(  # noqa: PLR0915 -- Native open succeeds before the metadata-FD cleanup fault.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = native_admin_settings(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    directory = settings.bootstrap.data_path() / "emergency"
    directory.mkdir(mode=0o700)
    monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", directory)
    SafetyRuntime.provision_fresh(settings, store, directory).close()
    from trader.execution.ejournal import StateDirectory  # noqa: PLC0415 -- Exact existing FD owner; no fake Safety.

    original_close = StateDirectory.close
    closed_parent: list[StateDirectory] = []

    def failed_parent_close(native: StateDirectory) -> None:
        original_close(native)
        if native.path == directory.parent:
            closed_parent.append(native)
            raise RuntimeError("test parent close failure after actual close")

    monkeypatch.setattr(StateDirectory, "close", failed_parent_close)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    factory = composition.AdminServerFactory(store, settings=settings, bootstrap=bootstrap)

    async def case() -> None:
        halted = asyncio.Event()
        factory.bind_lifetime(halted)
        server = factory(
            FakePublicHub(),
            health,
            path=tmp_path / "close-fault.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        try:
            with pytest.raises(RuntimeError, match="test parent close failure"):
                await asyncio.shield(lifetime._startup)
            await asyncio.sleep(0)
            assert halted.is_set()
            assert bootstrap.closed_now()
            owner = current_safety_owner(lifetime)
            assert type(owner) is SafetyRuntime
            assert not owner._closed
            assert current_admin(lifetime) is None
            assert lifetime._safety is None
            with pytest.raises(BaseExceptionGroup):
                await factory.reap()
            retired_owner = current_safety_owner(lifetime)
            assert retired_owner is not None
            assert retired_owner is owner
            assert retired_owner._closed
            assert len(closed_parent) == 1
            assert all(job.physical_reaped for job in lifetime._jobs)
        finally:
            await server.close()
            with pytest.raises(BaseExceptionGroup):
                await factory.reap()
            await bootstrap.reap()

    try:
        asyncio.run(case())
    finally:
        store.close()


def _open_release_market(store: ExecutionStoreRuntime) -> None:
    """Explicit fixture startup only; neither composition nor a read provisions a database."""
    data_dir = store.core_writer.settings.path.parent
    store.open_market_schema(
        DatabaseSettings(
            path=data_dir / "market.db",
            synchronous=SynchronousMode.NORMAL,
            busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ),
        wait_for_dead_holder=True,
    )


def _release_command() -> ReleaseSchemasRequest:
    return ReleaseSchemasRequest(v=1, request_id="composed-schemas", verb="release.schemas")


def test_release_schema_composition_without_explicit_source_is_unavailable(
    runtime: ExecutionStoreRuntime,
) -> None:
    _open_release_market(runtime)
    before = sequence(runtime)
    api = composition.compose_admin(runtime)

    async def scenario() -> None:
        reply = await api.handle(0, _release_command())
        assert reply == RefusedReply(
            v=1,
            request_id="composed-schemas",
            verb="refused",
            code=RefusalCode.UNAVAILABLE,
        )
        assert isinstance(await api.handle(1002, orders()), ReadReply)

    asyncio.run(scenario())
    assert sequence(runtime) == before


def test_release_schema_composition_exposes_only_same_actual_runtime_metadata_to_root(
    runtime: ExecutionStoreRuntime,
) -> None:
    """Direct UID calls are policy DATA, not authenticated native Root/Core proof."""
    _open_release_market(runtime)
    before = sequence(runtime)

    async def scenario() -> None:
        source = SchemaReads(runtime)
        try:
            api = await asyncio.to_thread(composition.compose_admin, runtime, schemas=source)
            first = await api.handle(0, _release_command())
            assert type(first) is ReadReply
            assert tuple(dict(row)["database_name"] for row in first.rows) == (
                "core.db",
                "market.db",
            )
            for uid in (1002, 1003):
                denied = await api.handle(uid, _release_command())
                assert type(denied) is RefusedReply
                assert denied.code is RefusalCode.PEER_REFUSED
            again = await api.handle(0, _release_command())
            assert type(again) is ReadReply
            assert again.rows == first.rows
            assert api._ports.desk is None
            assert api._ports.limits is None
            assert api._ports.resumer is None
            assert api._ports.recon is None
            assert api._ports.run_id is None
        finally:
            await source.reap()

    asyncio.run(scenario())
    assert sequence(runtime) == before


def test_release_schema_composition_rejects_another_real_runtime_source(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    _open_release_market(runtime)
    other_settings = configured(tmp_path / "other-real-runtime")
    other = ExecutionStoreRuntime(
        ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        other.open_writer(
            core_database_settings(other_settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        _open_release_market(other)
        before = sequence(runtime), sequence(other)

        async def scenario() -> None:
            source, foreign = SchemaReads(runtime), SchemaReads(other)
            try:
                api = await asyncio.to_thread(composition.compose_admin, runtime, schemas=source)
                assert isinstance(await api.handle(0, _release_command()), ReadReply)
                assert await foreign.read() is not None
                with pytest.raises(AdminApiError, match=r"^ADMIN_SCHEMA_RUNTIME_REQUIRED$"):
                    await asyncio.to_thread(composition.compose_admin, runtime, schemas=foreign)
                assert isinstance(await api.handle(0, _release_command()), ReadReply)
                assert await foreign.read() is not None
            finally:
                await source.reap()
                await foreign.reap()

        asyncio.run(scenario())
        assert (sequence(runtime), sequence(other)) == before
    finally:
        other.close()


def test_native_factory_owns_one_schema_source_and_reaps_before_store_disposal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Genuine factory/Store DATA; no installed schema, authority or native UID proof."""
    settings = native_admin_settings(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    _open_release_market(store)
    owner = store.core_writer
    monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", tmp_path / "absent-schema-safety")
    bootstrap = ProductionExecutionBootstrap(settings, store)
    factory = composition.AdminServerFactory(store, settings=settings, bootstrap=bootstrap)

    async def scenario() -> None:
        factory.bind_lifetime(asyncio.Event())
        server = factory(
            FakePublicHub(),
            health,
            path=tmp_path / "schema-native.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        try:
            await asyncio.shield(lifetime._startup)
            api = current_admin(lifetime)
            assert type(api) is AdminApi
            source = lifetime._schemas
            assert type(source) is SchemaReads
            reads = api._ports.reads
            assert type(reads) is StoreAdminReads
            assert reads._schemas is source
            reply = await lifetime.handle(0, _release_command())
            assert type(reply) is ReadReply
            assert tuple(dict(value)["database_name"] for value in reply.rows) == (
                "core.db",
                "market.db",
            )
            await factory.reap()
            assert source._closed
            assert source._job is None
            assert source._core_task is None
            assert not owner.closed
            assert isinstance(await lifetime.handle(0, _release_command()), RefusedReply)
        finally:
            await server.close()
            await factory.reap()
            await bootstrap.reap()

    try:
        asyncio.run(scenario())
    finally:
        store.close()


<<<<<<< dae78cd9de2721fbb19f8254dccdc2fd3ca72bf2
def test_schema_metadata_keeps_financial_integrity_at_the_actual_order_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Schema metadata stays readable; the actual order read detects financial corruption."""
=======
def test_release_schema_audit_failure_withdraws_the_actual_native_admin_lifetime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real integrity observer withdraws this lifetime; direct UID input is policy DATA."""
>>>>>>> a8363197b0413a85308f29fd3a2d3c550752affa
    settings = native_admin_settings(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    _open_release_market(store)
    owner = store.core_writer
    DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve(make_record())
    monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", tmp_path / "absent-tamper-safety")
    bootstrap = ProductionExecutionBootstrap(settings, store)
    factory = composition.AdminServerFactory(store, settings=settings, bootstrap=bootstrap)

    async def scenario() -> None:
        halted = asyncio.Event()
        factory.bind_lifetime(halted)
        server = factory(
            FakePublicHub(),
            health,
            path=tmp_path / "tamper-native.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        try:
            await asyncio.shield(lifetime._startup)
            assert type(await lifetime.handle(0, _release_command())) is ReadReply
            await asyncio.to_thread(
                owner.call,
                lambda writer: writer.execute('UPDATE "order" SET cum_qty=9,revision=revision+1'),
            )
<<<<<<< dae78cd9de2721fbb19f8254dccdc2fd3ca72bf2
            # Release metadata stays readable; it does not claim the financial rows are valid.
            assert type(await lifetime.handle(0, _release_command())) is ReadReply
            assert (lifetime._integrity_failed, lifetime._withdrawn, halted.is_set()) == (
                False,
                False,
                False,
            )
            # The actual order read joins the materialized row to its verified financial audit.
            reply = await lifetime.handle(1002, orders())
=======
            reply = await lifetime.handle(0, _release_command())
>>>>>>> a8363197b0413a85308f29fd3a2d3c550752affa
            assert type(reply) is RefusedReply
            assert reply.code is RefusalCode.UNAVAILABLE
            assert lifetime._integrity_failed
            assert lifetime._withdrawn
            assert lifetime._api is None
            assert halted.is_set()
            await factory.reap()
            assert lifetime._schemas._closed
            assert not owner.closed
        finally:
            await server.close()
            await factory.reap()
            await bootstrap.reap()

    try:
        asyncio.run(scenario())
    finally:
        store.close()
