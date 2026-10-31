"""E17 real core.db read integration DATA; no native peers, venue or factory acceptance.

The existing E4 fixture opens the actual Store/single writer on the test volume.
Admin control ports in the API-only test are DATA and are never invoked.
"""

import asyncio
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from threading import Event

import pytest

from tests.unit.control.support import authority
from tests.unit.execution.test_journal_model import make_record
from tests.unit.recon.test_compare import fill
from tests.unit.service.test_admin_api import Ports
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 - fixture registration
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 - fixture registration
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - fixture registration
from tests.unit.store.support import timeout_s
from trader.admin.api.api import AdminApi, AdminPorts, ReadResult
from trader.risk.inputs import ceiling_bound_limit_keys
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.journal_db import DbJournal
from trader.store.migrate import paper_database_settings
from trader.store.repos.admin import AdminReadError, AdminReadRepository
from trader.store.repos.portfolio import PortfolioRepository
from trader.store.writer_thread import WriterThread
from trader.sys.control.authority import VoidReason
from trader.sys.service.admin_reads import StoreAdminReads
from trader_domain.admin_wire import (
    AccountSnapshotRequest,
    AccountSubscribeRequest,
    AdminRequest,
    FillsListRequest,
    JournalTailRequest,
    LiveStatusRequest,
    OrdersListRequest,
    ProtectionStatusRequest,
    ReadReply,
    ReconReportRequest,
    RefusalCode,
    RefusedReply,
    RiskStatusRequest,
    SafeboxStatusRequest,
    decode_reply,
    encode_reply,
)
from trader_domain.clock import ManualClock
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import RiskState
from trader_domain.venues import VenueId


def orders(limit: int = 5, book: RiskBook = RiskBook.LIVE) -> OrdersListRequest:
    return OrdersListRequest(v=1, request_id="orders-1", verb="orders.list", book=book, limit=limit)


def fills(limit: int = 5, book: RiskBook = RiskBook.LIVE) -> FillsListRequest:
    return FillsListRequest(v=1, request_id="fills-1", verb="fills.list", book=book, limit=limit)


def read(adapter: StoreAdminReads, request_: AdminRequest) -> ReadResult | None:
    return asyncio.run(adapter.read(request_))


def changes(owner: WriterThread) -> tuple[object, ...]:
    return owner.call(
        lambda writer: (
            writer.query("SELECT total_changes()"),
            AuditLog(writer, owner.clock).head(),
            writer.query("SELECT COUNT(*) FROM event_outbox"),
        )
    )


def test_orders_are_verified_bounded_stably_ordered_and_never_write(owner: WriterThread) -> None:
    journal = DbJournal(owner, timeout_ms=500)
    records = [make_record(seed) for seed in (0, 2, 1)]
    for record in records:
        journal.reserve(record)
    before = changes(owner)
    result = read(StoreAdminReads(owner, timeout_ms=500), orders(2))
    assert result is not None
    assert result.as_of_utc_ns == owner.clock.now_utc_ns()
    assert [dict(row)["client_id"] for row in result.rows] == [
        str(records[1].client_id),
        str(records[2].client_id),
    ]
    first = dict(result.rows[0])
    assert (first["qty"], first["cum_qty"], first["state"], first["reduce_only"]) == (
        "1",
        "0",
        "CREATED",
        False,
    )
    assert set(first) == {
        "client_id",
        "book",
        "venue_id",
        "venue",
        "symbol",
        "order_id",
        "kind",
        "side",
        "state",
        "qty",
        "price",
        "cum_qty",
        "reduce_only",
        "revision",
        "ts_utc_ns",
    }
    assert changes(owner) == before


def test_fills_order_by_exchange_event_then_full_identity_and_keep_exact_money(
    owner: WriterThread,
) -> None:
    portfolio = PortfolioRepository(owner)
    portfolio.fill(fill(trade_id="f-old", event_time_ms=1000))
    portfolio.fill(fill(trade_id="f-a", event_time_ms=2000, price=Decimal("100.125")))
    portfolio.fill(fill(trade_id="f-z", event_time_ms=2000, commission=Decimal("0.0001")))
    before = changes(owner)
    result = read(StoreAdminReads(owner, timeout_ms=500), fills(2))
    assert result is not None
    assert [dict(row)["trade_id"] for row in result.rows] == ["f-z", "f-a"]
    assert dict(result.rows[0])["commission"] == "0.0001"
    assert dict(result.rows[1])["price"] == "100.125"
    assert dict(result.rows[0])["ownership"] == "OWN"
    assert changes(owner) == before


