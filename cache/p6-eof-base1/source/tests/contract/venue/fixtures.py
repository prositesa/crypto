"""Synthetic E6 account/script choices and byte-pinned retained PUBLIC filters."""

import hashlib
import hmac
import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Literal, TypedDict, Unpack

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.wire_facts import (
    Switches,
    SymbolRules,
    SyntheticSettings,
    WireRequest,
    encoded,
)
from trader_domain.clock import ManualClock

SYNTHETIC_MAC = b"SYNTHETIC_E6_ONLY_MAC_FIXTURE"
SYNTHETIC_API = "SYNTHETIC_E6_ONLY_API_FIXTURE"
TESTS = Path(__file__).resolve().parents[2]
PUBLIC_ROWS = {
    "fapi": TESTS / "unit/adapters/binance/data/exchange_info_risk_fapi.json",
    "dapi": TESTS / "unit/adapters/binance/data/exchange_info_risk_dapi.json",
}


class ProfileChanges(TypedDict, total=False):
    immediate_trigger_error: Literal[-2021, -4142]
    coinm_conditional_route: Literal["ALGO", "ORDER"]
    closeposition_rule: Literal["DOC_OMIT_QTY_REDUCE", "ERROR_ZERO_QTY_REDUCE_TRUE"]
    openorders_includes_algo: bool
    partial_market_final_status: Literal["PARTIALLY_FILLED", "EXPIRED"]
    n_commission_semantics: Literal["PER_FILL", "CUMULATIVE"]
    algo_trigger_client_id_form: Literal["KEEP_ALGO", "SYNTHETIC_CHILD"]
    two_stops_coexist: bool
    delivery_cancels_open_orders: bool
    closed_client_id_reusable: bool
    conditional_requires_quantity: bool
    conditional_requires_trigger: bool
    conditional_requires_limit_price: bool


def profile(**changes: Unpack[ProfileChanges]) -> Switches:
    """Explicit counterfactual choices; no RV row becomes a verified vendor fact."""
    base = Switches(
        immediate_trigger_error=-2021,
        coinm_conditional_route="ALGO",
        closeposition_rule="DOC_OMIT_QTY_REDUCE",
        openorders_includes_algo=False,
        partial_market_final_status="EXPIRED",
        n_commission_semantics="PER_FILL",
        algo_trigger_client_id_form="KEEP_ALGO",
        two_stops_coexist=True,
        delivery_cancels_open_orders=True,
        closed_client_id_reusable=True,
        conditional_requires_quantity=True,
        conditional_requires_trigger=True,
        conditional_requires_limit_price=True,
    )
    return replace(base, **changes)


PUBLIC_SHA256 = {
    "fapi": "f03f82edcc0df68d0109e71f23e7431fa4b99ae867a9eadc3e49aaa5db8bf6a7",
    "dapi": "d93050ad075a4d78f88df926ba1d71095bd5a4e9be21c2db0814dd31c835215f",
}


def captured_rules() -> tuple[SymbolRules, ...]:
    result: list[SymbolRules] = []
    for segment, path in PUBLIC_ROWS.items():
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != PUBLIC_SHA256[segment]:
            raise ValueError("retained public filter capture changed")
        body = json.loads(data)
        symbols = {"BTCUSDT", "ETHUSDT"} if segment == "fapi" else {"BTCUSD_PERP"}
        # max_leverage125 is a synthetic bracket scenario, not an exchangeInfo fact.
        result.extend(
            SymbolRules(
                segment,
                row["symbol"],
                json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
                    "utf-8"
                ),
                hashlib.sha256(data).hexdigest(),
                125,
            )
            for row in body["symbols"]
            if row["symbol"] in symbols
        )
    if len(result) != 3:
        raise ValueError("pinned public fixture symbol missing")
    return tuple(result)


def world(
    *,
    switches: Switches | None = None,
    require_signatures: bool = False,
    ip_limit: int = 2400,
    order_limit_10s: int = 300,
    order_limit_1m: int = 1200,
) -> tuple[FakeBinance, ManualClock]:
    # All balances/brackets/marks are synthetic scenario data, not user defaults,
    # real account facts or the captured filter file's unknown current prices.
    clock = ManualClock(1_790_000_000_000_000_000)
    settings = SyntheticSettings(
        wallet="10000",
        signature_key=SYNTHETIC_MAC,
        api_key=SYNTHETIC_API,
        require_signatures=require_signatures,
        initial_leverage=20,
        bracket_notional="1000000",
        ip_limit=ip_limit,
        order_limit_10s=order_limit_10s,
        order_limit_1m=order_limit_1m,
    )
    venue = FakeBinance(
        clock, switches=switches or profile(), rules=captured_rules(), settings=settings
    )
    venue.set_prices("fapi", "BTCUSDT", mark="60000", contract="60000")
    venue.set_prices("fapi", "ETHUSDT", mark="3000", contract="3000")
    venue.set_prices("dapi", "BTCUSD_PERP", mark="60000", contract="60000")
    return venue, clock


def request(
    method: str,
    leaf: str,
    params: Mapping[str, str] | None = None,
    *,
    segment: str = "fapi",
    version: str = "v1",
    signed: bool = False,
    timestamp_ms: int = 1_790_000_000_000,
) -> WireRequest:
    pairs = tuple((params or {}).items())
    headers: tuple[tuple[str, str], ...] = ()
    if signed:
        pairs = (*pairs, ("timestamp", str(timestamp_ms)))
        signature = hmac.new(
            SYNTHETIC_MAC, encoded(pairs).encode("utf-8"), hashlib.sha256
        ).hexdigest()
        pairs = (*pairs, ("signature", signature))
        headers = (("X-MBX-APIKEY", SYNTHETIC_API),)
    return WireRequest(method, f"/{segment}/{version}/{leaf}", pairs, headers)


def order_request(
    *, client_id: str = "fixture-order-one", segment: str = "fapi", **changes: str
) -> WireRequest:
    params = {
        "symbol": "BTCUSDT" if segment == "fapi" else "BTCUSD_PERP",
        "side": "BUY",
        "type": "LIMIT",
        "timeInForce": "GTC",
        "newOrderRespType": "RESULT",
        "quantity": "0.01" if segment == "fapi" else "1",
        "price": "60000",
        "newClientOrderId": client_id,
    }
    params.update(changes)
    return request("POST", "order", params, segment=segment)


def algo_request(
    *, client_id: str = "fixture-algo-one", segment: str = "fapi", **changes: str
) -> WireRequest:
    params = {
        "algoType": "CONDITIONAL",
        "symbol": "BTCUSDT" if segment == "fapi" else "BTCUSD_PERP",
        "side": "SELL",
        "type": "STOP_MARKET",
        "quantity": "0.01" if segment == "fapi" else "1",
        "triggerPrice": "59000",
        "clientAlgoId": client_id,
        "reduceOnly": "true",
    }
    params.update(changes)
    return request("POST", "algoOrder", params, segment=segment)
