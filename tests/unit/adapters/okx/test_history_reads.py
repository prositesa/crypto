"""Native OKX history/ledger completion and financial conservation controls."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, Inexact, localcontext
from typing import TYPE_CHECKING

import pytest

from tests.unit.adapters.gate_face_support import OKX, key, scope
from tests.unit.adapters.read_support import okx_data
from trader.adapters.base.gate_read import ReadRequest
from trader.adapters.okx.recon_reads import (
    ALGO_ORD_TYPES,
    ALGOS_HISTORY,
    BILLS_HISTORY,
    FILLS_HISTORY,
    HISTORY_STATES,
    ORDERS_HISTORY,
    ORDERS_RECENT_HISTORY,
    UNFILLED_CANCEL_RETENTION_MS,
    OkxReconReads,
)
from trader.recon.recovery import IncomeClass, classify_income
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import AlgoStatus, OrderStatus
from trader_domain.guard_wire import GateOutcome, GateOutcomeKind, SentAnswer
from trader_domain.outcomes import OutcomeClass

if TYPE_CHECKING:
    from trader_domain.venue_models import VenueResult

DEADLINE = 10**15
START = 1_790_000_000_000
END = START + 1000


@dataclass
class Reader:
    handler: Callable[[ReadRequest], object]
    calls: list[ReadRequest] = field(default_factory=list)
    deadlines: list[int] = field(default_factory=list)

    async def read(self, request: ReadRequest, *, deadline_ns: int) -> GateOutcome:
        self.calls.append(request)
        self.deadlines.append(deadline_ns)
        return GateOutcome(
            request_id=request.request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(
                status=200, rate_headers={}, body=json.dumps(self.handler(request)), sign_ts=1
            ),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )


def bill(identifier: str = "b1", **changes: object) -> dict[str, object]:
    return {
        "billId": identifier,
        "ccy": "USDT",
        "ts": str(START),
        "instType": "SWAP",
        "instId": "BTC-USDT-SWAP",
        "type": "2",
        "subType": "5",
        "balChg": "4.9",
        "pnl": "5",
        "fee": "-0.1",
    } | changes


def order(identifier: str = "o1", **changes: object) -> dict[str, object]:
    return {
        "ordId": identifier,
        "instType": "SWAP",
        "instId": "BTC-USDT-SWAP",
        "clOrdId": "",
        "ordType": "limit",
        "side": "buy",
        "state": "filled",
        "sz": "2",
        "accFillSz": "2",
        "px": "100",
        "avgPx": "100",
        "reduceOnly": "false",
        "uTime": str(END),
        "cTime": str(START),
    } | changes


def fill(identifier: str = "f1", **changes: object) -> dict[str, object]:
    return {
        "billId": identifier,
        "instType": "SWAP",
        "instId": "BTC-USDT-SWAP",
        "tradeId": identifier,
        "ordId": "o1",
        "clOrdId": "",
        "side": "buy",
        "fillSz": "1",
        "fillPx": "100",
        "fillTime": str(START),
        "ts": str(END + 100),
        "fee": "-0.1",
        "feeCcy": "USDT",
        "fillPnl": "0",
    } | changes


def algo(kind: str, state: str, **changes: object) -> dict[str, object]:
    return {
        "algoId": f"{kind}-{state}",
        "algoClOrdId": "",
        "instType": "SWAP",
        "instId": "BTC-USDT-SWAP",
        "ordType": kind,
        "state": state,
        "side": "sell",
        "sz": "2",
        "slTriggerPx": "90",
        "slTriggerPxType": "mark",
        "tpTriggerPx": "",
        "reduceOnly": "true",
        "cTime": str(START),
        "uTime": str(END),
    } | changes


def reads(reader: Reader | None) -> OkxReconReads:
    clock = ManualClock(END * 1_000_000)
    return OkxReconReads(scope(OKX), reader, clock=clock, history_utc_ns=clock.now_utc_ns)


def test_bill_components_conserve_cash_and_keep_signed_rebate_and_funding() -> None:
    data = [
        bill(),
        bill("fund", type="8", subType="173", pnl="-0.2", fee="0", balChg="-0.2"),
        bill("rebate", pnl="0", fee="0.03", balChg="0.03"),
        bill(
            "deposit",
            type="1",
            subType="1",
            instType="",
            instId="",
            balChg="100",
            pnl="0",
            fee="0",
            ccy="USDC",
        ),
    ]
    reader = Reader(lambda _request: okx_data(data))
    result = asyncio.run(reads(reader).income_window(START, END, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    amounts = {(row.transaction_id, row.income_type): row.amount for row in result.snapshot}
    assert amounts[("b1:REALIZED_PNL", "REALIZED_PNL")] == Decimal(5)
    assert amounts[("b1:COMMISSION", "COMMISSION")] == Decimal("-0.1")
    assert amounts[("rebate:COMMISSION", "COMMISSION")] == Decimal("0.03")
    assert amounts[("fund:FUNDING_FEE", "FUNDING_FEE")] == Decimal("-0.2")
    assert sum((row.amount for row in result.snapshot), Decimal(0)) == Decimal("104.73")
    assert len({row.transaction_id for row in result.snapshot}) == len(result.snapshot)
    assert all(
        classify_income(row.income_type) is not IncomeClass.UNKNOWN for row in result.snapshot
    )
    assert reader.calls[0].target == BILLS_HISTORY
    assert "instType" not in reader.calls[0].params


def test_unknown_bill_type_is_not_guessed_as_trading_profit_or_transfer() -> None:
    reader = Reader(lambda _request: okx_data([bill(type="999", subType="future", balChg="2")]))
    result = asyncio.run(reads(reader).income_window(START, END, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert result.snapshot[0].amount == Decimal(2)
    assert classify_income(result.snapshot[0].income_type) is IncomeClass.UNKNOWN


def test_inconsistent_bill_component_sum_is_unknown_not_partial_financial_data() -> None:
    reader = Reader(lambda _request: okx_data([bill(balChg="8")]))
    result = asyncio.run(reads(reader).income_window(START, END, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE


def test_bill_component_addition_is_exact_under_hostile_decimal_context() -> None:
    row = bill(pnl="123.123456789", fee="-0.000000001", balChg="123.123456788")
    reader = Reader(lambda _request: okx_data([row]))
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        result = asyncio.run(reads(reader).income_window(START, END, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert {(item.income_type, item.amount) for item in result.snapshot} == {
        ("REALIZED_PNL", Decimal("123.123456789")),
        ("COMMISSION", Decimal("-0.000000001")),
    }


def test_income_pages_keep_original_deadline_and_do_not_double_count_overlap() -> None:
    pages = {"": [bill(str(n)) for n in range(100)], "99": [bill("99"), bill("100")]}
    reader = Reader(lambda request: okx_data(pages[request.params.get("after", "")]))
    result = asyncio.run(reads(reader).income_window(START, END, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert len(result.snapshot) == 202
    assert reader.deadlines == [DEADLINE, DEADLINE]


def test_repeated_full_page_or_conflicting_same_bill_id_never_claims_completion() -> None:
    full = [bill(str(n)) for n in range(100)]

    def reader_for(page: list[dict[str, object]]) -> Reader:
        return Reader(lambda request: okx_data(full if "after" not in request.params else page))

    for later in (full, [bill("0", fee="-1", balChg="4")]):
        reader = reader_for(later)
        result = asyncio.run(reads(reader).income_window(START, END, deadline_ns=DEADLINE))
        assert result.snapshot is None
        assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert len(reader.calls) <= 2


def test_older_fills_page_bill_ids_but_filter_actual_fill_time() -> None:
    reader = Reader(lambda _request: okx_data([fill(), fill("outside", fillTime=str(START - 1))]))
    result = asyncio.run(
        reads(reader).fills_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE)
    )
    assert result.snapshot is not None
    assert len(result.snapshot) == 1
    assert result.snapshot[0].event_time_ms == START
    assert result.snapshot[0].commission == Decimal("-0.1")
    assert reader.calls[0].target == FILLS_HISTORY
    assert "begin" not in reader.calls[0].params
    assert "end" not in reader.calls[0].params


def test_normal_history_and_algo_history_are_distinct_native_stores() -> None:
    def handler(request: ReadRequest) -> object:
        if request.target in {ORDERS_HISTORY, ORDERS_RECENT_HISTORY}:
            return okx_data([order()])
        assert request.target == ALGOS_HISTORY
        return okx_data([algo(request.params["ordType"], request.params["state"])])

    reader = Reader(handler)
    face = reads(reader)
    normal = asyncio.run(face.orders_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE))
    conditional = asyncio.run(face.algos_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE))
    assert normal.snapshot is not None
    assert normal.snapshot[0].status is OrderStatus.FILLED
    assert conditional.snapshot is not None
    assert len(conditional.snapshot) == 12
    assert {row.status for row in conditional.snapshot} == {
        AlgoStatus.FINISHED,
        AlgoStatus.CANCELED,
        AlgoStatus.REJECTED,
    }
    assert {
        (request.params["ordType"], request.params["state"])
        for request in reader.calls
        if request.target == ALGOS_HISTORY
    } == {(kind, state) for kind in ALGO_ORD_TYPES for state in HISTORY_STATES}
    assert all(
        "begin" not in request.params and "end" not in request.params
        for request in reader.calls
        if request.target == ALGOS_HISTORY
    )
    assert set(reader.deadlines) == {DEADLINE}


def test_recent_zero_fill_cancellation_is_not_lost_from_the_archive_join() -> None:
    canceled = order("cancel", state="canceled", accFillSz="0", cTime="1", uTime=str(START + 1))
    reader = Reader(
        lambda request: okx_data([canceled] if request.target == ORDERS_RECENT_HISTORY else [])
    )
    result = asyncio.run(
        reads(reader).orders_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE)
    )
    assert result.snapshot is not None
    assert len(result.snapshot) == 1
    assert result.snapshot[0].status is OrderStatus.CANCELED
    assert result.snapshot[0].executed_quantity == 0
    assert [request.target for request in reader.calls] == [ORDERS_RECENT_HISTORY, ORDERS_HISTORY]
    assert reader.deadlines == [DEADLINE, DEADLINE]
    assert all(
        "begin" not in request.params and "end" not in request.params for request in reader.calls
    )


@pytest.mark.parametrize("conflicting", [False, True])
def test_joined_history_deduplicates_overlap_but_never_conflicting_order_facts(
    *, conflicting: bool
) -> None:
    recent = order()
    archive = order(sz="3") if conflicting else order()
    reader = Reader(
        lambda request: okx_data([recent if request.target == ORDERS_RECENT_HISTORY else archive])
    )
    result = asyncio.run(
        reads(reader).orders_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE)
    )
    if conflicting:
        assert result.snapshot is None
        assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
    else:
        assert result.snapshot is not None
        assert len(result.snapshot) == 1


@pytest.mark.parametrize(
    ("now_ms", "since_ms", "until_ms"),
    [
        (END + UNFILLED_CANCEL_RETENTION_MS, START, END),
        (END, END - UNFILLED_CANCEL_RETENTION_MS, END),
        (END, START, END + 1),
        (END, END + 1, None),
    ],
)
def test_an_old_or_future_window_is_not_certified_even_when_the_archive_is_empty(
    now_ms: int, since_ms: int, until_ms: int | None
) -> None:
    reader = Reader(lambda _request: okx_data([]))
    clock = ManualClock(now_ms * 1_000_000)
    face = OkxReconReads(scope(OKX), reader, clock=clock, history_utc_ns=clock.now_utc_ns)
    result = asyncio.run(
        face.orders_since(key(OKX), since_ms, until_ms=until_ms, deadline_ns=DEADLINE)
    )
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert reader.calls == []


def test_raw_host_clock_does_not_stand_in_for_corrected_exchange_retention_time() -> None:
    reader = Reader(lambda _request: okx_data([]))
    raw = ManualClock((END - 60_000) * 1_000_000)
    missing = OkxReconReads(scope(OKX), reader, clock=raw)
    result = asyncio.run(missing.orders_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert reader.calls == []
    corrected = ManualClock(END * 1_000_000)
    available = OkxReconReads(scope(OKX), reader, clock=raw, history_utc_ns=corrected.now_utc_ns)
    result = asyncio.run(
        available.orders_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE)
    )
    assert result.snapshot == ()


def test_startup_binding_accepts_the_same_corrected_producer_and_rejects_replacement() -> None:
    reader = Reader(lambda _request: okx_data([]))
    clock = ManualClock(END * 1_000_000)
    face = OkxReconReads(scope(OKX), reader, clock=clock)
    face.bind_history_utc_ns(clock.now_utc_ns)
    face.bind_history_utc_ns(clock.now_utc_ns)
    with pytest.raises(ValueError, match="already bound"):
        face.bind_history_utc_ns(ManualClock(END * 1_000_000).now_utc_ns)
    result = asyncio.run(face.orders_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE))
    assert result.snapshot == ()


def test_unavailable_corrected_exchange_time_does_not_certify_empty_history() -> None:
    reader = Reader(lambda _request: okx_data([]))
    face = OkxReconReads(scope(OKX), reader, history_utc_ns=lambda: None)
    result = asyncio.run(face.orders_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert reader.calls == []


def test_retention_is_rechecked_after_all_pages_with_the_same_original_deadline() -> None:
    clock = ManualClock(END * 1_000_000)

    def handler(request: ReadRequest) -> object:
        if request.target == ORDERS_HISTORY:
            clock.advance_ns(UNFILLED_CANCEL_RETENTION_MS * 1_000_000)
        return okx_data([])

    reader = Reader(handler)
    face = OkxReconReads(scope(OKX), reader, clock=clock, history_utc_ns=clock.now_utc_ns)
    result = asyncio.run(face.orders_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert reader.deadlines == [DEADLINE, DEADLINE]


@pytest.mark.parametrize("failed", [ORDERS_RECENT_HISTORY, ORDERS_HISTORY])
def test_one_failed_normal_history_store_never_returns_a_partial_success(failed: str) -> None:
    reader = Reader(
        lambda request: okx_data([], code="50013") if request.target == failed else okx_data([])
    )
    result = asyncio.run(
        reads(reader).orders_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE)
    )
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.RETRYABLE_FAILURE


def test_one_failed_algo_partition_invalidates_the_whole_history() -> None:
    reader = Reader(
        lambda request: (
            okx_data([], code="50013") if request.params["ordType"] == "oco" else okx_data([])
        )
    )
    result = asyncio.run(
        reads(reader).algos_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE)
    )
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.RETRYABLE_FAILURE


@pytest.mark.parametrize("operation", ["income", "orders", "algos", "fills"])
def test_invalid_window_sends_nothing(operation: str) -> None:
    reader = Reader(lambda _request: okx_data([]))
    face = reads(reader)
    result: VenueResult[object]
    if operation == "income":
        result = asyncio.run(face.income_window(END, START, deadline_ns=DEADLINE))
    else:
        method = {
            "orders": face.orders_since,
            "algos": face.algos_since,
            "fills": face.fills_since,
        }[operation]
        result = asyncio.run(method(key(OKX), END, until_ms=START, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert reader.calls == []


def test_no_reader_and_unimplemented_protocol_operation_remain_unknown() -> None:
    face = reads(None)
    result = asyncio.run(face.income_window(START, END, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    missing = asyncio.run(
        face.liquidations_since(key(OKX), START, until_ms=END, deadline_ns=DEADLINE)
    )
    assert missing.snapshot is None
    assert missing.outcome.rule == "read:not_built"
