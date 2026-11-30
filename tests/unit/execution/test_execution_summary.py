"""Real Store snapshots; synthetic order/fill data, no venue or trading authority."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from decimal import Context, Decimal, Inexact, localcontext
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e11_support import Vacant
from tests.unit.execution.test_engine import BOOT, DEADLINE, TIMING, Orders, engine_rig
from tests.unit.risk.input_support import make_reservation
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.execution.engine import ExecEngine, ExecStatus
from trader.execution.summary import ExecutionSummary, NativeExecutionSummaries, summarize
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import paper_database_settings
from trader.store.repos.base import RepositoryError, effect_hash, insert_pending, record_plain
from trader.store.repos.execution_summary import ExecutionSummaryRepository
from trader.store.repos.models import ROW_TABLES, FillRow, OrderRow, PaperFillRow, PaperOrderRow
from trader.store.repos.reservations import ReservationRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationSpec, empty_ledger, reserve
from trader_domain.venues import InstrumentKey

D = Decimal
VENUES = (
    (ContractVenue.USD_M, "BTCUSDT"),
    (ContractVenue.BYBIT_LINEAR, "BTCUSDT"),
    (ContractVenue.OKX_SWAP, "BTC-USDT-SWAP"),
    (ContractVenue.KRAKEN_PF, "PF_XBTUSD"),
)


def _insert(
    writer: WriterConnection,
    owner: WriterThread,
    row: FillRow | OrderRow | PaperFillRow | PaperOrderRow,
) -> None:
    payload = {
        "table": ROW_TABLES[type(row)][0],
        "after": record_plain(row),
        "effect_hash": effect_hash(row),
    }
    sequence = (
        AuditLog(writer, owner.clock)
        .append_pending(
            "EXECUTION_SUMMARY_FIXTURE",
            payload,
            AuditContext("TEST", "execution.summary", row.book),
        )
        .sequence
    )
    insert_pending(writer, row, sequence)


@contextmanager
def stored_summary(
    path: Path,
    segment: ContractVenue,
    symbol: str,
    book: RiskBook,
) -> Iterator[tuple[ExecutionSummaryRepository, WriterThread, str, InstrumentKey]]:
    clock = ManualClock(0, 0)
    core = WriterThread(
        core_database_settings(path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    paper = None
    try:
        if book is not RiskBook.LIVE:
            paper = WriterThread(
                paper_database_settings(path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
            )
        owner = core if paper is None else paper
        view = make_reservation(book=book, venue=segment, symbol=symbol, quantity=D(2))
        ledger = reserve(
            empty_ledger(book),
            ReservationSpec(view, RiskScope.of_venue(view.key.venue)),
        ).ledger
        ReservationRepository(core).keep(ledger, expected_revision=None)
        order_type = OrderRow if paper is None else PaperOrderRow
        fill_type = FillRow if paper is None else PaperFillRow
        key = view.key
        prefix = "entL00" if book is RiskBook.LIVE else "entP00"
        first = order_type(
            client_id=prefix + "0" * 26,
            intent_id=view.intent_id,
            order_id="old-child",
            kind="ORDER",
            side="BUY",
            qty=D(2),
            reduce_only=False,
            state="CANCELED",
            pending_op="NONE",
            cum_qty=D("0.4"),
            origin="AI",
            purpose="PRIMARY",
            attempt=0,
            book=book,
            venue_id=key.venue,
            venue=segment,
            symbol=symbol,
            family=ContractFamily.CRYPTO_PERPETUAL,
            reservation_id=view.reservation_id,
            journal_source="DB",
            ts_utc_ns=0,
        )
        second = order_type.model_validate(
            {
                **vars(first),
                "client_id": prefix + "1" * 26,
                "order_id": "replacement-child",
                "qty": D("1.6"),
                "cum_qty": D("1.6"),
                "state": "FILLED",
            },
            strict=True,
        )
        fills = []
        for identity, child, quantity, price, fee, asset in (
            ("f-1", first, "0.4", "100", "0.04", "USDT"),
            ("f-2", second, "1", "101", "-0.01", "USDT"),
            ("f-3", second, "0.6", "102", "0.06", "USDC"),
        ):
            assert child.order_id is not None
            fill = fill_type(
                book=book,
                venue_id=key.venue,
                venue=segment,
                symbol=symbol,
                trade_id=identity,
                order_id=child.order_id,
                client_id=child.client_id,
                side="BUY",
                qty=D(quantity),
                price=D(price),
                commission=(
                    D(fee).copy_negate()
                    if book is RiskBook.LIVE and segment is ContractVenue.OKX_SWAP
                    else D(fee)
                ),
                commission_asset=asset,
                event_time_ms=1,
                ownership="OWN",
                ts_utc_ns=0,
            )
            fills.append(fill)

        def commit(writer: WriterConnection) -> None:
            with writer.transaction():
                for row in (first, second, *fills):
                    _insert(writer, owner, row)

        owner.call(commit)
        repository = ExecutionSummaryRepository(
            core, paper_owner=paper, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        yield repository, owner, view.intent_id, key
    finally:
        if paper is not None:
            paper.close()
        core.close()


def test_execution_summary_pins_its_subject_constants() -> None:
    assert RiskBook.LIVE.value == "LIVE"
    assert RiskBook.PAPER.value == "PAPER"


@pytest.mark.parametrize(("segment", "symbol"), VENUES)
@pytest.mark.parametrize("book", [RiskBook.LIVE, RiskBook.PAPER])
def test_all_venues_keep_retired_children_and_currency_rebates(
    tmp_path: Path,
    segment: ContractVenue,
    symbol: str,
    book: RiskBook,
) -> None:
    with stored_summary(tmp_path, segment, symbol, book) as (repository, owner, intent_id, key):
        before = owner.call(lambda writer: writer.query("SELECT MAX(seq) FROM audit_log"))
        native_rows = asyncio.run(repository.read(intent_id, book, key))
        native_fees = {fill.trade_id: fill.commission for fill in native_rows.fills}
        expected_raw = {"f-1": D("0.04"), "f-2": D("-0.01"), "f-3": D("0.06")}
        if book is RiskBook.LIVE and segment is ContractVenue.OKX_SWAP:
            expected_raw = {name: amount.copy_negate() for name, amount in expected_raw.items()}
        assert native_fees == expected_raw
        result = asyncio.run(
            NativeExecutionSummaries(repository).read_summary(intent_id, book, key),
        )
        assert result.confirmed_filled_quantity == D(2)
        assert result.weighted_average_price == D("101.1")
        assert {fee.asset: fee.amount for fee in result.fees} == {
            "USDT": D("0.03"),
            "USDC": D("0.06"),
        }
        assert result.fees_complete
        assert result.fee_convention == "COST_POSITIVE"
        assert {fill.trade_id: fill.commission for fill in native_rows.fills} == native_fees
        assert {child.state for child in result.children} == {"CANCELED", "FILLED"}
        assert {child.order_id for child in result.children} == {"old-child", "replacement-child"}
        assert result.quantity_unit is (
            QuantityUnit.CONTRACT_LINEAR if segment is ContractVenue.OKX_SWAP else QuantityUnit.BASE
        )
        assert owner.call(lambda writer: writer.query("SELECT MAX(seq) FROM audit_log")) == before
        if book is RiskBook.LIVE:
            assert result.requested_quantity == D(2)  # Never 3.6, the overlapping child quantities.
            assert result.remaining_quantity == 0
            assert result.completion_fraction == 1
            assert result.incomplete_reasons == ()
        else:
            # Do not combine paper.db fills and a different core.db reservation cut.
            assert result.requested_quantity is result.remaining_quantity is None
            assert result.incomplete_reasons == ("MISSING_OR_AMBIGUOUS_APPROVED_QUANTITY",)


def test_report_math_ignores_ambient_precision_and_keeps_unknown_fees(tmp_path: Path) -> None:
    with stored_summary(tmp_path, *VENUES[0], RiskBook.LIVE) as (repository, _, intent_id, key):
        rows = asyncio.run(repository.read(intent_id, RiskBook.LIVE, key))
        unknown_fee = rows.fills[0].model_copy(update={"commission": None})
        rows = replace(rows, fills=(unknown_fee, *rows.fills[1:]))
        with localcontext(Context(prec=2, traps=[Inexact])):
            result = summarize(rows)
        assert result.confirmed_filled_quantity == 2
        assert result.weighted_average_price == D("101.1")
        assert not result.fees_complete
        assert "FEE_CURRENCY_OR_AMOUNT_UNKNOWN" in result.incomplete_reasons
        assert {fee.asset: fee.amount for fee in result.fees}["USDT"] == D("-0.01")


def test_missing_fill_history_is_never_replaced_by_order_cumulative(tmp_path: Path) -> None:
    with stored_summary(tmp_path, *VENUES[0], RiskBook.LIVE) as (repository, _, intent_id, key):
        rows = asyncio.run(repository.read(intent_id, RiskBook.LIVE, key))
        result = summarize(replace(rows, fills=rows.fills[:1]))
        assert result.confirmed_filled_quantity == D("0.4")
        assert result.remaining_quantity is result.completion_fraction is None
        assert result.weighted_average_price is None
        assert "FILL_HISTORY_INCOMPLETE" in result.incomplete_reasons
        assert not result.fees_complete


def test_read_limit_refuses_instead_of_silently_dropping_a_retired_child(tmp_path: Path) -> None:
    with stored_summary(tmp_path, *VENUES[0], RiskBook.LIVE) as (_, owner, intent_id, key):
        repository = ExecutionSummaryRepository(
            owner,
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            max_rows=1,
        )
        with pytest.raises(RepositoryError, match="EXECUTION_SUMMARY_ROW_LIMIT_EXCEEDED"):
            asyncio.run(repository.read(intent_id, RiskBook.LIVE, key))


@pytest.mark.parametrize("read_fails", [False, True])
def test_real_submit_report_reads_after_unlock_and_never_changes_committed_status(
    tmp_path: Path,
    read_fails: bool,
) -> None:
    with engine_rig(tmp_path) as rig:
        source = NativeExecutionSummaries(
            ExecutionSummaryRepository(
                rig.runtime.journal.owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )
        )

        class ObservedSource:
            async def read_summary(
                self,
                intent_id: str,
                book: RiskBook,
                key: InstrumentKey,
            ) -> ExecutionSummary:
                assert not any(lock.locked() for lock in engine._locks.values())
                if read_fails:
                    raise RuntimeError("measured synthetic report-read failure")
                return await source.read_summary(intent_id, book, key)

        engine = ExecEngine(
            clock=rig.clock,
            journal=rig.runtime.journal,
            writes=rig.face,
            rows=WRITE_TABLE,
            admission=rig.admission,
            plans=rig.plans,
            uncertainty=rig.uncertainty,
            orders=Orders(rig.runtime.journal, None),
            oms=rig.publisher,
            outcomes=rig.publisher,
            occupancy=Vacant(),
            intake=rig.intake,
            timing=TIMING,
            boot_id=BOOT,
            summaries=ObservedSource(),
        )
        result = asyncio.run(engine.submit(rig.intent, deadline_ns=DEADLINE))
        assert result.status is ExecStatus.UNKNOWN_OUTCOME
        assert result.order_state is None
        assert result.summary is not None
        assert result.summary.intent_id == rig.intent.intent_id
        if read_fails:
            assert result.summary.confirmed_filled_quantity is None
            assert result.summary.read_error_type == "RuntimeError"
        else:
            assert result.summary.confirmed_filled_quantity == 0
            assert result.summary.audit_sequence is not None
        assert rig.stored() is not None
