"""MV9 and MV17: the Bybit key/account reads and recon reads through a loopback gate.read.

Every read goes through the REAL SafeBox read builder (``build_read``); M17-1 (the conditional
store not read) has its named killing tests here.
"""

import asyncio
from collections.abc import Mapping
from decimal import Decimal
from typing import Final

import pytest

from tests.unit.adapters.cover_support import engine_cover, recon_kind, venue_long
from tests.unit.adapters.gate_face_support import BYBIT, cid, key, protect, rig, scope
from tests.unit.adapters.read_support import LoopbackReader, bybit_list, fixed
from trader.adapters.bybit.key_reads import BybitKeyReads
from trader.adapters.bybit.recon_reads import BybitReconReads
from trader.adapters.bybit.trade_endpoints import WRITE_TABLE
from trader.adapters.bybit.trade_face import BybitTradeFace
from trader_domain.exchange_models import AlgoStatus, MarginType, OrderStatus
from trader_domain.exchange_models import WorkingType as ObservedWorkingType
from trader_domain.exec_ids import ClientIdRole, Ownership
from trader_domain.exec_machine import ProtectionReadState
from trader_domain.outcomes import OutcomeClass
from trader_domain.recon_model import ProtectionKind
from trader_domain.venue_keys import KeyVerdict, ModeSetting
from trader_domain.venue_models import AlgoType, OrderSide, Tif, VenueAlgo
from trader_domain.venue_write_binding import WriteOperation

DEADLINE: Final = 10**15
ENT: Final = cid(ClientIdRole.ENT, BYBIT)
STP: Final = cid(ClientIdRole.STP, BYBIT)
TKP: Final = cid(ClientIdRole.TKP, BYBIT)
TRL: Final = cid(ClientIdRole.TRL, BYBIT)


def order_row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "orderId": "111",
        "orderLinkId": ENT,
        "symbol": "BTCUSDT",
        "price": "100",
        "qty": "0.125",
        "side": "Buy",
        "orderStatus": "New",
        "avgPrice": "",
        "cumExecQty": "0",
        "timeInForce": "IOC",
        "orderType": "Limit",
        "triggerPrice": "",
        "triggerBy": "",
        "triggerDirection": 0,
        "reduceOnly": False,
        "closeOnTrigger": False,
        "stopOrderType": "",
        "tpslMode": "",
        "updatedTime": "1790000000000",
    }
    return row | changes


def stop_row(**changes: object) -> dict[str, object]:
    return (
        order_row(
            orderId="222",
            orderLinkId=STP,
            side="Sell",
            orderType="Market",
            price="0",
            orderStatus="Untriggered",
            timeInForce="IOC",
            triggerPrice="90",
            triggerBy="MarkPrice",
            triggerDirection=2,
            reduceOnly=True,
            closeOnTrigger=True,
            qty="0.001",
            stopOrderType="Stop",
        )
        | changes
    )


def book(normal: list[dict[str, object]], stops: object) -> LoopbackReader:
    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        assert target == "/v5/order/realtime"
        if params.get("settleCoin") == "USDC":
            return 200, bybit_list([])
        if params["orderFilter"] == "Order":
            return 200, bybit_list(normal)
        return 200, stops

    return LoopbackReader(handler)


def recon(reader: LoopbackReader | None) -> BybitReconReads:
    return BybitReconReads(scope(BYBIT), reader)


def test_the_working_book_reads_both_stores_and_parses_each() -> None:
    reader = book([order_row()], bybit_list([stop_row()]))
    reads = recon(reader)
    orders = asyncio.run(reads.working_orders(key(BYBIT), deadline_ns=DEADLINE))
    algos = asyncio.run(reads.working_algos(None, deadline_ns=DEADLINE))
    assert orders.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert orders.snapshot is not None
    assert len(orders.snapshot) == 1
    order = orders.snapshot[0]
    assert (order.client_id, order.side, order.order_type, order.status, order.tif) == (
        ENT,
        OrderSide.BUY,
        AlgoType.LIMIT,
        OrderStatus.NEW,
        Tif.IOC,
    )
    assert order.ownership is Ownership.OWN
    assert algos.snapshot is not None
    assert len(algos.snapshot) == 1
    stop = algos.snapshot[0]
    assert stop.algo_type is AlgoType.STOP_MARKET
    assert stop.status is AlgoStatus.NEW
    assert stop.trigger_price == Decimal(90)
    assert stop.working_type is ObservedWorkingType.MARK_PRICE
    assert stop.reduce_only is True
    filters = [request.params["orderFilter"] for request in reader.calls]
    assert filters == ["Order", "StopOrder", "Order", "StopOrder", "Order", "StopOrder"]
    assert reader.refused == []
    assert reader.calls[0].params["symbol"] == "BTCUSDT"
    assert reader.calls[2].params["settleCoin"] == "USDT"


