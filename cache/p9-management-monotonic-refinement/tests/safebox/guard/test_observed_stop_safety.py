"""Signed external stops count only when their full protective form is proved."""

import json
from decimal import Decimal

import pytest

from tests.safebox import guard_support as gs
from tests.safebox.gate.fakes import own_id
from trader_safebox.guard.cover import valid_stop
from trader_safebox.guard.money import Side
from trader_safebox.guard.shell import parse_protect
from trader_safebox.guard.view import ViewError
from trader_safebox.wire import Venue


@pytest.mark.parametrize("defect", ["activation", "expires", "missing_price_protect"])
def test_external_stop_with_unproven_form_does_not_count(defect: str) -> None:
    row = {
        "algoId": 87654321,
        "clientAlgoId": "external-origin",
        "symbol": gs.SYMBOL,
        "side": "SELL",
        "orderType": "STOP_MARKET",
        "triggerPrice": "99",
        "workingType": "MARK_PRICE",
        "closePosition": False,
        "reduceOnly": True,
        "quantity": "0.5",
        "priceProtect": False,
        "positionSide": "BOTH",
        "algoStatus": "NEW",
        "actualOrderId": "",
        "timeInForce": "GTC",
    }
    if defect == "activation":
        row["activatePrice"] = "100"
    elif defect == "expires":
        row["timeInForce"] = "GTD"
    else:
        row.pop("priceProtect")
    stops = parse_protect(Venue.BINANCE, json.dumps([row]).encode()).get(gs.SYMBOL, ())
    assert not any(
        valid_stop(stop, side=Side.LONG, declared_stop=Decimal(99), mark=Decimal(100))
        for stop in stops
    )


def test_bybit_stop_counts_only_its_unfilled_quantity() -> None:
    row = {
        "orderId": "venue-order-1",
        "orderLinkId": "external-origin",
        "symbol": gs.SYMBOL,
        "side": "Sell",
        "orderType": "Market",
        "triggerPrice": "99",
        "triggerBy": "MarkPrice",
        "positionIdx": 0,
        "reduceOnly": True,
        "triggerDirection": 2,
        "qty": "1",
        "cumExecQty": "0.8",
        "leavesQty": "0.2",
        "orderStatus": "Untriggered",
    }
    body = json.dumps({"retCode": 0, "result": {"nextPageCursor": "", "list": [row]}}).encode()
    stops = parse_protect(Venue.BYBIT, body).get(gs.SYMBOL, ())
    cover = sum(
        (
            stop.quantity
            for stop in stops
            if stop.quantity is not None
            and valid_stop(stop, side=Side.LONG, declared_stop=Decimal(99), mark=Decimal(100))
        ),
        Decimal(0),
    )
    assert len(stops) == 1
    assert cover == Decimal("0.2")


def test_duplicate_exchange_order_id_cannot_be_double_counted() -> None:
    row = {
        "algoId": 87654321,
        "clientAlgoId": "external-origin",
        "symbol": gs.SYMBOL,
        "side": "SELL",
        "orderType": "STOP_MARKET",
        "triggerPrice": "99",
        "workingType": "MARK_PRICE",
        "closePosition": False,
        "reduceOnly": True,
        "quantity": "0.3",
        "priceProtect": False,
        "positionSide": "BOTH",
        "algoStatus": "NEW",
        "actualOrderId": "",
        "timeInForce": "GTC",
    }
    with pytest.raises(ViewError):
        parse_protect(Venue.BINANCE, json.dumps([row, row]).encode())


@pytest.mark.parametrize("status", ["CANCELED", "TRIGGERED", "missing"])
def test_binance_unproven_algo_state_cannot_count_as_live_cover(status: str) -> None:
    row = {
        "algoId": 87654321,
        "clientAlgoId": "external-origin",
        "symbol": gs.SYMBOL,
        "side": "SELL",
        "orderType": "STOP_MARKET",
        "triggerPrice": "99",
        "workingType": "MARK_PRICE",
        "closePosition": False,
        "reduceOnly": True,
        "quantity": "0.5",
        "priceProtect": False,
        "positionSide": "BOTH",
        "actualOrderId": "",
        "timeInForce": "GTC",
    }
    if status != "missing":
        row["algoStatus"] = status
    stops = parse_protect(Venue.BINANCE, json.dumps([row]).encode()).get(gs.SYMBOL, ())
    assert not any(
        valid_stop(stop, side=Side.LONG, declared_stop=Decimal(99), mark=Decimal(100))
        for stop in stops
    )


@pytest.mark.parametrize("direction", [1, None])
def test_bybit_wrong_or_unknown_trigger_direction_cannot_count_as_cover(
    direction: int | None,
) -> None:
    row = {
        "orderId": "venue-order-1",
        "orderLinkId": "external-origin",
        "symbol": gs.SYMBOL,
        "side": "Sell",
        "orderType": "Market",
        "triggerPrice": "99",
        "triggerBy": "MarkPrice",
        "positionIdx": 0,
        "reduceOnly": True,
        "qty": "0.5",
        "cumExecQty": "0",
        "leavesQty": "0.5",
        "orderStatus": "Untriggered",
    }
    if direction is not None:
        row["triggerDirection"] = direction
    body = json.dumps({"retCode": 0, "result": {"nextPageCursor": "", "list": [row]}}).encode()
    stops = parse_protect(Venue.BYBIT, body).get(gs.SYMBOL, ())
    assert not any(
        valid_stop(stop, side=Side.LONG, declared_stop=Decimal(99), mark=Decimal(100))
        for stop in stops
    )


@pytest.mark.parametrize("venue", [Venue.BINANCE, Venue.BYBIT])
def test_owned_client_id_does_not_prove_missing_position_mode(venue: Venue) -> None:
    if venue is Venue.BINANCE:
        row = {
            "algoId": 87654321,
            "clientAlgoId": own_id("gps", 51),
            "symbol": gs.SYMBOL,
            "side": "SELL",
            "orderType": "STOP_MARKET",
            "triggerPrice": "99",
            "workingType": "MARK_PRICE",
            "closePosition": False,
            "reduceOnly": True,
            "quantity": "0.5",
            "priceProtect": False,
            "algoStatus": "NEW",
            "actualOrderId": "",
            "timeInForce": "GTC",
        }
        body = json.dumps([row]).encode()
    else:
        row = {
            "orderId": "venue-order-1",
            "orderLinkId": own_id("gps", 52),
            "symbol": gs.SYMBOL,
            "side": "Sell",
            "orderType": "Market",
            "triggerPrice": "99",
            "triggerBy": "MarkPrice",
            "reduceOnly": True,
            "triggerDirection": 2,
            "qty": "0.5",
            "cumExecQty": "0",
            "leavesQty": "0.5",
            "orderStatus": "Untriggered",
        }
        body = json.dumps({"retCode": 0, "result": {"nextPageCursor": "", "list": [row]}}).encode()
    stops = parse_protect(venue, body).get(gs.SYMBOL, ())
    assert not any(
        valid_stop(stop, side=Side.LONG, declared_stop=Decimal(99), mark=Decimal(100))
        for stop in stops
    )