@pytest.mark.parametrize("book", [RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER])
def test_other_book_selection_cannot_expose_live_or_claim_paper_db_rows(
    owner: WriterThread,
    book: RiskBook,
) -> None:
    DbJournal(owner, timeout_ms=500).reserve(make_record())
    PortfolioRepository(owner).fill(fill())
    adapter = StoreAdminReads(owner, timeout_ms=500)
    selected_orders = read(adapter, orders(book=book))
    selected_fills = read(adapter, fills(book=book))
    assert selected_orders is None
    assert selected_fills is None
    live = read(adapter, orders())
    assert live is not None
    assert live.rows


def test_journal_tail_is_sequence_bounded_and_never_exports_private_payload(
    owner: WriterThread,
) -> None:
    def append(action: str) -> None:
        owner.call(
            lambda writer: AuditLog(writer, owner.clock).append(
                action,
                {"private": "PRIVATE-DATA-NOT-EXPORTED"},
                AuditContext("HUMAN", "test.admin", RiskBook.LIVE),
            )
        )

    for action in ("FIRST", "SECOND", "THIRD"):
        append(action)
    before = changes(owner)
    result = read(
        StoreAdminReads(owner, timeout_ms=500),
        JournalTailRequest(
            v=1,
            request_id="journal-1",
            verb="journal.tail",
            limit=2,
        ),
    )
    assert result is not None
    assert [dict(row)["action"] for row in result.rows] == ["THIRD", "SECOND"]
    assert [dict(row)["sequence"] for row in result.rows] == [3, 2]
    assert all(
        set(dict(row))
        == {
            "sequence",
            "book",
            "ts_utc_ns",
            "component",
            "action",
            "row_hash",
        }
        for row in result.rows
    )
    assert "PRIVATE-DATA-NOT-EXPORTED" not in repr(result)
    assert changes(owner) == before


@pytest.mark.parametrize("kind", ["orders", "fills", "journal"])
def test_closed_writer_returns_unavailable_without_raw_error(
    owner: WriterThread, kind: str
) -> None:
    adapter = StoreAdminReads(owner, timeout_ms=500)
    owner.close()
    requests: dict[str, AdminRequest] = {
        "orders": orders(),
        "fills": fills(),
        "journal": JournalTailRequest(v=1, request_id="j", verb="journal.tail", limit=1),
    }
    assert read(adapter, requests[kind]) is None


@pytest.mark.parametrize("value", [True, 0, -1, 501, "1"])
def test_unsafe_request_limit_is_revalidated_not_used_as_sql(
    owner: WriterThread,
    value: object,
) -> None:
    malformed = orders().model_copy(update={"limit": value})
    before = changes(owner)
    assert read(StoreAdminReads(owner, timeout_ms=500), malformed) is None
    assert changes(owner) == before


@pytest.mark.parametrize("value", [True, 0, 501])
def test_repository_itself_refuses_invalid_native_bounds(owner: WriterThread, value: int) -> None:
    with pytest.raises(AdminReadError, match="LIMIT_REFUSED"):
        asyncio.run(AdminReadRepository(owner).orders(RiskBook.LIVE, value))


def test_wrong_database_owner_is_refused_not_silently_queried(
    tmp_path: Path,
    clock: ManualClock,
) -> None:
    path = tmp_path / "paper"
    path.mkdir()
    paper = WriterThread(paper_database_settings(path, busy_timeout_ms=500), clock)
    try:
        with pytest.raises(AdminReadError, match="CORE_OWNER_REQUIRED"):
            StoreAdminReads(paper, timeout_ms=500)
    finally:
        paper.close()


