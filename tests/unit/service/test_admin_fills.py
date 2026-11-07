"""Actual Core Store fills; synthetic venue records/Clock, no peer/factory proof.

Read timestamps are local read times. No venue freshness, credentials, Root UID,
exchange operation, risk source or ownership authority is inferred by this test.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from threading import Event
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.recon.test_compare import fill
from tests.unit.service.test_admin_reads import changes, read
from tests.unit.service.test_admin_wire import REQUESTS
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 -- Actual Store fixture registration.
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 -- Actual Store fixture registration.
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Existing actual single WriterThread.
from tests.unit.store.support import timeout_s
from trader.admin.api.api import ReadResult
from trader.store.audit_db import AuditContext
from trader.store.repos.admin import AdminReadError, AdminReadRepository
from trader.store.repos.base import Repository
from trader.store.repos.portfolio import PortfolioRepository
from trader.sys.service import admin_reads as service
from trader_domain.admin_wire import FillsListRequest, ReadReply, encode_reply
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import WireError
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from trader.store.writer_thread import WriterThread


def fills(limit: int = 5, book: RiskBook = RiskBook.LIVE) -> FillsListRequest:
    return FillsListRequest(v=1, request_id="fills-1", verb="fills.list", book=book, limit=limit)


def test_fills_order_by_event_and_full_native_key_without_write(owner: WriterThread) -> None:
    portfolio = PortfolioRepository(owner)
    portfolio.fill(fill(trade_id="f-old", event_time_ms=1000))
    portfolio.fill(fill(trade_id="f-a", event_time_ms=2000, price=Decimal("100.125")))
    portfolio.fill(fill(trade_id="f-z", event_time_ms=2000, commission=Decimal("0.0001")))
    for segment, venue, symbol in (
        (ContractVenue.BYBIT_LINEAR, VenueId.BYBIT, "BTCUSDT"),
        (ContractVenue.USD_M, VenueId.BINANCE, "ETHUSDT"),
        (ContractVenue.COIN_M, VenueId.BINANCE, "BTCUSD"),
    ):
        portfolio.fill(
            fill(
                trade_id="f-z",
                event_time_ms=2000,
                scope=VenueScope(book=RiskBook.LIVE, venue_id=venue, segment=segment),
                key=InstrumentKey(segment, symbol),
            )
        )
    before = changes(owner)
    result = read(service.StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), fills(5))
    assert result is not None
    assert result.as_of_utc_ns == owner.clock.now_utc_ns()
    rows = [dict(row) for row in result.rows]
    assert [(row["venue_id"], row["venue"], row["symbol"], row["trade_id"]) for row in rows] == [
        ("BYBIT", "BYBIT_LINEAR", "BTCUSDT", "f-z"),
        ("BINANCE", "USD_M", "ETHUSDT", "f-z"),
        ("BINANCE", "USD_M", "BTCUSDT", "f-z"),
        ("BINANCE", "USD_M", "BTCUSDT", "f-a"),
        ("BINANCE", "COIN_M", "BTCUSD", "f-z"),
    ]
    assert rows[2]["commission"] == "0.0001"
    assert rows[3]["price"] == "100.125"
    assert changes(owner) == before


def test_safe_projection_excludes_internal_reference_and_keeps_unknown_money(
    owner: WriterThread,
) -> None:
    native = PortfolioRepository(owner).fill(
        fill(price=Decimal("100.125"), quantity=Decimal("1.5"))
    )
    private = native.model_copy(update={"trade_id": "private", "trade_ref": "INTERNAL-AUTH-REF"})
    Repository(owner, AuditContext("SYSTEM", "test.fill-data", RiskBook.LIVE)).insert(
        private, event_kind=None
    )
    before = changes(owner)
    result = read(service.StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), fills(1))
    assert result is not None
    row = dict(result.rows[0])
    assert set(row) == {
        "trade_id",
        "order_id",
        "client_id",
        "book",
        "venue_id",
        "venue",
        "symbol",
        "side",
        "qty",
        "price",
        "commission",
        "commission_asset",
        "realized_pnl",
        "ownership",
        "event_time_ms",
        "ts_utc_ns",
    }
    assert (row["qty"], row["price"], row["side"], row["ownership"]) == (
        "1.5",
        "100.125",
        "BUY",
        "OWN",
    )
    assert (row["commission"], row["commission_asset"], row["realized_pnl"]) == (None, None, None)
    encoded = encode_reply(
        ReadReply(
            v=1,
            request_id="safe",
            verb="fills.list",
            as_of_utc_ns=result.as_of_utc_ns,
            rows=result.rows,
        )
    )
    assert b"INTERNAL-AUTH-REF" not in encoded
    assert changes(owner) == before


@pytest.mark.parametrize("fault", ["tamper", "sql", "unsafe"])
def test_corrupt_or_unsafe_actual_fill_refuses_without_further_write(
    owner: WriterThread, fault: str
) -> None:
    PortfolioRepository(owner).fill(fill(order_id="unsafe\n" if fault == "unsafe" else "safe"))
    if fault == "tamper":
        # Explicit corruption DATA, never an allowed product update of append-only fill.
        owner.call(lambda writer: writer.execute("DROP TRIGGER fill_no_update"))
        owner.call(lambda writer: writer.execute("UPDATE fill SET price=?", ("9",)))
    elif fault == "sql":
        owner.call(lambda writer: writer.execute("DROP TABLE fill"))
    before = changes(owner)
    if fault == "sql":
        with pytest.raises(AdminReadError, match=r"^ADMIN_READ_DATABASE_UNAVAILABLE$"):
            asyncio.run(
                AdminReadRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).fills(
                    RiskBook.LIVE, 1
                )
            )
    assert (
        read(service.StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), fills()) is None
    )
    assert changes(owner) == before


@pytest.mark.parametrize("bad", [True, 0, -1, 501, "1"])
def test_fill_bounds_and_unsafe_copied_request_are_refused(
    owner: WriterThread, bad: object
) -> None:
    before = changes(owner)
    with pytest.raises(AdminReadError, match="LIMIT_REFUSED"):
        asyncio.run(
            AdminReadRepository(owner, timeout_ms=500).fills(RiskBook.LIVE, cast("int", bad))
        )
    assert (
        read(
            service.StoreAdminReads(owner, timeout_ms=500),
            fills().model_copy(update={"limit": bad}),
        )
        is None
    )
    assert changes(owner) == before


@pytest.mark.parametrize("book", [RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER])
def test_other_book_is_not_redirected_to_core_or_paper_store(
    owner: WriterThread, book: RiskBook
) -> None:
    PortfolioRepository(owner).fill(fill())
    adapter = service.StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    before = changes(owner)
    with pytest.raises(AdminReadError, match="BOOK_REFUSED"):
        asyncio.run(AdminReadRepository(owner, timeout_ms=500).fills(book, 1))
    assert read(adapter, fills(book=book)) is None
    live = read(adapter, fills())
    assert live is not None
    assert len(live.rows) == 1
    assert changes(owner) == before


def test_other_read_producers_and_closed_owner_stay_unavailable(owner: WriterThread) -> None:
    adapter = service.StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    before = changes(owner)
    for item in REQUESTS[:10]:
        if item.verb == "journal.tail":
            assert read(adapter, item) == ReadResult(owner.clock.now_utc_ns(), ())
        elif item.verb not in {"orders.list", "fills.list"}:
            assert read(adapter, item) is None
    assert changes(owner) == before
    owner.close()
    assert read(adapter, fills()) is None


def test_fill_timeout_and_cancellation_leave_single_writer_read_without_effect(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from trader.store.connection import Params, ReaderConnection, Row  # noqa: PLC0415

    started, release = Event(), Event()
    original = ReaderConnection.query

    def block(reader: ReaderConnection, sql: str, params: Params = ()) -> list[Row]:
        result = original(reader, sql, params)
        if "FROM audit_log WHERE seq>" in sql:
            started.set()
            assert release.wait(timeout_s())
        return result

    monkeypatch.setattr(ReaderConnection, "query", block)

    async def retired() -> None:
        async with asyncio.timeout(timeout_s()):
            while owner._reader._admission.locked():  # noqa: ASYNC110
                await asyncio.sleep(0)

    async def scenario() -> None:
        try:
            assert await service.StoreAdminReads(owner, timeout_ms=1).read(fills()) is None
        finally:
            release.set()
            await retired()
        # No old worker or admission may lend BUSY to the next actual read.
        started.clear()
        release.clear()
        pending = asyncio.create_task(
            service.StoreAdminReads(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).read(fills())
        )
        try:
            assert await asyncio.to_thread(started.wait, timeout_s())
            assert not pending.done()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        finally:
            release.set()
            try:
                if not pending.done():
                    await pending
            finally:
                await retired()

    before = changes(owner)
    asyncio.run(scenario())
    assert changes(owner) == before


def test_full_frame_cap_refuses_real_large_safe_fills_without_truncation(
    owner: WriterThread,
) -> None:
    for index in range(500):
        PortfolioRepository(owner).fill(
            fill(trade_id=f"f{index:03d}" + "A" * 508, order_id="B" * 512)
        )
    before = changes(owner)
    snapshot = asyncio.run(
        AdminReadRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).fills(RiskBook.LIVE, 500)
    )
    assert len(snapshot.rows) == 500
    with pytest.raises(WireError):
        encode_reply(
            ReadReply(
                v=1,
                request_id="cap",
                verb="fills.list",
                as_of_utc_ns=snapshot.as_of_utc_ns,
                rows=tuple(service._fill(row) for row in snapshot.rows),
            )
        )
    assert (
        read(service.StoreAdminReads(owner, timeout_ms=int(timeout_s() * 1000)), fills(500)) is None
    )
    assert changes(owner) == before
