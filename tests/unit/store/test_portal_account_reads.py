"""P17 native observations read from the actual audited Core Writer snapshot owner."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import suppress
from decimal import Decimal
from threading import Event
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.execution.test_venue_models import scope
from tests.unit.recon.test_compare import fill
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Pytest registration.
from trader.store.audit_db import AuditHead, AuditLog
from trader.store.journal_db import DbJournal
from trader.store.reader_thread import ReaderThread
from trader.store.repos.models import AccountSnapshotRow, FillRow, IncomeRow, OrderRow
from trader.store.repos.portal_accounts import (
    PortalAccountCursorChangedError,
    PortalAccountReadError,
    PortalAccountRepository,
)
from trader.store.repos.portfolio import PortfolioRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.portal_account_wire import (
    AccountAuditCut,
    AccountReadCursor,
    AccountReadRequestV2,
    AccountReadVerb,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueBalance, VenueIncome
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import ReaderConnection


def query(
    verb: AccountReadVerb = "account.balances",
    *,
    venue: VenueId | None = None,
    limit: int = 64,
    cursor: AccountReadCursor | None = None,
    start: int | None = None,
    end: int | None = None,
    request_id: str = "account-unit",
) -> AccountReadRequestV2:
    return AccountReadRequestV2(
        v=2,
        request_id=request_id,
        verb=verb,
        book="LIVE",
        venue_id=venue,
        from_ms=start,
        to_ms=end,
        limit=limit,
        cursor=cursor,
    )


def deadline(owner: WriterThread) -> int:
    return owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def balance(
    owner: WriterThread,
    amount: str,
    *,
    asset: str = "USDT",
    segment: ContractVenue = ContractVenue.USD_M,
    exchange_ms: int | None = None,
) -> AccountSnapshotRow:
    return PortfolioRepository(owner).balance(
        VenueBalance(
            scope=scope(segment),
            asset=asset,
            wallet_balance=Decimal(amount),
            available_balance=None,
            unrealized_pnl=None,
            update_time_ms=exchange_ms,
        )
    )


def income(
    owner: WriterThread,
    identity: int,
    at: int,
    *,
    segment: ContractVenue = ContractVenue.USD_M,
) -> IncomeRow:
    return PortfolioRepository(owner).income(
        VenueIncome(
            scope=scope(segment),
            key=None,
            transaction_id=f"income-{identity}",
            income_type="FUNDING_FEE",
            asset="USDC",
            amount=Decimal("-0.000000000000000001"),
            event_time_ms=at,
        )
    )


def test_latest_native_asset_segment_rows_retain_nullable_observations(
    owner: WriterThread, clock: ManualClock
) -> None:
    async def scenario() -> None:
        balance(owner, "7.25", exchange_ms=100)
        clock.advance_ns(NS_PER_MS)
        newest = balance(owner, "-12.125", exchange_ms=101)
        coin = balance(owner, "0.000000000000000001", asset="BTC", segment=ContractVenue.COIN_M)
        bybit = balance(owner, "8.5", asset="USDC", segment=ContractVenue.BYBIT_LINEAR)
        kraken = balance(owner, "-2", asset="USD", segment=ContractVenue.KRAKEN_PF)
        clock.advance_ns(NS_PER_MS)
        page = await PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).read(
            query(), deadline_ns=deadline(owner)
        )
        assert page.rows == (kraken, bybit, coin, newest)
        assert newest.wallet_balance == Decimal("-12.125")
        assert newest.available_balance is None
        assert newest.unrealized_pnl is None
        assert coin.exchange_time_ms is None
        assert page.missing_venues == (VenueId.OKX,)
        assert page.next_cursor is None
        assert page.as_of_utc_ns == clock.now_utc_ns() > newest.ts_utc_ns
        assert newest.exchange_time_ms == 101
        scoped = await PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).read(
            query(venue=VenueId.BINANCE), deadline_ns=deadline(owner)
        )
        assert scoped.rows == (coin, newest)
        assert scoped.missing_venues == ()

    asyncio.run(scenario())


def test_empty_balances_report_missing_observations_without_zero_wallets(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        repository = PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        page = await repository.read(query(), deadline_ns=deadline(owner))
        assert page.rows == ()
        assert page.cut.sequence == 0
        assert page.missing_venues == tuple(VenueId)
        assert page.next_cursor is None
        scoped = await repository.read(query(venue=VenueId.KRAKEN), deadline_ns=deadline(owner))
        assert scoped.rows == ()
        assert scoped.missing_venues == (VenueId.KRAKEN,)

    asyncio.run(scenario())


def test_income_half_open_window_has_stable_original_cut_across_new_appends(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        repository = PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        income(owner, 0, 99)
        first = income(owner, 1, 100)
        second = income(owner, 2, 199)
        income(owner, 3, 200)
        other = income(owner, 4, 150, segment=ContractVenue.OKX_SWAP)
        page1 = await repository.read(
            query("account.income", start=100, end=200, limit=1), deadline_ns=deadline(owner)
        )
        assert page1.rows == (other,)
        assert page1.next_cursor is not None
        later = income(owner, 5, 175)
        page2 = await repository.read(
            query("account.income", start=100, end=200, limit=1, cursor=page1.next_cursor),
            deadline_ns=deadline(owner),
        )
        assert page2.rows == (second,)
        assert page2.cut == page1.cut
        assert page2.next_cursor is not None
        page3 = await repository.read(
            query("account.income", start=100, end=200, limit=1, cursor=page2.next_cursor),
            deadline_ns=deadline(owner),
        )
        assert page3.rows == (first,)
        assert page3.next_cursor is None
        assert page3.cut == page1.cut
        assert page3.missing_venues == ()
        fresh = await repository.read(
            query("account.income", venue=VenueId.BINANCE, start=100, end=200),
            deadline_ns=deadline(owner),
        )
        assert fresh.rows == (later, second, first)

    asyncio.run(scenario())


def test_balance_pages_retain_old_latest_observation_and_original_missing_scope(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        repository = PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        old = balance(owner, "5")
        other = balance(owner, "6", segment=ContractVenue.OKX_SWAP)
        page1 = await repository.read(query(limit=1), deadline_ns=deadline(owner))
        assert page1.rows == (other,)
        assert page1.next_cursor is not None
        balance(owner, "9")
        balance(owner, "10", segment=ContractVenue.BYBIT_LINEAR)
        page2 = await repository.read(
            query(limit=1, cursor=page1.next_cursor), deadline_ns=deadline(owner)
        )
        assert page2.rows == (old,)
        assert page2.cut == page1.cut
        assert page2.missing_venues == (VenueId.BYBIT, VenueId.KRAKEN)
        assert page2.next_cursor is None

    asyncio.run(scenario())


def test_actual_income_page_caps_at_64_then_continues_without_omitting_boundary(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        for identity in range(65):
            income(owner, identity, 100 + identity)
        repository = PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        page1 = await repository.read(
            query("account.income", start=100, end=165), deadline_ns=deadline(owner)
        )
        assert len(page1.rows) == 64
        assert all(isinstance(row, IncomeRow) for row in page1.rows)
        assert [row.transaction_id for row in page1.rows if isinstance(row, IncomeRow)] == [
            f"income-{identity}" for identity in range(64, 0, -1)
        ]
        assert page1.next_cursor is not None
        page2 = await repository.read(
            query("account.income", start=100, end=165, cursor=page1.next_cursor),
            deadline_ns=deadline(owner),
        )
        assert len(page2.rows) == 1
        assert isinstance(page2.rows[0], IncomeRow)
        assert page2.rows[0].transaction_id == "income-0"
        assert page2.cut == page1.cut
        assert page2.next_cursor is None

    asyncio.run(scenario())


def test_fill_identity_is_native_venue_segment_symbol_and_trade_id(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        portfolio = PortfolioRepository(owner)
        native = portfolio.fill(fill(commission=Decimal("-0.125"), commission_asset="BNB"))
        other = portfolio.fill(fill(trade_id="fill-2", event_time_ms=1101))
        repository = PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        page = await repository.read(
            query("account.fills", start=1100, end=1101), deadline_ns=deadline(owner)
        )
        assert page.rows == (native,)
        assert isinstance(page.rows[0], FillRow)
        assert page.rows[0].commission == Decimal("-0.125")
        assert page.rows[0].commission_asset == "BNB"
        assert page.rows[0].realized_pnl is None
        assert other not in page.rows

    asyncio.run(scenario())


def test_original_journal_orders_read_actual_states_without_assumed_exchange_time(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        journal.reserve(make_record(0))
        journal.reserve(make_record(1))
        repository = PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        page = await repository.read(query("account.orders", limit=1), deadline_ns=deadline(owner))
        assert len(page.rows) == 1
        assert isinstance(page.rows[0], OrderRow)
        assert page.rows[0].client_id == "entL00" + "1" * 26
        assert page.rows[0].state == "CREATED"
        assert page.rows[0].last_exchange_T is None
        assert page.next_cursor is not None
        next_page = await repository.read(
            query("account.orders", limit=1, cursor=page.next_cursor), deadline_ns=deadline(owner)
        )
        assert len(next_page.rows) == 1
        assert isinstance(next_page.rows[0], OrderRow)
        assert next_page.rows[0].client_id == "entL00" + "0" * 26
        income(owner, 1, 100)
        with pytest.raises(PortalAccountCursorChangedError, match="MUTABLE_ORDER_CUT_CHANGED"):
            await repository.read(
                query("account.orders", limit=1, cursor=page.next_cursor),
                deadline_ns=deadline(owner),
            )

    asyncio.run(scenario())


def test_cursor_cut_must_be_an_actual_verified_audit_hash(owner: WriterThread) -> None:
    async def scenario() -> None:
        balance(owner, "5")
        balance(owner, "6", segment=ContractVenue.OKX_SWAP)
        repository = PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        page = await repository.read(query(limit=1), deadline_ns=deadline(owner))
        assert page.next_cursor is not None
        changed = AccountReadCursor(
            cut=AccountAuditCut(sequence=page.cut.sequence, row_hash="f" * 64),
            query_sha256=page.next_cursor.query_sha256,
            after_audit_seq=page.next_cursor.after_audit_seq,
            after_key=page.next_cursor.after_key,
        )
        with pytest.raises(PortalAccountCursorChangedError, match="CUT_CHANGED"):
            await repository.read(query(limit=1, cursor=changed), deadline_ns=deadline(owner))

    asyncio.run(scenario())


def test_original_append_only_snapshot_trigger_retains_native_wallet(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        row = balance(owner, "5")
        with pytest.raises(sqlite3.IntegrityError, match="append-only row"):
            owner.call(
                lambda writer: writer.execute(
                    "UPDATE account_snapshot SET wallet_balance=? WHERE snapshot_id=?",
                    ("500", row.snapshot_id),
                )
            )
        page = await PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).read(
            query(), deadline_ns=deadline(owner)
        )
        assert page.rows == (row,)
        assert row.wallet_balance == Decimal(5)

    asyncio.run(scenario())


def test_original_durable_cursor_and_native_rows_survive_writer_restart(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        older = income(owner, 1, 100)
        newer = income(owner, 2, 101)
        page1 = await PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).read(
            query("account.income", start=100, end=102, limit=1), deadline_ns=deadline(owner)
        )
        assert page1.rows == (newer,)
        assert page1.next_cursor is not None
        settings, clock = owner.settings, owner.clock
        owner.close()
        reopened = WriterThread(settings, clock)
        try:
            page2 = await PortalAccountRepository(
                reopened, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            ).read(
                query("account.income", start=100, end=102, limit=1, cursor=page1.next_cursor),
                deadline_ns=deadline(reopened),
            )
            assert page2.rows == (older,)
            assert page2.cut == page1.cut
            assert page2.next_cursor is None
        finally:
            reopened.close()

    asyncio.run(scenario())


def test_equity_minute_producer_is_explicitly_unavailable(owner: WriterThread) -> None:
    async def scenario() -> None:
        balance(owner, "5")
        with pytest.raises(PortalAccountReadError, match="EQUITY_MINUTE_PRODUCER_UNAVAILABLE"):
            await PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).read(
                query("account.equity_series"), deadline_ns=deadline(owner)
            )

    asyncio.run(scenario())


@pytest.mark.parametrize("limit", [0, 65, True, 1.0])
def test_bounded_native_limits_refuse_coercion(limit: object) -> None:
    with pytest.raises(ValidationError):
        AccountReadRequestV2.model_validate({**query().model_dump(), "limit": limit})


@pytest.mark.parametrize("book", ["PAPER", "SIMULATION", "BACKTEST"])
def test_core_account_query_cannot_relabel_live_observations(book: str) -> None:
    with pytest.raises(ValidationError):
        AccountReadRequestV2.model_validate({**query().model_dump(), "book": book})


def test_cursor_cannot_change_range_scope_or_limit() -> None:
    original = query("account.income", venue=VenueId.BINANCE, start=100, end=200, limit=1)
    cursor = AccountReadCursor(
        cut=AccountAuditCut(sequence=2, row_hash="a" * 64),
        query_sha256=original.query_sha256(),
        after_audit_seq=1,
        after_key=("native-income",),
    )
    for change in ({"venue_id": None}, {"to_ms": 201}, {"limit": 2}):
        with pytest.raises(ValidationError):
            AccountReadRequestV2.model_validate(
                {**original.model_dump(), "cursor": cursor, **change}
            )


def test_exact_original_deadline_does_not_gain_rounded_milliseconds(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        balance(owner, "5")
        original_verify = AuditLog.verify_new
        expires = clock.monotonic_ns() + 1

        def expires_during_read(audit: AuditLog) -> AuditHead:
            clock.advance_ns(1)
            return original_verify(audit)

        monkeypatch.setattr(AuditLog, "verify_new", expires_during_read)
        with pytest.raises(TimeoutError):
            await PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).read(
                query(), deadline_ns=expires
            )

    asyncio.run(scenario())


def test_cancellation_releases_original_read_owner_before_next_snapshot(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        balance(owner, "5")
        entered, release, finished = Event(), Event(), Event()
        wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
        original_verify, original_work = AuditLog.verify_new, ReaderThread._work

        def held_verify(audit: AuditLog) -> AuditHead:
            entered.set()
            assert release.wait(wait_s), "synthetic read hold was not released"
            return original_verify(audit)

        def observed_work(
            reader_owner: ReaderThread,
            operation: Callable[[ReaderConnection, Callable[[], None]], object],
            deadline_ns: int,
            cancelled: Event,
            admitted_mono_ns: int,
        ) -> tuple[object, Callable[[], None]]:
            try:
                return original_work(
                    reader_owner, operation, deadline_ns, cancelled, admitted_mono_ns
                )
            finally:
                finished.set()

        monkeypatch.setattr(AuditLog, "verify_new", held_verify)
        monkeypatch.setattr(ReaderThread, "_work", observed_work)
        repository = PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        pending = asyncio.create_task(repository.read(query(), deadline_ns=deadline(owner)))
        try:
            assert await asyncio.to_thread(entered.wait, wait_s)
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        finally:
            release.set()
            if not pending.done():
                pending.cancel()
                with suppress(asyncio.CancelledError):
                    await pending
        assert await asyncio.to_thread(finished.wait, wait_s)
        monkeypatch.setattr(AuditLog, "verify_new", original_verify)
        next_page = await repository.read(query(), deadline_ns=deadline(owner))
        assert len(next_page.rows) == 1
        assert next_page.rows[0].book is RiskBook.LIVE

    asyncio.run(scenario())