@pytest.mark.parametrize("kind", ["orders", "fills"])
def test_actual_materialized_tamper_is_not_exposed_as_verified_rows(
    owner: WriterThread,
    kind: str,
) -> None:
    DbJournal(owner, timeout_ms=500).reserve(make_record())
    PortfolioRepository(owner).fill(fill())
    if kind == "orders":
        owner.call(
            lambda writer: writer.execute(
                'UPDATE "order" SET cum_qty=?,revision=revision+1', ("9",)
            )
        )
        request_: AdminRequest = orders()
    else:
        # Corruption DATA: deliberately remove the native append-only trigger first.
        owner.call(lambda writer: writer.execute("DROP TRIGGER fill_no_update"))
        owner.call(lambda writer: writer.execute("UPDATE fill SET price=?", ("9",)))
        request_ = fills()
    before = changes(owner)
    assert read(StoreAdminReads(owner, timeout_ms=500), request_) is None
    assert changes(owner) == before


def test_unsafe_journal_metadata_is_refused_without_exporting_raw_text(owner: WriterThread) -> None:
    owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "RAW ERROR\nprivate",
            {},
            AuditContext("SYSTEM", "test.admin"),
        )
    )
    assert (
        read(
            StoreAdminReads(owner, timeout_ms=500),
            JournalTailRequest(
                v=1,
                request_id="j",
                verb="journal.tail",
                limit=1,
            ),
        )
        is None
    )


def test_live_status_observes_actual_authority_without_grant_or_store_write(
    owner: WriterThread,
) -> None:
    state = authority()
    adapter = StoreAdminReads(owner, timeout_ms=500, authority=state)
    request_ = LiveStatusRequest(v=1, request_id="live-1", verb="live.status")
    before = changes(owner)
    result = read(adapter, request_)
    assert result is not None
    assert dict(result.rows[0]) == {
        "live_authorized": False,
        "stop_live": False,
        "emergency": False,
    }
    state.void(VoidReason.STOP_LIVE, actor="HUMAN")
    stopped = read(adapter, request_)
    assert stopped is not None
    assert dict(stopped.rows[0]) == {
        "live_authorized": False,
        "stop_live": True,
        "emergency": False,
    }
    assert changes(owner) == before
    assert read(StoreAdminReads(owner, timeout_ms=500), request_) is None


class ActualStates:
    """Typed state DATA; never inferred from Store or a default health flag."""

    def __init__(self, states: tuple[RiskState, ...] | None) -> None:
        self.current = states

    def states(self) -> tuple[RiskState, ...] | None:
        return self.current


def test_risk_status_requires_actual_typed_source_and_preserves_unrestored_facts(
    owner: WriterThread,
) -> None:
    request_ = RiskStatusRequest(v=1, request_id="risk-1", verb="risk.status")
    assert read(StoreAdminReads(owner, timeout_ms=500), request_) is None
    native = RiskState.start(
        book=RiskBook.LIVE,
        scope=RiskScope.aggregate(),
        equity=Decimal(100),
        durable=True,
        now_ns=owner.clock.now_utc_ns(),
    )
    source = ActualStates((native,))
    adapter = StoreAdminReads(owner, timeout_ms=500, risk=source)
    result = read(adapter, request_)
    assert result is not None
    assert dict(result.rows[0]) == {
        "book": "LIVE",
        "scope": "AGGREGATE",
        "venue_id": None,
        "durable": True,
        "status": "UNRESTORED",
        "day_latched": False,
        "trip_count": 0,
        "last_observed_ns": native.last_observed_ns,
    }
    source.current = None
    assert read(adapter, request_) is None
    source.current = (native, native)
    assert read(adapter, request_) is None
    source.current = (native.model_copy(update={"durable": False, "status": "made-up"}),)
    assert read(adapter, request_) is None


@pytest.mark.parametrize(
    "request_",
    [
        AccountSnapshotRequest(v=1, request_id="a", verb="account.snapshot"),
        AccountSubscribeRequest(v=1, request_id="a", verb="account.subscribe"),
        ProtectionStatusRequest(v=1, request_id="p", verb="protection.status"),
        ReconReportRequest(v=1, request_id="r", verb="recon.report", venue=VenueId.BINANCE),
        SafeboxStatusRequest(v=1, request_id="s", verb="safebox.status"),
    ],
)
def test_uncomposed_read_producers_stay_unavailable(
    owner: WriterThread,
    request_: AdminRequest,
) -> None:
    assert read(StoreAdminReads(owner, timeout_ms=500), request_) is None


