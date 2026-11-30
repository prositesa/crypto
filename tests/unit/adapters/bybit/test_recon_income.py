"""UTA ledger/window controls through the real unsigned GateReader seam.

All rows are synthetic documents shaped by Bybit's transaction-log response.
No account is contacted; monetary components are checked against explicit sums.
"""

import asyncio
from collections.abc import Mapping
from decimal import ROUND_UP, Context, Decimal, localcontext
from typing import Any

import pytest

from tests.unit.adapters.bybit.test_signed_reads import order_row, position_row, stop_row
from tests.unit.adapters.gate_face_support import BYBIT, key, scope
from tests.unit.adapters.read_support import LoopbackReader, bybit_list
from trader.adapters.base.gate_read import ReadRequest
from trader.adapters.bybit.recon_reads import (
    HISTORY,
    TRANSACTION_LOG,
    WINDOW_MS,
    BybitReconReads,
    fill_facts,
)
from trader.recon.recovery import IncomeClass, classify_income
from trader_domain.guard_wire import GateOutcome
from trader_domain.outcomes import OutcomeClass
from trader_domain.venues import InstrumentKey

NOW = 1_790_000_000_000
DEADLINE = 10**15


def transaction(**changes: object) -> dict[str, object]:
    return {
        "id": "ledger-funding-1",
        "type": "SETTLEMENT",
        "category": "linear",
        "symbol": "BTCUSDT",
        "currency": "USDT",
        "transactionTime": str(NOW),
        "funding": "-0.125",
        "fee": "0",
        "cashFlow": "0",
        "change": "-0.125",
        "bonusChange": "",
    } | changes


class DeadlineReader(LoopbackReader):
    async def read(self, request: ReadRequest, *, deadline_ns: int) -> GateOutcome:
        assert deadline_ns == DEADLINE
        return await super().read(request, deadline_ns=deadline_ns)


def ledger_gate(
    usdt: list[dict[str, object]], usdc: list[dict[str, object]] | None = None
) -> DeadlineReader:
    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        assert target == TRANSACTION_LOG
        assert params["accountType"] == "UNIFIED"
        assert "category" not in params  # Do not lose account-level transfers.
        return 200, bybit_list(usdt if params["currency"] == "USDT" else usdc or [])

    return DeadlineReader(handler)


def income(reader: LoopbackReader, start: int = NOW - 1, end: int = NOW + 1) -> Any:
    return asyncio.run(
        BybitReconReads(scope(BYBIT), reader).income_window(start, end, deadline_ns=DEADLINE)
    )


def test_settlement_separates_usdc_session_pnl_funding_and_fee_without_duplication() -> None:
    usdc = transaction(
        id="usdc-session",
        currency="USDC",
        symbol="BTCPERP",
        cashFlow="2.5",
        funding="-0.25",
        fee="0.1",
        change="2.15",
    )
    reader = ledger_gate([transaction()], [usdc])
    result = income(reader)
    assert result.snapshot is not None
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
    usdt_rows = [row for row in result.snapshot if row.asset == "USDT"]
    usdc_rows = [row for row in result.snapshot if row.asset == "USDC"]
    assert [(row.income_type, row.amount) for row in usdt_rows] == [
        ("FUNDING_FEE", Decimal("-0.125"))
    ]
    assert {row.income_type: row.amount for row in usdc_rows} == {
        "REALIZED_PNL": Decimal("2.5"),
        "FUNDING_FEE": Decimal("-0.25"),
        "COMMISSION": Decimal("-0.1"),
    }
    assert sum((row.amount for row in usdc_rows), Decimal(0)) == Decimal("2.15")
    assert {row.transaction_id for row in usdc_rows} == {"usdc-session"}
    assert len({(row.transaction_id, row.income_type) for row in result.snapshot}) == 4
    assert [request.params["currency"] for request in reader.calls] == ["USDT", "USDC"]
    assert reader.refused == []


