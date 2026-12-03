"""Actual append-only observation/effect history, Core source cut and FULL export audit."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import suppress
from decimal import Decimal
from pathlib import Path
from threading import Event
from typing import Literal, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.oms_normal_inputs import NOW, order, stream_event
from tests.unit.execution.test_journal_model import make_record
from tests.unit.recon.test_compare import fill
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Pytest fixture.
from tests.unit.store.test_order_machine import machine_rig
from tests.unit.store.test_portal_account_reads import balance, deadline, income
from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog
from trader.store.connection import ReaderConnection, WriterConnection
from trader.store.journal_db import DbJournal
from trader.store.repos.account_statements import AccountStatementRepository
from trader.store.repos.portfolio import PortfolioRepository
from trader.store.writer_thread import WriterThread
from trader_domain.account_statement import StatementFormat, StatementGap, StatementQuery
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_machine import EvidenceSource, OrderEvidence
from trader_domain.portal_account_wire import AccountAuditCut
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import ContractVenue, VenueId

_AUDIT_SUBJECT_TIMEOUT_MS = 20
"""Only the timeout subject; all functional barriers use FUNCTIONAL_JOURNAL_WAIT_MS."""


def repository(owner: WriterThread) -> AccountStatementRepository:
    return AccountStatementRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_native_primary_history_exports_original_machine_and_legacy_sources_without_totals(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        owner = current.risk.runtime.core_writer
        assert current.risk.runtime.journal.claim_sent(current.record)
        cut = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
        exported = asyncio.run(
            repository(owner).export(
                StatementQuery(
                    book=RiskBook.LIVE,
                    venue_id=VenueId.BINANCE,
                    from_ms=0,
                    to_ms=owner.clock.now_utc_ns() // NS_PER_MS + 1,
                ),
                StatementFormat.CSV,
                deadline_ns=deadline(owner),
            )
        )
        machines = [row for row in exported.document.rows if row.source_table == "order_machine"]
        legacy = [row for row in exported.document.rows if row.source_table == "order"]
        assert [dict(row.values)["state"] for row in machines] == ["CREATED", "SENT"]
        assert [dict(row.values)["revision"] for row in machines] == [1, 2]
        assert [dict(row.values)["state"] for row in legacy] == ["CREATED", "SENT"]
        assert all(row.section == "order" for row in (*machines, *legacy))
        assert not any(row.section in {"income", "fill"} for row in exported.document.rows)
        assert StatementGap.ORDER_MACHINE_HISTORY_NOT_PROJECTED not in exported.document.missing
        assert StatementGap.ORDER_REQUEST_HISTORY_UNAVAILABLE not in exported.document.missing
        assert StatementGap.HISTORY_COVERAGE_UNAVAILABLE in exported.document.missing
        assert StatementGap.RECONCILIATION_COVERAGE_UNAVAILABLE in exported.document.missing
        assert exported.document.source_cut == AccountAuditCut(
            sequence=cut.sequence, row_hash=cut.row_hash
        )
        assert exported.audit_receipt is not None
        assert exported.audit_receipt.sequence > cut.sequence
        assert b"order_machine" in exported.body


def test_original_native_rows_half_open_scope_and_same_writer_export_digest(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        income(owner, 1, 100)
        income(owner, 2, 200)
        income(owner, 3, 199, segment=ContractVenue.BYBIT_LINEAR)
        native = PortfolioRepository(owner).fill(
            fill(
                commission=Decimal("-0.125"),
                commission_asset="BNB",
                realized_pnl=Decimal("2.5"),
                event_time_ms=150,
            )
        )
        query = StatementQuery(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, from_ms=100, to_ms=200)
        exported = await repository(owner).export(
            query, StatementFormat.CSV, deadline_ns=deadline(owner)
        )
        rows = exported.document.rows
        incomes = [dict(row.values)["transaction_id"] for row in rows if row.section == "income"]
        assert incomes == ["income-1"]
        observed_fill = next(row for row in rows if row.section == "fill")
        assert dict(observed_fill.values)["commission"] == "-0.125"
        assert dict(observed_fill.values)["commission_asset"] == "BNB"
        assert dict(observed_fill.values)["trade_id"] == native.trade_id
        assert observed_fill.maker is None
        assert observed_fill.realized_pnl_asset is None
        assert StatementGap.MISSING_MAKER in exported.document.missing
        assert StatementGap.MISSING_REALIZED_PNL_ASSET in exported.document.missing
        assert StatementGap.HISTORY_COVERAGE_UNAVAILABLE in exported.document.missing
        assert StatementGap.RECONCILIATION_COVERAGE_UNAVAILABLE in exported.document.missing
        verified = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
        payload = owner.call(
            lambda writer: AuditLog(writer, owner.clock).payload(verified.sequence)
        )
        assert verified.sequence > exported.document.source_cut.sequence
        assert exported.audit_receipt is not None
        assert exported.audit_receipt.sequence == verified.sequence
        assert exported.audit_receipt.row_hash == verified.row_hash
        assert payload["content_sha256"] == exported.content_sha256
        assert payload["body_sha256"] == exported.body_sha256
        assert payload["missing"] == [item.value for item in exported.document.missing]
        actor = owner.call(
            lambda writer: writer.query(
                "SELECT actor,component FROM audit_log WHERE seq=?", (verified.sequence,)
            )
        )
        assert actor == [("SYSTEM", "account.statement.export")]

    asyncio.run(scenario())


def test_start_end_balances_keep_actual_observation_times_and_native_assets(
    owner: WriterThread,
    clock: ManualClock,
) -> None:
    async def scenario() -> None:
        start_ms = clock.now_utc_ns() // NS_PER_MS + 1
        old = balance(owner, "10.000000000000000001", asset="USDC")
        clock.advance_ns(2 * NS_PER_MS)
        end = balance(owner, "11.25", asset="USDC")
        clock.advance_ns(NS_PER_MS)
        exported = await repository(owner).export(
            StatementQuery(
                book=RiskBook.LIVE, venue_id=VenueId.BINANCE, from_ms=start_ms, to_ms=start_ms + 2
            ),
            StatementFormat.XLSX,
            deadline_ns=deadline(owner),
        )
        before = next(row for row in exported.document.rows if row.section == "start_observation")
        after = next(row for row in exported.document.rows if row.section == "end_observation")
        assert before.observed_utc_ns == old.ts_utc_ns
        assert after.observed_utc_ns == end.ts_utc_ns
        assert dict(before.values)["wallet_balance"] == "10.000000000000000001"
        assert dict(after.values)["margin_asset"] == "USDC"
        assert StatementGap.START_BALANCE_NOT_EXACT in exported.document.missing
        assert StatementGap.END_BALANCE_NOT_EXACT in exported.document.missing

    asyncio.run(scenario())


def test_paper_prefix_is_labelled_unavailable_without_borrowing_live_rows(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        income(owner, 1, 100)
        exported = await repository(owner).export(
            StatementQuery(book=RiskBook.PAPER, venue_id=None, from_ms=0, to_ms=200),
            StatementFormat.CSV,
            deadline_ns=deadline(owner),
        )
        assert exported.document.rows == ()
        assert exported.document.query.book is RiskBook.PAPER
        assert StatementGap.PAPER_NATIVE_HISTORY_UNAVAILABLE in exported.document.missing
        assert b"PAPER" in exported.body

    asyncio.run(scenario())


def test_expired_caller_never_reads_or_audits_an_export(owner: WriterThread) -> None:
    async def scenario() -> None:
        before = owner.call(lambda writer: AuditLog(writer, owner.clock).head())
        with pytest.raises(TimeoutError):
            await repository(owner).export(
                StatementQuery(book=RiskBook.LIVE, venue_id=None, from_ms=0, to_ms=200),
                StatementFormat.CSV,
                deadline_ns=owner.clock.monotonic_ns(),
            )
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).head()) == before

    asyncio.run(scenario())


def test_original_order_after_images_keep_created_and_sent_history(
    owner: WriterThread,
    clock: ManualClock,
) -> None:
    async def scenario() -> None:
        journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        record = make_record()
        start = clock.now_utc_ns() // NS_PER_MS
        journal.reserve(record)
        clock.advance_ns(NS_PER_MS)
        journal.mark_sent(record.key)
        exported = await repository(owner).export(
            StatementQuery(book=RiskBook.LIVE, venue_id=None, from_ms=start, to_ms=start + 2),
            StatementFormat.CSV,
            deadline_ns=deadline(owner),
        )
        history = [row for row in exported.document.rows if row.section == "order"]
        assert [dict(row.values)["state"] for row in history] == ["CREATED", "SENT"]
        assert all(dict(row.values)["client_id"] == record.client_id for row in history)
        assert history[0].audit_seq < history[1].audit_seq <= exported.document.source_cut.sequence

    asyncio.run(scenario())


def test_maker_and_pnl_asset_come_only_from_matching_original_journal_event(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        record = make_record()
        journal.reserve(record)
        own = order(
            scope=record.scope,
            key=record.instrument,
            client_id=record.client_id,
            quantity=record.quantity,
            order_id="o1",
        )
        PortfolioRepository(owner).fill(
            fill(
                client_id=record.client_id,
                commission=Decimal("-0.125"),
                commission_asset="BNB",
                realized_pnl=Decimal("2.5"),
            )
        )

        def evidence(asset: str, trade_id: str = "fill-1") -> OrderEvidence:
            event = stream_event(
                own,
                OrderStatus.FILLED,
                Decimal(1),
                trade_id=trade_id,
                order_id="o1",
                last_quantity=Decimal(1),
                last_price=Decimal(100),
                maker=True,
                margin_asset=asset,
                realized_pnl=Decimal("2.5"),
                order_trade_time_ms=1100,
            )
            return OrderEvidence(
                EvidenceSource.STREAM,
                own.scope,
                own.key,
                own.family,
                own.client_id,
                NOW,
                event=event,
            )

        journal.note(record.key, evidence("USDT"))
        journal.note(record.key, evidence("BTC", "another-fill"))
        query = StatementQuery(
            book=RiskBook.LIVE, venue_id=VenueId.BINANCE, from_ms=1100, to_ms=1101
        )
        exported = await repository(owner).export(
            query, StatementFormat.CSV, deadline_ns=deadline(owner)
        )
        observed = next(row for row in exported.document.rows if row.section == "fill")
        assert observed.maker is True
        assert observed.realized_pnl_asset == "USDT"
        assert len(observed.fill_evidence_ids) == 1
        assert dict(observed.values)["commission_asset"] == "BNB"
        assert StatementGap.MISSING_MAKER not in exported.document.missing
        assert StatementGap.MISSING_REALIZED_PNL_ASSET not in exported.document.missing
        journal.note(record.key, evidence("USDC"))
        conflicting = await repository(owner).export(
            query, StatementFormat.CSV, deadline_ns=deadline(owner)
        )
        observed = next(row for row in conflicting.document.rows if row.section == "fill")
        assert observed.realized_pnl_asset is None
        assert StatementGap.MISSING_REALIZED_PNL_ASSET in conflicting.document.missing

    asyncio.run(scenario())


async def _loop_checkpoint() -> None:
    passed = asyncio.Event()
    asyncio.get_running_loop().call_soon(passed.set)
    await passed.wait()


@pytest.mark.parametrize(
    ("stage", "interruption", "late_failure"),
    [
        ("queued", "cancel", False),
        ("queued", "timeout", False),
        ("started", "cancel", False),
        ("started", "timeout", False),
        ("started", "expiry", False),
        ("started", "cancel", True),
        ("started", "timeout", True),
    ],
)
def test_original_audit_write_is_drained_and_late_commit_or_failure_remains_visible(  # noqa: C901, PLR0915 -- One original owner lifetime covers interruption, terminal evidence and unconditional cleanup.
    owner: WriterThread,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    stage: Literal["queued", "started"],
    interruption: Literal["cancel", "timeout", "expiry"],
    late_failure: bool,
) -> None:
    async def scenario() -> None:  # noqa: C901, PLR0912, PLR0915 -- Same original owner lifetime covers interruption, terminal evidence and cleanup.
        """Barriers observe original queue/append; no commit or receipt is manufactured."""
        source = repository(owner)
        wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
        wait_ns = (
            _AUDIT_SUBJECT_TIMEOUT_MS if interruption == "timeout" else FUNCTIONAL_JOURNAL_WAIT_MS
        ) * NS_PER_MS
        expires = clock.monotonic_ns() + wait_ns
        entered, release = Event(), Event()
        queued, timer_after_owner_admission = asyncio.Event(), asyncio.Event()
        native: list[Future[AccountAuditCut]] = []
        blocker: asyncio.Task[None] | None = None
        original_read, original_submit = owner.read_snapshot, owner._submit_work
        original_append = AuditLog.append_pending
        late_error = AuditIntegrityError("synthetic original audit completion failure")
        loop = asyncio.get_running_loop()
        timer: asyncio.TimerHandle | None = None

        def hold_writer(writer: WriterConnection) -> None:
            assert writer.query("SELECT 1") == [(1,)]
            entered.set()
            assert release.wait(wait_s), "synthetic original writer barrier did not retire"

        def observe_submit[T](operation: Callable[[WriterConnection], T]) -> Future[T]:
            nonlocal timer
            future = original_submit(operation)
            native.append(cast("Future[AccountAuditCut]", future))
            queued.set()
            if interruption == "timeout":
                # The real export timeout was armed before this actual admission.
                # Equal subject duration here establishes ordering, with no sleep/margin.
                timer = loop.call_later(wait_ns / NS_PER_S, timer_after_owner_admission.set)
            return future

        async def observe_read[T](
            operation: Callable[[ReaderConnection, Callable[[], None]], T], *, timeout_ms: int
        ) -> T:
            nonlocal blocker
            result = await original_read(operation, timeout_ms=timeout_ms)
            if stage == "queued":
                blocker = asyncio.create_task(owner.run(hold_writer))
                assert await asyncio.to_thread(entered.wait, wait_s)
            # The original snapshot is complete. Only its one audit write follows.
            monkeypatch.setattr(owner, "_submit_work", observe_submit)
            return result

        def observe_append(
            audit: AuditLog,
            action: str,
            payload: object,
            context: AuditContext,
            **metadata: str | None,
        ) -> AuditHead:
            receipt = original_append(audit, action, payload, context, **metadata)
            if action == "ACCOUNT_STATEMENT_EXPORTED" and stage == "started":
                entered.set()
                assert release.wait(wait_s), "synthetic original append barrier did not retire"
                if late_failure:
                    raise late_error
            return receipt

        monkeypatch.setattr(owner, "read_snapshot", observe_read)
        monkeypatch.setattr(AuditLog, "append_pending", observe_append)
        pending = asyncio.create_task(
            source.export(
                StatementQuery(book=RiskBook.LIVE, venue_id=None, from_ms=0, to_ms=200),
                StatementFormat.CSV,
                deadline_ns=expires,
            )
        )
        try:
            async with asyncio.timeout(wait_s):
                await queued.wait()
                assert await asyncio.to_thread(entered.wait, wait_s)
                if interruption == "cancel":
                    pending.cancel("original statement cancellation")
                    await _loop_checkpoint()
                    assert not pending.done()
                    pending.cancel("repeated statement cancellation")
                    await _loop_checkpoint()
                    assert not pending.done()
                elif interruption == "timeout":
                    await timer_after_owner_admission.wait()
                    assert not pending.done()
                if interruption != "cancel":
                    clock.advance_ns(expires - clock.monotonic_ns())
                release.set()
                expected = asyncio.CancelledError if interruption == "cancel" else TimeoutError
                with pytest.raises(expected) as caught:
                    await pending
                if interruption == "cancel":
                    assert caught.value.args == ("original statement cancellation",)
        finally:
            release.set()
            if timer is not None:
                timer.cancel()
            if blocker is not None:
                await blocker
            if not pending.done():
                pending.cancel()
                with suppress(asyncio.CancelledError):
                    await pending
            monkeypatch.setattr(owner, "_submit_work", original_submit)
        assert len(native) == 1
        assert native[0].done()
        assert not native[0].cancelled()
        if late_failure:
            assert native[0].exception() is late_error
            assert caught.value.__cause__ is late_error
        elif stage == "queued" and interruption == "timeout":
            assert isinstance(native[0].exception(), TimeoutError)
            assert caught.value.__cause__ is native[0].exception()
        else:
            receipt = native[0].result()
            assert isinstance(receipt, AccountAuditCut)
            assert receipt.sequence > 0
        verified = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
        writes = owner.call(
            lambda writer: writer.query(
                "SELECT seq,row_hash FROM audit_log WHERE action='ACCOUNT_STATEMENT_EXPORTED'"
            )
        )
        if late_failure or (stage == "queued" and interruption == "timeout"):
            assert writes == []
        else:
            assert writes == [(verified.sequence, verified.row_hash)]
            assert verified.sequence == native[0].result().sequence

    asyncio.run(scenario())
