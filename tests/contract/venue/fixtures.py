"""Synthetic E6 account/script choices and byte-pinned retained PUBLIC filters."""

import hashlib
import hmac
import json
from dataclasses import replace
from pathlib import Path

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.wire_facts import Switches, SymbolRules, WireRequest, encoded
from trader_domain.clock import ManualClock

SYNTHETIC_MAC = b"SYNTHETIC_E6_ONLY_MAC_FIXTURE"
SYNTHETIC_API = "SYNTHETIC_E6_ONLY_API_FIXTURE"
TESTS = Path(__file__).resolve().parents[2]
PUBLIC_ROWS = {
    "fapi": TESTS/"unit/adapters/binance/data/exchange_info_risk_fapi.json",
    "dapi": TESTS/"unit/adapters/binance/data/exchange_info_risk_dapi.json",
}


def profile(**changes: object) -> Switches:
    """Explicit counterfactual choices; no RV row becomes a verified vendor fact."""
    base=Switches(coinm_conditional_route="ALGO",closeposition_rule="DOC_OMIT_QTY_REDUCE",
        openorders_includes_algo=False,partial_market_final_status="EXPIRED",
        n_commission_semantics="PER_FILL",algo_trigger_client_id_form="KEEP_ALGO",
        two_stops_coexist=True,delivery_cancels_open_orders=True,closed_client_id_reusable=True,
        conditional_requires_quantity=True,conditional_requires_trigger=True,
        conditional_requires_limit_price=True)
    return replace(base,**changes)


def captured_rules() -> tuple[SymbolRules,...]:
    result=[]
    for segment,path in PUBLIC_ROWS.items():
        data=path.read_bytes();body=json.loads(data)
        symbols={"BTCUSDT","ETHUSDT"} if segment=="fapi" else {"BTCUSD_PERP"}
        for row in body["symbols"]:
            if row["symbol"] in symbols:
                result.append(SymbolRules(segment,row["symbol"],
                    json.dumps(row,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("utf-8"),
                    hashlib.sha256(data).hexdigest(),125))
    if len(result)!=3:raise ValueError("pinned public fixture symbol missing")
    return tuple(result)


def world(*,switches: Switches | None=None,require_signatures: bool=False,
          ip_limit: int=2400,order_limit_10s: int=300,order_limit_1m: int=1200) -> tuple[FakeBinance,ManualClock]:
    # All balances/brackets/marks are synthetic scenario data, not user defaults,
    # real account facts or the captured filter file's unknown current prices.
    clock=ManualClock(1_790_000_000_000_000_000)
    venue=FakeBinance(clock,switches=switches or profile(),rules=captured_rules(),
        wallet="10000",signature_key=SYNTHETIC_MAC,api_key=SYNTHETIC_API,
        require_signatures=require_signatures,initial_leverage=20,bracket_notional="1000000",
        ip_limit=ip_limit,order_limit_10s=order_limit_10s,order_limit_1m=order_limit_1m)
    venue.set_prices("fapi","BTCUSDT",mark="60000",contract="60000")
    venue.set_prices("fapi","ETHUSDT",mark="3000",contract="3000")
    venue.set_prices("dapi","BTCUSD_PERP",mark="60000",contract="60000")
    return venue,clock


def request(method: str,leaf: str,*,segment: str="fapi",version: str="v1",signed: bool=False,
            timestamp_ms: int=1_790_000_000_000,**params: str) -> WireRequest:
    pairs=tuple(params.items())
    headers:tuple[tuple[str,str],...]=()
    if signed:
        pairs=(*pairs,("timestamp",str(timestamp_ms)))
        signature=hmac.new(SYNTHETIC_MAC,encoded(pairs).encode("utf-8"),hashlib.sha256).hexdigest()
        pairs=(*pairs,("signature",signature));headers=(("X-MBX-APIKEY",SYNTHETIC_API),)
    return WireRequest(method,f"/{segment}/{version}/{leaf}",pairs,headers)


def order_request(*,client_id: str="fixture-order-one",segment: str="fapi",**changes: str) -> WireRequest:
    params={"symbol":"BTCUSDT" if segment=="fapi" else "BTCUSD_PERP","side":"BUY",
        "type":"LIMIT","timeInForce":"GTC","quantity":"0.01" if segment=="fapi" else "1",
        "price":"59900","newClientOrderId":client_id}
    params.update(changes)
    return request("POST","order",segment=segment,**params)


def algo_request(*,client_id: str="fixture-algo-one",segment: str="fapi",**changes: str) -> WireRequest:
    params={"algoType":"CONDITIONAL","symbol":"BTCUSDT" if segment=="fapi" else "BTCUSD_PERP",
        "side":"SELL","type":"STOP_MARKET","quantity":"0.01" if segment=="fapi" else "1",
        "triggerPrice":"59000","clientAlgoId":client_id,"reduceOnly":"true"}
    params.update(changes)
    return request("POST","algoOrder",segment=segment,**params)