@pytest.mark.parametrize(
    ("fee", "change", "expected"), [("0.02", "1.18", "-0.02"), ("-0.02", "1.22", "0.02")]
)
def test_trade_fee_has_the_documented_signed_cash_effect(
    fee: str, change: str, expected: str
) -> None:
    result = income(
        ledger_gate([transaction(type="TRADE", funding="", fee=fee, cashFlow="1.2", change=change)])
    )
    assert result.snapshot is not None
    assert {row.income_type: row.amount for row in result.snapshot} == {
        "REALIZED_PNL": Decimal("1.2"),
        "COMMISSION": Decimal(expected),
    }
    assert sum((row.amount for row in result.snapshot), Decimal(0)) == Decimal(change)


def test_ledger_arithmetic_ignores_a_hostile_global_decimal_context() -> None:
    row = transaction(
        cashFlow="1.23456789", funding="-0.00000001", fee="0.00000002", change="1.23456786"
    )
    with localcontext(Context(prec=5, rounding=ROUND_UP)):
        result = income(ledger_gate([row]))
    assert result.snapshot is not None
    assert {row.income_type: row.amount for row in result.snapshot} == {
        "REALIZED_PNL": Decimal("1.23456789"),
        "FUNDING_FEE": Decimal("-0.00000001"),
        "COMMISSION": Decimal("-0.00000002"),
    }


def test_all_zero_transaction_is_retained_with_its_original_identity() -> None:
    result = income(ledger_gate([transaction(funding="0", change="0")]))
    assert result.snapshot is not None
    assert [(row.transaction_id, row.income_type, row.amount) for row in result.snapshot] == [
        ("ledger-funding-1", "FUNDING_FEE", Decimal(0)),
    ]


@pytest.mark.parametrize(("kind", "amount"), [("TRANSFER_IN", "10"), ("TRANSFER_OUT", "-10")])
def test_account_transfers_are_flows_with_no_invented_instrument(kind: str, amount: str) -> None:
    result = income(
        ledger_gate(
            [
                transaction(
                    type=kind,
                    category="",
                    symbol="",
                    funding="",
                    fee="",
                    cashFlow=amount,
                    change=amount,
                )
            ]
        )
    )
    assert result.snapshot is not None
    (row,) = result.snapshot
    assert (row.income_type, row.amount, row.key) == ("TRANSFER", Decimal(amount), None)
    assert classify_income(row.income_type) is IncomeClass.FLOW


@pytest.mark.parametrize(
    "changes",
    [
        {"type": "AIRDROP"},
        {"type": "FUNDING_FEE"},
        {"category": "spot"},
        {"bonusChange": "1"},
        {"category": "inverse", "symbol": "BTCUSD"},
        {"symbol": "BTCUSDT-30JUN27"},
    ],
)
def test_unknown_or_non_perpetual_activity_stays_unclassified(changes: dict[str, object]) -> None:
    result = income(ledger_gate([transaction(**changes)]))
    assert result.snapshot is not None
    (row,) = result.snapshot
    assert row.transaction_id == "ledger-funding-1"
    assert row.amount == Decimal("-0.125")
    assert classify_income(row.income_type) is IncomeClass.UNKNOWN


@pytest.mark.parametrize(
    "changes",
    [
        {"change": "999"},
        {"funding": ""},
        {"fee": None},
        {"change": "NaN"},
        {"currency": "USDC"},
        {"transactionTime": str(NOW + 100)},
        {"id": ""},
    ],
)
def test_bad_or_foreign_ledger_row_never_returns_a_partial_snapshot(
    changes: dict[str, object],
) -> None:
    result = income(ledger_gate([transaction(), transaction(**({"id": "bad"} | changes))]))
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE


@pytest.mark.parametrize("conflict", [False, True])
def test_cursor_replay_is_deduplicated_but_conflicting_transaction_identity_is_unknown(
    conflict: bool,
) -> None:
    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        assert target == TRANSACTION_LOG
        if params["currency"] == "USDC":
            return 200, bybit_list([])
        if "cursor" not in params:
            return 200, bybit_list([transaction()], "page-2")
        row = transaction(funding="-0.25", change="-0.25") if conflict else transaction()
        return 200, bybit_list([row])

    reader = DeadlineReader(handler)
    result = income(reader)
    if conflict:
        assert result.snapshot is None
        assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
    else:
        assert result.snapshot is not None
        assert len(result.snapshot) == 1
        assert result.snapshot[0].amount == Decimal("-0.125")
    assert reader.refused == []
    assert [request.params.get("cursor") for request in reader.calls] == [None, "page-2", None]


