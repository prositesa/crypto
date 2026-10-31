"""E17 real Store/deferred factory integration DATA, without native peer or effect authority.

CoreServer socket ownership is actual where started; direct uid arguments and
memory writer calls below are unit DATA, not SO_PEERCRED proof. The lifecycle
server seam is explicitly DATA; no market connection, vault unlock or LIVE grant.
"""

import asyncio
import grp
import io
import os
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from tests.unit.config.support import row
from tests.unit.execution.test_journal_model import make_record
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_execution_store import configured
from tests.unit.service.test_server import FakePublicHub, health
from trader.admin.api.api import AdminApi
from trader.config import build_settings
from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.service import admin_composition as composition
from trader.sys.service import app
from trader.sys.service.admin_reads import StoreAdminReads
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.server import CoreServer, PublicMarketHub
from trader_domain.admin_wire import (
    AdminReply,
    AdminRequest,
    EmergencyCancelEntriesRequest,
    EmergencyCloseOutRequest,
    EmergencyStopRequest,
    LimitsSetRequest,
    LiveStatusRequest,
    LiveStopRequest,
    OrdersListRequest,
    ReadReply,
    ReconResolveRequest,
    RefusalCode,
    RefusedReply,
    RiskResumeRequest,
    RiskStatusRequest,
    decode_reply,
)
from trader_domain.clock import ManualClock
from trader_domain.health_wire import CoreHealth
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import TripKind
from trader_domain.venues import VenueId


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


def unavailable(request_: AdminRequest) -> RefusedReply:
    return RefusedReply(
        v=1, request_id=request_.request_id, verb="refused", code=RefusalCode.UNAVAILABLE
    )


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


@pytest.mark.parametrize(
    "request_",
    [
        LiveStopRequest(v=1, request_id="s", verb="live.stop"),
        EmergencyStopRequest(v=1, request_id="s", verb="emergency.stop", confirmed=True),
        EmergencyCloseOutRequest(v=1, request_id="s", verb="emergency.close_all", confirmed=True),
        EmergencyCancelEntriesRequest(
            v=1, request_id="s", verb="emergency.cancel_entries", confirmed=True
        ),
        LimitsSetRequest(
            v=1,
            request_id="l",
            verb="limits.set",
            key="risk.reads_test",
            value="1",
            typed="risk.reads_test",
        ),
        RiskResumeRequest(
            v=1,
            request_id="r",
            verb="risk.resume",
            book=RiskBook.LIVE,
            trip_id="trip-DATA",
            trip=TripKind.DATA_OUTAGE,
            reason="actual source absent",
        ),
        ReconResolveRequest(
            v=1,
            request_id="r",
            verb="recon.resolve",
            book=RiskBook.LIVE,
            venue=VenueId.BINANCE,
            reason="actual source absent",
        ),
    ],
)
def test_absent_effects_are_unavailable_before_audit_or_any_run_id(
    runtime: ExecutionStoreRuntime,
    request_: AdminRequest,
) -> None:
    before = sequence(runtime)
    assert asyncio.run(composition.compose_admin(runtime).handle(1002, request_)) == unavailable(
        request_
    )
    assert sequence(runtime) == before


