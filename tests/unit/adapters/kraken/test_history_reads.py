"""Authenticated PF ledger/history controls over the native GateReader seam."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, Inexact, localcontext

import pytest

from trader.adapters.base.gate_read import ReadRequest
from trader.adapters.kraken.history_parse import classify_kraken_history, decode_kraken_json
from trader.adapters.kraken.recon_reads import (
    ACCOUNT_LOG,
    EXECUTIONS,
    ORDERS,
    TRIGGERS,
    KrakenReconReads,
)
from trader.recon.recovery import IncomeClass, classify_income
from trader_domain.canonical_json import CanonicalJsonError
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import AlgoStatus, OrderStatus
from trader_domain.guard_wire import GateOutcome, GateOutcomeKind, SentAnswer
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueResult, VenueScope
from trader_domain.venues import InstrumentKey, VenueId

DEADLINE = 10**15
START = 1_790_000_000_000
END = START + 1000
ACCOUNT = "00000000-0000-4000-8000-000000000001"
KEY = InstrumentKey(ContractVenue.KRAKEN_PF, "PF_XBTUSD")
SCOPE = VenueScope(book=RiskBook.LIVE, venue_id=VenueId.KRAKEN, segment=ContractVenue.KRAKEN_PF)


@dataclass
class Reader:
    handler: Callable[[ReadRequest], object]
    calls: list[ReadRequest] = field(default_factory=list)
    deadlines: list[int] = field(default_factory=list)

    async def read(self, request: ReadRequest, *, deadline_ns: int) -> GateOutcome:
        self.calls.append(request)
        self.deadlines.append(deadline_ns)
        body = self.handler(request)
        text = body if isinstance(body, str) else json.dumps(body)
        return GateOutcome(
            request_id=request.request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(status=200, rate_headers={}, body=text, sign_ts=1),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )


def face(reader: Reader | None) -> KrakenReconReads:
    return KrakenReconReads(SCOPE, reader)


def fixed_reader(body: object) -> Reader:
    return Reader(lambda _request: body)


def logs(data: list[dict[str, object]]) -> dict[str, object]:
    return {"accountUid": ACCOUNT, "logs": data}


def elements(data: list[dict[str, object]], token: str | None = None) -> dict[str, object]:
    result: dict[str, object] = {"accountUid": ACCOUNT, "len": len(data), "elements": data}
    if token is not None:
        result["continuationToken"] = token
    return result


def cash(identifier: int = 1, **changes: object) -> dict[str, object]:
    return {
        "id": identifier,
        "booking_uid": "booking",
        "date": "2026-09-21T14:13:20.000Z",
        "asset": "usd",
        "contract": "pf_xbtusd",
        "margin_account": "flex",
        "info": "futures trade",
        "old_balance": "0.0077",
        "new_balance": "0",
        "realized_pnl": "-0.0042",
        "realized_funding": None,
        "fee": "0.0035",
    } | changes


def order(identifier: str = "o1", **changes: object) -> dict[str, object]:
    return {
        "uid": identifier,
        "accountUid": ACCOUNT,
        "tradeable": "PF_XBTUSD",
        "direction": "Buy",
        "quantity": "1",
        "filled": "0",
        "timestamp": START,
        "lastUpdateTimestamp": START,
        "limitPrice": "100",
        "orderType": "Limit",
        "clientId": "",
        "reduceOnly": False,
    } | changes


def event(
    identifier: str, name: str, payload: dict[str, object], stamp: int = START
) -> dict[str, object]:
    return {"uid": identifier, "timestamp": stamp, "event": {name: payload}}


def execution(identifier: str = "f1", **changes: object) -> dict[str, object]:
    trade: dict[str, object] = {
        "uid": identifier,
        "order": order(),
        "timestamp": START,
        "quantity": "0.25",
        "price": "100",
        "executionType": "maker",
        "orderData": {"fee": "-0.001", "realizedPnl": "0.2"},
    }
    trade.update(changes)
    return event(f"event-{identifier}", "execution", {"execution": trade})


def test_fractional_json_never_round_trips_through_float_and_rejects_bad_documents() -> None:
    value = decode_kraken_json(b'{"fee":0.0077,"amount":1e-7}')
    assert value == {"fee": Decimal("0.0077"), "amount": Decimal("0.0000001")}
    for text in (
        b'{"a":1,"a":2}',
        b'{"a":NaN}',
        b'{"a":1e999999}',
        b"[" * 33 + b"0" + b"]" * 33,
        b" " * 65537,
    ):
        with pytest.raises(CanonicalJsonError):
            decode_kraken_json(text)


def test_rate_and_auth_are_not_successful_history_data() -> None:
    assert classify_kraken_history(429, "not JSON").outcome_class is OutcomeClass.RATE_LIMITED
    assert classify_kraken_history(401, "not JSON").outcome_class is OutcomeClass.AUTH_OR_CLOCK
    assert (
        classify_kraken_history(
            200, '{"result":"error","error":"authenticationError"}'
        ).outcome_class
        is OutcomeClass.AUTH_OR_CLOCK
    )
    assert (
        classify_kraken_history(200, '{"accountUid":"a","error":{},"logs":[]}').outcome_class
        is OutcomeClass.INDETERMINATE
    )


def test_cash_components_conserve_balance_and_skip_position_size_legs() -> None:
    # Actual JSON numeric tokens, not only the decimal strings of the other venues.
    data = [
        cash(old_balance=0.0077, new_balance=0, realized_pnl=-0.0042, fee=0.0035),
        cash(
            2, asset="pf_xbtusd", old_balance="0", new_balance="0.25", realized_pnl=None, fee=None
        ),
    ]
    reader = Reader(lambda _request: logs(data))
    result = asyncio.run(face(reader).income_window(START, END, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert len(result.snapshot) == 2
    assert {(row.income_type, row.amount) for row in result.snapshot} == {
        ("REALIZED_PNL", Decimal("-0.0042")),
        ("COMMISSION", Decimal("-0.0035")),
    }
    assert sum((row.amount for row in result.snapshot), Decimal(0)) == Decimal("-0.0077")
    assert all(row.asset == "USD" for row in result.snapshot)
    assert reader.calls[0].target == ACCOUNT_LOG
    assert reader.calls[0].params == {
        "since": str(START),
        "before": str(END + 1),
        "sort": "asc",
        "count": "25",
    }


def test_funding_rebate_and_transfer_keep_economic_class_without_double_counting() -> None:
    data = [
        cash(
            info="funding rate change",
            old_balance="1",
            new_balance="0.9998",
            realized_pnl=None,
            realized_funding="-0.0002",
            fee="0",
        ),
        cash(2, old_balance="1", new_balance="1.1", realized_pnl="0", fee="-0.1"),
        cash(
            3,
            info="deposit",
            contract=None,
            asset="usdt",
            old_balance="0",
            new_balance="100",
            realized_pnl=None,
            fee=None,
        ),
    ]
    result = asyncio.run(
        face(Reader(lambda _request: logs(data))).income_window(START, END, deadline_ns=DEADLINE)
    )
    assert result.snapshot is not None
    assert any(
        row.income_type == "FUNDING_FEE" and row.amount == Decimal("-0.0002")
        for row in result.snapshot
    )
    assert any(
        row.income_type == "COMMISSION" and row.amount == Decimal("0.1") for row in result.snapshot
    )
    deposit = next(row for row in result.snapshot if row.income_type == "TRANSFER")
    assert deposit.asset == "USDT"
    assert deposit.amount == 100
    assert all(
        classify_income(row.income_type) is not IncomeClass.UNKNOWN for row in result.snapshot
    )


def test_unknown_log_info_is_preserved_without_guessing_a_flow() -> None:
    result = asyncio.run(
        face(
            Reader(
                lambda _request: logs(
                    [cash(info="future adjustment", old_balance="0", new_balance="3")]
                )
            )
        ).income_window(START, END, deadline_ns=DEADLINE)
    )
    assert result.snapshot is not None
    assert result.snapshot[0].amount == 3
    assert classify_income(result.snapshot[0].income_type) is IncomeClass.UNKNOWN


def test_missing_or_inconsistent_cash_fields_never_become_zero_defaults() -> None:
    for row in (cash(old_balance=None), cash(new_balance="1")):
        result = asyncio.run(
            face(fixed_reader(logs([row]))).income_window(START, END, deadline_ns=DEADLINE)
        )
        assert result.snapshot is None
        assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        pytest.param(
            {
                "info": "deposit",
                "contract": None,
                "old_balance": "1000",
                "new_balance": "1123.123456789",
                "realized_pnl": None,
                "fee": None,
            },
            {("TRANSFER", Decimal("123.123456789"))},
            id="balance-subtraction",
        ),
        pytest.param(
            {
                "old_balance": "0",
                "new_balance": "1",
                "realized_pnl": "1.123456789",
                "fee": "0.123456789",
            },
            {
                ("REALIZED_PNL", Decimal("1.123456789")),
                ("COMMISSION", Decimal("-0.123456789")),
            },
            id="fee-negation",
        ),
        pytest.param(
            {
                "old_balance": "0",
                "new_balance": "1",
                "realized_pnl": "1.123456789",
                "realized_funding": "-0.123456789",
                "fee": "0",
            },
            {
                ("REALIZED_PNL", Decimal("1.123456789")),
                ("FUNDING_FEE", Decimal("-0.123456789")),
                ("COMMISSION", Decimal(0)),
            },
            id="component-sum",
        ),
    ],
)
def test_ledger_arithmetic_is_exact_under_hostile_decimal_context(
    changes: dict[str, object], expected: set[tuple[str, Decimal]]
) -> None:
    reader = Reader(lambda _request: logs([cash() | changes]))
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        result = asyncio.run(face(reader).income_window(START, END, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert {(item.income_type, item.amount) for item in result.snapshot} == expected


def test_ledger_pages_advance_raw_ids_past_position_legs_with_original_deadline() -> None:
    page = [
        cash(n, asset="pf_xbtusd", old_balance="0", new_balance="1", fee=None) for n in range(1, 26)
    ]
    reader = Reader(lambda request: logs(page if "from" not in request.params else [cash(26)]))
    result = asyncio.run(face(reader).income_window(START, END, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert len(result.snapshot) == 2
    assert reader.calls[1].params["from"] == "26"
    assert reader.deadlines == [DEADLINE, DEADLINE]


def test_repeated_ledger_page_or_changed_account_stays_unknown() -> None:
    full = [cash(n) for n in range(1, 26)]
    reader = Reader(lambda _request: logs(full))
    result = asyncio.run(face(reader).income_window(START, END, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert len(reader.calls) == 2
    reader = Reader(
        lambda request: (
            logs(full) if "from" not in request.params else {"accountUid": "other", "logs": []}
        )
    )
    result = asyncio.run(face(reader).income_window(START, END, deadline_ns=DEADLINE))
    assert result.snapshot is None


def test_execution_history_returns_real_id_side_and_signed_native_fee() -> None:
    reader = Reader(lambda _request: elements([execution()]))
    result = asyncio.run(face(reader).fills_since(KEY, START, until_ms=END, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert len(result.snapshot) == 1
    row = result.snapshot[0]
    assert row.trade_id == "f1"
    assert row.order_id == "o1"
    assert row.quantity == Decimal("0.25")
    assert row.commission == Decimal("-0.001")
    assert row.realized_pnl == Decimal("0.2")
    assert reader.calls[0].target == EXECUTIONS


def test_filled_history_quantity_is_remaining_plus_actual_filled_quantity() -> None:
    filled = order(quantity="0", filled="0.25", lastUpdateTimestamp=END)
    reader = Reader(
        lambda _request: elements([event("e1", "OrderUpdated", {"newOrder": filled}, END)])
    )
    result = asyncio.run(face(reader).orders_since(KEY, START, until_ms=END, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert result.snapshot[0].status is OrderStatus.FILLED
    assert result.snapshot[0].quantity == result.snapshot[0].executed_quantity == Decimal("0.25")


def test_remaining_plus_filled_is_exact_under_hostile_decimal_context() -> None:
    updated = order(quantity="0.123456789", filled="0.000000001", lastUpdateTimestamp=END)
    reader = Reader(
        lambda _request: elements([event("e1", "OrderUpdated", {"newOrder": updated}, END)])
    )
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        result = asyncio.run(
            face(reader).orders_since(KEY, START, until_ms=END, deadline_ns=DEADLINE)
        )
    assert result.snapshot is not None
    assert result.snapshot[0].quantity == Decimal("0.123456790")
    assert result.snapshot[0].executed_quantity == Decimal("0.000000001")


def test_trigger_history_is_its_actual_store_with_no_invented_child_order() -> None:
    trigger = order(
        orderType="Stop",
        direction="Sell",
        limitPrice="0",
        reduceOnly=True,
        triggerOptions={
            "triggerPrice": "90",
            "triggerSignal": "MarkPrice",
            "limitPriceOffset": None,
        },
    )
    data = [event("t1", "OrderTriggerActivated", {"order": trigger})]
    reader = Reader(lambda _request: elements(data))
    result = asyncio.run(face(reader).algos_since(KEY, START, until_ms=END, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert result.snapshot[0].status is AlgoStatus.TRIGGERED
    assert result.snapshot[0].child_order_id is None
    assert reader.calls[0].target == TRIGGERS


def test_newest_actual_order_event_wins_without_creating_a_fill() -> None:
    placed = event("placed", "OrderPlaced", {"order": order()})
    canceled = event("canceled", "OrderCancelled", {"order": order(lastUpdateTimestamp=END)}, END)
    reader = Reader(lambda _request: elements([placed, canceled]))
    result = asyncio.run(face(reader).orders_since(KEY, START, until_ms=END, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert len(result.snapshot) == 1
    assert result.snapshot[0].status is OrderStatus.CANCELED
    assert result.snapshot[0].executed_quantity == 0
    assert reader.calls[0].target == ORDERS


def test_history_cursor_conflicts_missing_cursor_or_failures_never_claim_completion() -> None:
    page = [execution(str(n)) for n in range(25)]
    for body in (elements(page), elements(page, "same")):
        reader = fixed_reader(body)
        result = asyncio.run(
            face(reader).fills_since(KEY, START, until_ms=END, deadline_ns=DEADLINE)
        )
        assert result.snapshot is None
        assert len(reader.calls) <= 2
    reader = Reader(
        lambda request: (
            elements([execution()], "next")
            if "continuation_token" not in request.params
            else {"result": "error", "error": "unavailable"}
        )
    )
    result = asyncio.run(face(reader).fills_since(KEY, START, until_ms=END, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert reader.deadlines == [DEADLINE, DEADLINE]


@pytest.mark.parametrize(
    "change",
    [
        {"direction": "Unknown"},
        {"tradeable": "PI_XBTUSD"},
        {"tradeable": "PF_ETHUSD"},
        {"accountUid": "other"},
    ],
)
def test_bad_or_foreign_execution_order_is_not_data(change: dict[str, object]) -> None:
    reader = Reader(lambda _request: elements([execution(order=order() | change)]))
    result = asyncio.run(face(reader).fills_since(KEY, START, until_ms=END, deadline_ns=DEADLINE))
    assert result.snapshot is None


def test_missing_bounded_end_or_reader_and_pending_operations_remain_unavailable() -> None:
    reader = Reader(lambda _request: elements([]))
    result: VenueResult[object] = asyncio.run(
        face(reader).fills_since(KEY, START, until_ms=None, deadline_ns=DEADLINE)
    )
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert reader.calls == []
    result = asyncio.run(face(None).income_window(START, END, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    result = asyncio.run(face(reader).working_algos(KEY, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert result.outcome.rule == "read:not_built"