def test_non_progressing_cursor_stops_without_retry_or_publishing_earlier_pages() -> None:
    reader = DeadlineReader(lambda _target, _params: (200, bybit_list([transaction()], "repeat")))
    result = income(reader)
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert len(reader.calls) == 2


def test_failure_of_second_asset_never_publishes_the_first_assets_facts() -> None:
    reader = DeadlineReader(
        lambda _target, params: (
            (200, bybit_list([transaction()]))
            if params["currency"] == "USDT"
            else (200, {"retCode": 10016, "result": {}})
        )
    )
    result = income(reader)
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.RETRYABLE_FAILURE


@pytest.mark.parametrize(("start", "end"), [(-1, 1), (2, 1), (0, WINDOW_MS + 1), (True, 2)])
def test_unserved_windows_send_nothing(start: int, end: int) -> None:
    reader = ledger_gate([])
    result = income(reader, start, end)
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert reader.calls == []


@pytest.mark.parametrize(("symbol", "currency"), [("BTCUSDT", "USDT"), ("BTCPERP", "USDC")])
def test_fills_keep_the_real_settlement_fee_currency(symbol: str, currency: str) -> None:
    row = {
        "symbol": symbol,
        "execId": "fill-1",
        "orderId": "order-1",
        "side": "Buy",
        "execQty": "0.01",
        "execPrice": "60000",
        "execFee": "0.1",
        "execTime": str(NOW),
    }
    assert fill_facts(row).commission_asset == currency
    assert fill_facts(row | {"feeCurrency": currency}).commission_asset == currency