@pytest.mark.parametrize(
    "request_",
    [
        LimitsSetRequest(
            v=1,
            request_id="h",
            verb="limits.set",
            key="risk.limits.max_leverage",
            typed="risk.limits.max_leverage",
            value="1",
        ),
        RiskResumeRequest(
            v=1,
            request_id="h",
            verb="risk.resume",
            book=RiskBook.LIVE,
            trip_id="trip-HUMAN",
            trip=TripKind.USER_STOP,
            reason="human page required",
        ),
    ],
)
def test_peer_refusal_and_human_page_redirect_precede_missing_producers(
    runtime: ExecutionStoreRuntime,
    request_: AdminRequest,
) -> None:
    api = composition.compose_admin(runtime)
    before = sequence(runtime)
    assert asyncio.run(api.handle(1000, request_)) == RefusedReply(
        v=1,
        request_id=request_.request_id,
        verb="refused",
        code=RefusalCode.PEER_REFUSED,
    )
    assert asyncio.run(api.handle(1002, request_)) == RefusedReply(
        v=1,
        request_id=request_.request_id,
        verb="refused",
        code=RefusalCode.EDIT_ON_SAFE_BOX_PAGE,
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
    before = sequence(runtime)
    assert asyncio.run(composition.compose_admin(runtime).handle(0, request_)) == unavailable(
        request_
    )
    assert sequence(runtime) == before


class NeverDesk:
    """Negative DATA spy, never an effect-success producer."""

    async def stop_live(self, *, actor: str, deadline_ns: int) -> object:
        del actor, deadline_ns
        raise AssertionError("no reducing port may be invoked by this negative control")

    async def emergency_stop(self, run: object, *, deadline_ns: int) -> object:
        del run, deadline_ns
        raise AssertionError("missing run id must refuse before this call")

    async def close_out(self, run: object, *, deadline_ns: int) -> object:
        del run, deadline_ns
        raise AssertionError("missing run id must refuse before this call")

    async def cancel_entries(self, run: object, *, deadline_ns: int) -> object:
        del run, deadline_ns
        raise AssertionError("missing run id must refuse before this call")


def test_missing_run_id_cannot_dispatch_even_when_a_desk_port_is_present(
    runtime: ExecutionStoreRuntime,
) -> None:
    composed = composition.compose_admin(runtime)
    ports = composed._ports  # Failure-only DATA spy.
    api = AdminApi(replace(ports, desk=NeverDesk()))
    request_ = EmergencyStopRequest(v=1, request_id="s", verb="emergency.stop", confirmed=True)
    before = sequence(runtime)
    assert asyncio.run(api.handle(1002, request_)) == unavailable(request_)
    assert sequence(runtime) == before


class MemoryWriter:
    """Framing DATA only: this has no socket and supplies no native peer metadata."""

    def __init__(self) -> None:
        self.data = bytearray()

    def write(self, payload: bytes) -> None:
        self.data.extend(payload)

    async def drain(self) -> None:
        return None


def test_actual_server_admin_dispatch_encodes_real_read_reply_without_peer_mock(
    runtime: ExecutionStoreRuntime,
    tmp_path: Path,
) -> None:
    runtime.journal.reserve(make_record())
    server = composition.AdminServerFactory(runtime)(
        FakePublicHub(),
        health,
        path=tmp_path / "d.sock",
        socket_gid=os.getgid(),
        allowed_uids=frozenset({0, 1002, 1003}),
    )
    writer = MemoryWriter()

    async def case() -> None:
        try:
            # Direct call is DATA; UID authorization of the external stream is not claimed.
            await server._answer_admin(cast("asyncio.StreamWriter", writer), 1002, orders())
        finally:
            await server.close()

    asyncio.run(case())
    reply = decode_reply(bytes(writer.data))
    assert isinstance(reply, ReadReply)
    assert dict(reply.rows[0])["client_id"] == str(make_record().client_id)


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


def test_existing_shutdown_budget_cancels_stalled_server_close_then_releases_store(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.unit.service.test_execution_store import actual_ports  # noqa: PLC0415

    base = settings_at(tmp_path, shutdown_s=1)
    key = next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms")
    settings = build_settings(base.bootstrap, (row(key, "777"),))
    events: list[str] = []
    ports = actual_ports(settings, events, io.StringIO())
    assert type(ports.store) is ExecutionStoreRuntime
    store = ports.store
    stop = asyncio.Event()
    closing: list[bool] = []

    class StalledServer:
        """Endpoint lifecycle DATA; no kernel peer or native endpoint is substituted as proof."""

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
            del hub, health_, path, socket_gid, allowed_uids
            self.admin = admin

        async def start(self) -> None:
            reply = await self.admin.handle(1002, orders())
            assert isinstance(reply, ReadReply)
            stop.set()

        async def close(self) -> None:
            assert store.core_writer.settings.path.name == "core.db"
            closing.append(True)
            await asyncio.Event().wait()

    monkeypatch.setattr(composition, "CoreServer", StalledServer)
    ports = replace(ports, server_factory=composition.AdminServerFactory(store))
    with pytest.raises(TimeoutError):
        asyncio.run(app.run_service(settings, ports, stop=stop))
    assert closing == [True]
    assert "transports.close" in events
    assert "vault.close" in events
    with pytest.raises(WriterClosedError):
        _ = store.core_writer