def test_real_admin_api_encodes_store_projection_and_peer_refuses_before_read(
    owner: WriterThread,
) -> None:
    DbJournal(owner, timeout_ms=500).reserve(make_record())
    ports = Ports()
    settings = AdminPorts(
        reads=StoreAdminReads(owner, timeout_ms=500),
        desk=ports,
        resumer=ports,
        limits=ports,
        recon=ports,
        audit=ports,
        safebox_keys=ceiling_bound_limit_keys(),
        mono_ns=owner.clock.monotonic_ns,
        run_id=lambda: "run-DATA",
    )
    api = AdminApi(settings)
    reply = asyncio.run(api.handle(1002, orders(1)))
    assert isinstance(reply, ReadReply)
    assert decode_reply(encode_reply(reply)) == reply
    assert dict(reply.rows[0])["client_id"] == str(make_record().client_id)
    assert ports.calls == []
    assert asyncio.run(api.handle(1000, orders())) == RefusedReply(
        v=1,
        request_id="orders-1",
        verb="refused",
        code=RefusalCode.PEER_REFUSED,
    )
    owner.close()
    assert asyncio.run(api.handle(1002, orders())) == RefusedReply(
        v=1,
        request_id="orders-1",
        verb="refused",
        code=RefusalCode.UNAVAILABLE,
    )


@pytest.mark.parametrize("book", [None, "LIVE", True])
def test_repository_refuses_non_native_book_before_query(owner: WriterThread, book: object) -> None:
    before = changes(owner)
    with pytest.raises(AdminReadError, match="BOOK_REFUSED"):
        asyncio.run(AdminReadRepository(owner).orders(book, 1))  # type: ignore[arg-type]
    assert changes(owner) == before


def test_async_read_queues_on_actual_writer_without_blocking_event_loop(
    owner: WriterThread,
) -> None:
    started, release = Event(), Event()

    def block(_writer: object) -> None:
        started.set()
        assert release.wait(timeout_s())

    async def scenario() -> None:
        blocked = asyncio.create_task(owner.run(block))
        pending: asyncio.Task[ReadResult | None] | None = None
        try:
            assert await asyncio.to_thread(started.wait, timeout_s())
            pending = asyncio.create_task(StoreAdminReads(owner, timeout_ms=500).read(orders()))
            turn = asyncio.Event()
            asyncio.get_running_loop().call_soon(turn.set)
            await turn.wait()
            assert not pending.done()
        finally:
            release.set()
            await blocked
            if pending is not None:
                result = await pending
                assert result is not None
                assert result.rows == ()

    asyncio.run(scenario())


def test_valid_metadata_exceeding_existing_response_frame_cap_is_unavailable_not_truncated(
    owner: WriterThread,
) -> None:
    def append(writer: WriterConnection) -> None:
        audit = AuditLog(writer, owner.clock)
        with writer.transaction():
            for _ in range(500):
                audit.append_pending("A" * 512, {}, AuditContext("SYSTEM", "C" * 512))

    owner.call(append)
    before = changes(owner)
    result = read(
        StoreAdminReads(owner, timeout_ms=500),
        JournalTailRequest(
            v=1,
            request_id="too-large",
            verb="journal.tail",
            limit=500,
        ),
    )
    assert result is None
    assert changes(owner) == before


@pytest.mark.parametrize("value", [True, 0, -1])
def test_composition_requires_a_native_positive_wait_not_a_default(
    owner: WriterThread,
    value: int,
) -> None:
    with pytest.raises(AdminReadError, match="WAIT_REQUIRED"):
        StoreAdminReads(owner, timeout_ms=value)


def test_read_wait_budget_and_cancellation_do_not_turn_late_reads_into_writes(
    owner: WriterThread,
) -> None:
    started, release = Event(), Event()

    def block(_writer: object) -> None:
        started.set()
        assert release.wait(timeout_s())

    async def scenario() -> None:
        blocked = asyncio.create_task(owner.run(block))
        try:
            assert await asyncio.to_thread(started.wait, timeout_s())
            assert await StoreAdminReads(owner, timeout_ms=1).read(orders()) is None
            pending = asyncio.create_task(StoreAdminReads(owner, timeout_ms=500).read(orders()))
            turn = asyncio.Event()
            asyncio.get_running_loop().call_soon(turn.set)
            await turn.wait()
            assert not pending.done()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        finally:
            release.set()
            await blocked

    before = changes(owner)
    asyncio.run(scenario())
    assert changes(owner) == before