@pytest.mark.parametrize("conditional", [False, True])
def test_existing_history_reads_reuse_cursor_progress_and_normalized_stable_ids(
    conditional: bool,
) -> None:
    row = (
        stop_row(orderStatus="Triggered")
        if conditional
        else order_row(orderStatus="Filled", cumExecQty="0.125")
    )

    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        assert target == HISTORY
        assert params["orderFilter"] == ("StopOrder" if conditional else "Order")
        return 200, bybit_list(
            [row | ({"extraUnknownField": "ignored"} if "cursor" in params else {})],
            "" if "cursor" in params else "next",
        )

    reader = DeadlineReader(handler)
    reads = BybitReconReads(scope(BYBIT), reader)
    query = reads.algos_since if conditional else reads.orders_since
    result = asyncio.run(query(key(BYBIT), NOW - 1, until_ms=NOW + 1, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert len(result.snapshot) == 1
    assert len(reader.calls) == 2


def test_global_working_book_reads_both_stores_for_both_settlement_coins() -> None:
    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        assert target == "/v5/order/realtime"
        currency = params["settleCoin"]
        symbol = "BTCUSDT" if currency == "USDT" else "BTCPERP"
        builder = stop_row if params["orderFilter"] == "StopOrder" else order_row
        return 200, bybit_list(
            [builder(symbol=symbol, orderId=f"{currency}-{params['orderFilter']}")]
        )

    reader = DeadlineReader(handler)
    result = asyncio.run(
        BybitReconReads(scope(BYBIT), reader).working_book(None, deadline_ns=DEADLINE)
    )
    outcome, orders, algos = result
    assert outcome.outcome_class is OutcomeClass.ACCEPTED
    assert orders is not None
    assert algos is not None
    assert {row.key.symbol for row in orders} == {"BTCUSDT", "BTCPERP"}
    assert {row.key.symbol for row in algos} == {"BTCUSDT", "BTCPERP"}
    assert [(row.params["settleCoin"], row.params["orderFilter"]) for row in reader.calls] == [
        ("USDT", "Order"),
        ("USDT", "StopOrder"),
        ("USDC", "Order"),
        ("USDC", "StopOrder"),
    ]


def test_usdc_working_book_failure_does_not_publish_a_usdt_only_book() -> None:
    def handler(_target: str, params: Mapping[str, str]) -> tuple[int, object]:
        if params["settleCoin"] == "USDC":
            return 200, {"retCode": 10016, "result": {}}
        return 200, bybit_list([order_row()] if params["orderFilter"] == "Order" else [])

    outcome, orders, algos = asyncio.run(
        BybitReconReads(scope(BYBIT), DeadlineReader(handler)).working_book(
            None, deadline_ns=DEADLINE
        )
    )
    assert outcome.outcome_class is OutcomeClass.RETRYABLE_FAILURE
    assert orders is None
    assert algos is None


def test_global_positions_preserve_usdc_positions_and_their_actual_margin_asset() -> None:
    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        if target == "/v5/account/info":
            return 200, {
                "retCode": 0,
                "result": {"unifiedMarginStatus": 5, "marginMode": "ISOLATED_MARGIN"},
            }
        currency = params["settleCoin"]
        row = (
            position_row(symbol="BTCUSDT", side="Sell")
            if currency == "USDT"
            else position_row(symbol="BTCPERP", size="0.25")
        )
        return 200, bybit_list([row])

    reader = DeadlineReader(handler)
    result = asyncio.run(
        BybitReconReads(scope(BYBIT), reader).positions(None, deadline_ns=DEADLINE)
    )
    assert result.snapshot is not None
    assert {(row.key.symbol, row.margin_asset, row.signed_quantity) for row in result.snapshot} == {
        ("BTCUSDT", "USDT", Decimal("-0.125")),
        ("BTCPERP", "USDC", Decimal("0.25")),
    }
    assert [call.params.get("settleCoin") for call in reader.calls] == [None, "USDT", "USDC"]


def test_key_specific_usdc_position_query_does_not_query_another_settlement_asset() -> None:
    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        if target == "/v5/account/info":
            return 200, {
                "retCode": 0,
                "result": {"unifiedMarginStatus": 5, "marginMode": "REGULAR_MARGIN"},
            }
        assert params["symbol"] == "BTCPERP"
        assert "settleCoin" not in params
        return 200, bybit_list([position_row(symbol="BTCPERP")])

    reader = DeadlineReader(handler)
    target = InstrumentKey(scope(BYBIT).segment, "BTCPERP")
    result = asyncio.run(
        BybitReconReads(scope(BYBIT), reader).positions(target, deadline_ns=DEADLINE)
    )
    assert result.snapshot is not None
    assert len(result.snapshot) == 1
    assert result.snapshot[0].margin_asset == "USDC"
    assert len(reader.calls) == 2


@pytest.mark.parametrize("failure", ["missing", "conflict", "foreign"])
def test_wallet_requires_complete_consistent_requested_assets(failure: str) -> None:
    coins = [
        {"coin": "USDT", "walletBalance": "10.25", "unrealisedPnl": "0"},
        {"coin": "USDC", "walletBalance": "3.5", "unrealisedPnl": "0.25"},
    ]
    if failure == "missing":
        coins.pop()
    elif failure == "conflict":
        coins.append(coins[1] | {"walletBalance": "9"})
    else:
        coins[1] = coins[1] | {"coin": "BTC"}

    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        assert target == "/v5/account/wallet-balance"
        assert params == {"accountType": "UNIFIED", "coin": "USDT,USDC"}
        return 200, {"retCode": 0, "result": {"list": [{"coin": coins}]}}

    result = asyncio.run(
        BybitReconReads(scope(BYBIT), DeadlineReader(handler)).balances(deadline_ns=DEADLINE)
    )
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE


def test_complete_wallet_keeps_both_cash_assets_without_a_one_to_one_conversion() -> None:
    coins = [
        {"coin": "USDT", "walletBalance": "10.25", "unrealisedPnl": "0"},
        {"coin": "USDC", "walletBalance": "3.5", "unrealisedPnl": "0.25"},
    ]
    body = {"retCode": 0, "result": {"list": [{"coin": [*coins, coins[1]]}]}}
    reader = DeadlineReader(lambda _target, _params: (200, body))
    result = asyncio.run(BybitReconReads(scope(BYBIT), reader).balances(deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert {row.asset: row.wallet_balance for row in result.snapshot} == {
        "USDT": Decimal("10.25"),
        "USDC": Decimal("3.5"),
    }
    assert len(result.snapshot) == 2