def test_m17_1_a_failed_conditional_store_read_fails_the_whole_book() -> None:
    """M17-1: open orders AND conditional orders are both read, or the read fails."""
    failed = {"retCode": 10016, "retMsg": "server", "result": {}}
    reads = recon(book([order_row()], failed))
    orders = asyncio.run(reads.working_orders(None, deadline_ns=DEADLINE))
    algos = asyncio.run(reads.working_algos(None, deadline_ns=DEADLINE))
    for result in (orders, algos):
        assert result.snapshot is None
        assert result.outcome.outcome_class is OutcomeClass.RETRYABLE_FAILURE


def test_every_page_is_followed_and_a_malformed_row_is_never_partial() -> None:
    pages = {"": bybit_list([order_row()], "next"), "next": bybit_list([order_row(orderId="3")])}

    def handler(_target: str, params: Mapping[str, str]) -> tuple[int, object]:
        if params.get("settleCoin") == "USDC":
            return 200, bybit_list([])
        if params["orderFilter"] == "StopOrder":
            return 200, bybit_list([])
        return 200, pages[params.get("cursor", "")]

    result = asyncio.run(recon(LoopbackReader(handler)).working_orders(None, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert [order.order_id for order in result.snapshot] == ["111", "3"]
    bad = recon(book([order_row(qty="1e3")], bybit_list([])))
    shaped = asyncio.run(bad.working_orders(None, deadline_ns=DEADLINE))
    assert shaped.snapshot is None
    assert shaped.outcome.outcome_class is OutcomeClass.INDETERMINATE
    other = recon(book([order_row(symbol="ETHUSDT")], bybit_list([])))
    assert asyncio.run(other.working_orders(key(BYBIT), deadline_ns=DEADLINE)).snapshot is None


def test_by_client_id_reads_realtime_then_history_then_says_not_found() -> None:
    seen: list[str] = []

    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        seen.append(target)
        assert params["orderLinkId"] == ENT
        if target == "/v5/order/history":
            return 200, bybit_list([order_row(orderStatus="Filled", cumExecQty="0.125")])
        return 200, bybit_list([])

    found = asyncio.run(
        recon(LoopbackReader(handler)).order_by_client_id(key(BYBIT), ENT, deadline_ns=DEADLINE)
    )
    assert seen == ["/v5/order/realtime", "/v5/order/history"]
    assert found.snapshot is not None
    assert found.snapshot.status is OrderStatus.FILLED
    missing = asyncio.run(
        recon(LoopbackReader(lambda _t, _p: (200, bybit_list([])))).algo_by_client_id(
            key(BYBIT), STP, deadline_ns=DEADLINE
        )
    )
    assert missing.snapshot is None
    assert missing.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
    assert missing.outcome.rule == "read:not_found"


def test_positions_are_signed_and_flat_rows_are_zero() -> None:
    rows: list[dict[str, object]] = [
        {
            "symbol": "BTCUSDT",
            "side": "Sell",
            "size": "0.5",
            "avgPrice": "100",
            "markPrice": "101",
            "liqPrice": "150",
            "leverage": "5",
            "tradeMode": 1,
            "positionIdx": 0,
            "unrealisedPnl": "-0.5",
            "updatedTime": "1790000000000",
        },
        {
            "symbol": "ETHUSDT",
            "side": "",
            "size": "0",
            "avgPrice": "0",
            "markPrice": "10",
            "liqPrice": "",
            "leverage": "10",
            "tradeMode": 0,
            "positionIdx": 0,
            "unrealisedPnl": "0",
            "updatedTime": "1790000000000",
        },
    ]

    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        if target == "/v5/account/info":
            return 200, {
                "retCode": 0,
                "result": {"unifiedMarginStatus": 5, "marginMode": "ISOLATED_MARGIN"},
            }
        assert target == "/v5/position/list"
        return 200, bybit_list([] if params["settleCoin"] == "USDC" else rows)

    reader = LoopbackReader(handler)
    result = asyncio.run(recon(reader).positions(None, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    short, flat = result.snapshot
    assert short.signed_quantity == Decimal("-0.5")
    assert short.margin_type is MarginType.ISOLATED
    assert short.leverage == 5
    assert flat.signed_quantity == 0
    assert reader.calls[0].target == "/v5/account/info"
    assert reader.calls[0].params == {}
    assert reader.calls[1].params == {"category": "linear", "settleCoin": "USDT", "limit": "50"}
    assert reader.calls[2].params == {"category": "linear", "settleCoin": "USDC", "limit": "50"}


def test_the_wallet_balance_preserves_both_settlement_coins() -> None:
    body = {
        "retCode": 0,
        "retMsg": "OK",
        "result": {
            "list": [
                {
                    "coin": [
                        {"coin": "USDT", "walletBalance": "50.25", "unrealisedPnl": "-1"},
                        {"coin": "USDC", "walletBalance": "0", "unrealisedPnl": "0"},
                    ]
                }
            ]
        },
    }
    result = asyncio.run(
        recon(LoopbackReader(lambda _t, _p: (200, body))).balances(deadline_ns=DEADLINE)
    )
    assert result.snapshot is not None
    balance, usdc = result.snapshot
    assert (balance.asset, balance.wallet_balance, balance.unrealized_pnl) == (
        "USDT",
        Decimal("50.25"),
        Decimal(-1),
    )
    assert (usdc.asset, usdc.wallet_balance) == ("USDC", Decimal(0))


def test_fills_take_a_window_of_at_most_seven_days() -> None:
    row = {
        "symbol": "BTCUSDT",
        "execId": "e1",
        "orderId": "111",
        "orderLinkId": ENT,
        "side": "Buy",
        "execQty": "0.125",
        "execPrice": "100",
        "execFee": "0.0075",
        "execTime": "1790000000001",
    }
    reader = LoopbackReader(lambda _t, _p: (200, bybit_list([row])))
    reads = recon(reader)
    too_long = asyncio.run(
        reads.fills_since(key(BYBIT), 0, until_ms=7 * 86_400_000 + 1, deadline_ns=DEADLINE)
    )
    assert too_long.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert reader.calls == []
    fills = asyncio.run(reads.fills_since(key(BYBIT), 1, until_ms=2, deadline_ns=DEADLINE))
    assert fills.snapshot is not None
    assert fills.snapshot[0].commission == Decimal("0.0075")
    assert reader.refused == []


def test_no_reader_a_gate_refusal_or_a_foreign_reply_is_never_data() -> None:
    assert (
        asyncio.run(recon(None).balances(deadline_ns=DEADLINE)).outcome.outcome_class
        is OutcomeClass.NOT_SENT
    )
    foreign = LoopbackReader(lambda _t, _p: (200, bybit_list([])), foreign=True)
    result = asyncio.run(recon(foreign).positions(None, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE


def query_api(**changes: object) -> dict[str, object]:
    result: dict[str, object] = {
        "readOnly": 0,
        "permissions": {
            "ContractTrade": ["Order", "Position"],
            "Spot": [],
            "Wallet": [],
            "Options": [],
            "Derivatives": ["DerivativesTrade"],
            "Exchange": [],
            "Earn": [],
        },
        "ips": ["203.0.113.7"],
        "uta": 1,
        "isFixApi": False,
        "deadlineDay": 80,
        "expiredAt": "2027-01-18T00:00:00Z",
    }
    return {"retCode": 0, "retMsg": "OK", "result": result | changes}


def test_mv9_the_key_read_is_the_exact_read_row_and_judged_by_mv2() -> None:
    reader = LoopbackReader(lambda _t, _p: (200, query_api()))
    outcome, verdict = asyncio.run(
        BybitKeyReads(reader).key_permissions(as_of_ms=1_790_000_000_000, deadline_ns=DEADLINE)
    )
    assert reader.calls[0].target == "BY-R-QUERY-API"
    assert reader.refused == []
    assert outcome.outcome_class is OutcomeClass.ACCEPTED
    assert verdict is not None
    assert verdict.trade is True
    assert verdict.withdraw is False
    assert verdict.expires_at_ms == 1_790_000_000_000 + 80 * 86_400_000  # deadlineDay is earlier
    assert verdict.verdict in {KeyVerdict.PASS, KeyVerdict.WARN}


def test_a_transfer_permission_or_read_only_key_never_passes() -> None:
    for answer in (
        query_api(
            permissions={"ContractTrade": ["Order", "Position"], "Wallet": ["AccountTransfer"]}
        ),
        query_api(readOnly=1),
    ):
        reader = LoopbackReader(fixed(answer))
        _, verdict = asyncio.run(
            BybitKeyReads(reader).key_permissions(as_of_ms=1, deadline_ns=DEADLINE)
        )
        assert verdict is not None
        assert verdict.verdict is not KeyVerdict.PASS


def test_a_failed_key_read_carries_no_verdict() -> None:
    reader = LoopbackReader(lambda _t, _p: (200, {"retCode": 10003, "retMsg": "key", "result": {}}))
    outcome, verdict = asyncio.run(
        BybitKeyReads(reader).key_permissions(as_of_ms=1, deadline_ns=DEADLINE)
    )
    assert verdict is None
    assert outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK


def test_mv9_account_modes_come_from_account_info_and_position_indices() -> None:
    def handler(target: str, _params: Mapping[str, str]) -> tuple[int, object]:
        if target == "/v5/account/info":
            return 200, {
                "retCode": 0,
                "retMsg": "OK",
                "result": {"unifiedMarginStatus": 6, "marginMode": "ISOLATED_MARGIN"},
            }
        return 200, bybit_list([{"positionIdx": 0}, {"positionIdx": 0}])

    reader = LoopbackReader(handler)
    outcome, check = asyncio.run(
        BybitKeyReads(reader).account_modes(trading_locked=False, deadline_ns=DEADLINE)
    )
    assert outcome.outcome_class is OutcomeClass.ACCEPTED
    assert check is not None
    assert check.modes.one_way is True
    assert check.modes.single_asset_ok is True
    assert check.setup == ()
    hedge = LoopbackReader(
        lambda t, p: (
            handler(t, p) if t == "/v5/account/info" else (200, bybit_list([{"positionIdx": 1}]))
        )
    )
    _, mixed = asyncio.run(
        BybitKeyReads(hedge).account_modes(trading_locked=None, deadline_ns=DEADLINE)
    )
    assert mixed is not None
    assert ModeSetting.ONE_WAY_POSITIONS in mixed.setup
    assert reader.refused == []


# --- MV17 review: cover facts of the conditional store --------------------------------------


def parsed_stop(**changes: object) -> VenueAlgo:
    reads = recon(book([], bybit_list([stop_row(**changes)])))
    result = asyncio.run(reads.working_algos(None, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    (row,) = result.snapshot
    return row


def test_our_stop_with_close_on_trigger_is_quantity_cover_never_whole_position() -> None:
    """closeOnTrigger is a reduce flag: our 0.001 stop covers 0.001, not the position."""
    row = parsed_stop()
    assert (row.algo_type, row.quantity) == (AlgoType.STOP_MARKET, Decimal("0.001"))
    assert row.close_position is False
    assert row.reduce_only is True


def test_a_stop_smaller_than_the_position_is_not_cover_for_the_engine_or_recon() -> None:
    row = parsed_stop()
    long = venue_long(BYBIT, "BTCUSDT", Decimal("0.5"))
    assert engine_cover(row, long) == (ProtectionReadState.UNPROTECTED, Decimal("0.001"))
    assert recon_kind(row, Decimal("0.5")) is ProtectionKind.INVALID
    # the same row read as whole-position cover (the defect) would pass recon: the guard bites
    assert recon_kind(row.model_copy(update={"close_position": True}), Decimal("0.5")) is (
        ProtectionKind.VERIFIED
    )


def test_a_stop_covering_the_position_is_cover_for_the_engine_and_recon() -> None:
    row = parsed_stop(qty="0.5")
    long = venue_long(BYBIT, "BTCUSDT", Decimal("0.5"))
    assert engine_cover(row, long) == (ProtectionReadState.PROTECTED, Decimal("0.5"))
    assert recon_kind(row, Decimal("0.5")) is ProtectionKind.VERIFIED


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"stopOrderType": "Stop", "tpslMode": ""}, (False, Decimal("0.001"))),
        ({"stopOrderType": "PartialStopLoss", "tpslMode": "Partial"}, (False, Decimal("0.001"))),
        ({"stopOrderType": "StopLoss", "tpslMode": "Partial"}, (False, Decimal("0.001"))),
        ({"stopOrderType": "StopLoss", "tpslMode": "Full", "qty": "0"}, (True, None)),
        ({"stopOrderType": "StopLoss", "tpslMode": ""}, (None, Decimal("0.001"))),
        ({"stopOrderType": "Stop", "tpslMode": "Full"}, (None, Decimal("0.001"))),
        ({"stopOrderType": ""}, (None, Decimal("0.001"))),
        ({"stopOrderType": "tpslOrder"}, (None, Decimal("0.001"))),
    ],
)
def test_cover_follows_stop_order_type_and_tpsl_mode(
    changes: dict[str, object], expected: tuple[bool | None, Decimal | None]
) -> None:
    row = parsed_stop(**changes)
    assert (row.close_position, row.quantity) == expected
    if row.close_position is None:
        long = venue_long(BYBIT, "BTCUSDT", Decimal("0.001"))
        assert engine_cover(row, long)[0] is ProtectionReadState.UNPROTECTED


def test_our_take_profit_is_quantity_cover_so_recon_can_match_it() -> None:
    row = parsed_stop(orderLinkId=TKP, triggerPrice="120", triggerDirection=1)
    assert row.algo_type is AlgoType.TAKE_PROFIT_MARKET
    assert (row.close_position, row.reduce_only) == (False, True)


# --- MV17 review: the position-level trailing stop is confirmed from position/list ---------


def position_row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "symbol": "BTCUSDT",
        "side": "Buy",
        "size": "0.125",
        "avgPrice": "100",
        "markPrice": "101",
        "liqPrice": "50",
        "leverage": "5",
        "tradeMode": 1,
        "positionIdx": 0,
        "unrealisedPnl": "0",
        "trailingStop": "0",
        "updatedTime": "1790000000000",
    }
    return row | changes


def test_a_sent_trailing_stop_is_confirmed_by_its_client_id_from_position_list() -> None:
    request = protect(BYBIT, AlgoType.TRAILING_STOP_MARKET)
    assert request.client_id == TRL
    data = rig(BybitTradeFace, WRITE_TABLE, BYBIT, WriteOperation.ALGO_NEW, request)
    face = data.face
    assert isinstance(face, BybitTradeFace)
    sent = asyncio.run(face.submit_algo(data.token, request, deadline_ns=DEADLINE))
    assert sent.outcome.outcome_class is OutcomeClass.ACCEPTED
    params = data.gate.calls[0].params
    assert "orderLinkId" not in params

    def venue(target: str, query: Mapping[str, str]) -> tuple[int, object]:
        assert target == "/v5/position/list"
        assert query["symbol"] == "BTCUSDT"
        # A stray activePrice is planted on purpose: position/list does not carry one (DOC), and
        # even if it did, the read must not take the activation price from it (B3).
        return 200, bybit_list(
            [position_row(trailingStop=params["trailingStop"], activePrice="999.75")]
        )

    reader = LoopbackReader(venue)
    found = asyncio.run(recon(reader).algo_by_client_id(key(BYBIT), TRL, deadline_ns=DEADLINE))
    assert reader.refused == []
    assert found.outcome.outcome_class is OutcomeClass.ACCEPTED
    algo = found.snapshot
    assert algo is not None
    assert (algo.client_id, algo.algo_id, algo.algo_type, algo.status) == (
        TRL,
        TRL,
        AlgoType.TRAILING_STOP_MARKET,
        AlgoStatus.NEW,
    )
    assert algo.side is OrderSide.SELL
    # B3: the activation price is the journalled request's (sent as activePrice), never a read.
    assert algo.trigger_price is None
    assert params["activePrice"] == "110.25"
    assert algo.ownership is Ownership.OWN


@pytest.mark.parametrize(
    "rows",
    [
        [position_row()],
        [position_row(trailingStop="1.65", size="0", side="")],
        [],
    ],
)
def test_no_trailing_distance_on_the_position_is_not_found(rows: list[dict[str, object]]) -> None:
    reads = recon(LoopbackReader(lambda _t, _p: (200, bybit_list(rows))))
    found = asyncio.run(reads.algo_by_client_id(key(BYBIT), TRL, deadline_ns=DEADLINE))
    assert found.snapshot is None
    assert found.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
    assert found.outcome.rule == "read:not_found"


@pytest.mark.parametrize(
    "rows",
    [
        [position_row(trailingStop="1.65", positionIdx=1)],
        [position_row(trailingStop="-1")],
        [position_row(trailingStop="1.65"), position_row(trailingStop="1.65")],
        [position_row(trailingStop="1.65", symbol="ETHUSDT")],
    ],
)
def test_a_malformed_position_never_confirms_a_trailing_stop(rows: list[dict[str, object]]) -> None:
    reads = recon(LoopbackReader(lambda _t, _p: (200, bybit_list(rows))))
    found = asyncio.run(reads.algo_by_client_id(key(BYBIT), TRL, deadline_ns=DEADLINE))
    assert found.snapshot is None
    assert found.outcome.outcome_class is OutcomeClass.INDETERMINATE


def test_a_fixed_stop_query_still_reads_the_conditional_store() -> None:
    reader = LoopbackReader(lambda _t, _p: (200, bybit_list([stop_row()])))
    found = asyncio.run(recon(reader).algo_by_client_id(key(BYBIT), STP, deadline_ns=DEADLINE))
    assert found.snapshot is not None
    assert reader.calls[0].target == "/v5/order/realtime"
    assert reader.calls[0].params["orderFilter"] == "StopOrder"


# --- MV17 review: order/history in 7-day windows (orders_since / algos_since) -------------


def test_history_reads_each_store_in_one_window_of_at_most_seven_days() -> None:
    def venue(target: str, query: Mapping[str, str]) -> tuple[int, object]:
        assert target == "/v5/order/history"
        if query["orderFilter"] == "StopOrder":
            return 200, bybit_list([stop_row(orderStatus="Cancelled")])
        return 200, bybit_list([order_row(orderStatus="Filled", cumExecQty="0.125")])

    reader = LoopbackReader(venue)
    reads = recon(reader)
    orders = asyncio.run(reads.orders_since(key(BYBIT), 10, until_ms=20, deadline_ns=DEADLINE))
    algos = asyncio.run(reads.algos_since(key(BYBIT), 10, until_ms=20, deadline_ns=DEADLINE))
    assert reader.refused == []
    assert orders.snapshot is not None
    assert orders.snapshot[0].status is OrderStatus.FILLED
    assert algos.snapshot is not None
    assert algos.snapshot[0].status is AlgoStatus.CANCELED
    assert [call.params["orderFilter"] for call in reader.calls] == ["Order", "StopOrder"]
    assert reader.calls[0].params["startTime"] == "10"
    assert reader.calls[0].params["endTime"] == "20"
    before = len(reader.calls)
    for since, until in ((0, 7 * 86_400_000 + 1), (5, 5), (5, None)):
        refused = asyncio.run(
            reads.orders_since(key(BYBIT), since, until_ms=until, deadline_ns=DEADLINE)
        )
        assert refused.outcome.outcome_class is OutcomeClass.NOT_SENT
        assert refused.outcome.rule == "read:window_refused"
    assert len(reader.calls) == before


def test_a_failed_or_foreign_history_page_is_never_data() -> None:
    failed = {"retCode": 10016, "retMsg": "server", "result": {}}
    reads = recon(LoopbackReader(lambda _t, _p: (200, failed)))
    result = asyncio.run(reads.algos_since(key(BYBIT), 10, until_ms=20, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.RETRYABLE_FAILURE
    other = recon(LoopbackReader(lambda _t, _p: (200, bybit_list([order_row(symbol="ETHUSDT")]))))
    shaped = asyncio.run(other.orders_since(key(BYBIT), 10, until_ms=20, deadline_ns=DEADLINE))
    assert shaped.snapshot is None
    assert shaped.outcome.outcome_class is OutcomeClass.INDETERMINATE