@pytest.mark.parametrize(
    ("statement", "kind"),
    [
        ('DROP TABLE "order"', "orders"),
        ("DROP TABLE fill", "fills"),
        ("INTERRUPT SELECT", "journal"),
    ],
)
def test_native_sqlite_read_failure_is_translated_only_by_store(
    owner: WriterThread, statement: str, kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Journal is immutable: do not disable its authorizer just to remove its table.
    if kind != "journal":
        owner.call(lambda writer: writer.execute(statement))
    before = changes(owner)
    repository = AdminReadRepository(owner)
    observed: list[str] = []
    native_run = owner.run

    async def interrupted[T](operation: Callable[[WriterConnection], T]) -> T:
        def guarded(writer: WriterConnection) -> T:
            # The genuine owner.run already passed require_full on this same thread.
            connection = writer._connection()

            def trace(sql: str) -> None:
                if sql.lstrip().upper().startswith("SELECT") and "audit_log" in sql.lower():
                    observed.append(sql)

            connection.set_trace_callback(trace)
            connection.set_progress_handler(lambda: int(bool(observed)), 1)
            try:
                return operation(writer)
            finally:
                connection.set_progress_handler(None, 0)
                connection.set_trace_callback(None)

        return await native_run(guarded)

    async def query() -> None:
        if kind == "orders":
            await repository.orders(RiskBook.LIVE, 1)
        elif kind == "fills":
            await repository.fills(RiskBook.LIVE, 1)
        else:
            await repository.journal(1)

    requests: dict[str, AdminRequest] = {
        "orders": orders(),
        "fills": fills(),
        "journal": JournalTailRequest(v=1, request_id="j", verb="journal.tail", limit=1),
    }
    with monkeypatch.context() as patch:
        if kind == "journal":
            patch.setattr(owner, "run", interrupted)
        with pytest.raises(AdminReadError, match=r"^ADMIN_READ_DATABASE_UNAVAILABLE$"):
            asyncio.run(query())
        assert read(StoreAdminReads(owner, timeout_ms=500), requests[kind]) is None
    if kind == "journal":
        assert len(observed) == 2
        assert read(StoreAdminReads(owner, timeout_ms=500), requests[kind]) is not None
    assert changes(owner) == before


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("book", "LIVE"),
        ("scope", "AGGREGATE"),
        ("durable", "false"),
        ("status", "UNRESTORED"),
        ("day", "day"),
        ("trips", []),
        ("trips", (True,)),
        ("last_observed_ns", True),
        ("last_observed_ns", -1),
    ],
)
def test_risk_projection_refuses_unsafe_exposed_facts_without_rebuilding_working_limits(
    owner: WriterThread, field: str, value: object
) -> None:
    state = RiskState.start(
        book=RiskBook.LIVE,
        scope=RiskScope.aggregate(),
        equity=Decimal(100),
        durable=True,
        now_ns=owner.clock.now_utc_ns(),
    )
    unsafe = state.model_copy(update={field: value})
    working = unsafe.working
    before = changes(owner)
    adapter = StoreAdminReads(owner, timeout_ms=500, risk=ActualStates((unsafe,)))
    assert read(adapter, RiskStatusRequest(v=1, request_id="r", verb="risk.status")) is None
    assert unsafe.working is working
    assert changes(owner) == before


@pytest.mark.parametrize(
    "field", ["book", "scope", "durable", "status", "day", "trips", "last_observed_ns"]
)
def test_risk_projection_refuses_missing_native_fact_without_raw_error(
    owner: WriterThread, field: str
) -> None:
    state = RiskState.start(
        book=RiskBook.LIVE,
        scope=RiskScope.aggregate(),
        equity=Decimal(100),
        durable=True,
        now_ns=owner.clock.now_utc_ns(),
    )
    unsafe = state.model_copy()
    del unsafe.__dict__[field]  # Corrupt DATA only, outside every product writer.
    before = changes(owner)
    adapter = StoreAdminReads(owner, timeout_ms=500, risk=ActualStates((unsafe,)))
    assert read(adapter, RiskStatusRequest(v=1, request_id="r", verb="risk.status")) is None
    assert changes(owner) == before
