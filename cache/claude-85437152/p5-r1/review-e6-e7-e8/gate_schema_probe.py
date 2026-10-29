"""Read-only probe: run trade_face-shaped params through the SafeBox allow-list schemas."""

import sys

sys.path.insert(0, "src")
from trader_safebox.venues import table  # noqa: E402
from trader_safebox.venues.common import AllowlistRefusedError  # noqa: E402
from trader_safebox.wire import Venue  # noqa: E402

t = table(Venue.BINANCE)
rows = t.rows


def check(row_id: str, params: dict[str, str]) -> None:
    row = rows[row_id]
    try:
        row.params.check(params)
        extra = "valid_stop=" + str(row.valid_stop(params)) if row.protect_forms else ""
        print(row_id, "ACCEPTED", extra)
    except AllowlistRefusedError as error:
        print(row_id, "REFUSED", error)


cid = "stpL01" + "0" * 26
cid2 = "entL01" + "0" * 26
# VALID_STOP exactly as trade_face._new_params/_algo_params builds it (reduce-only stop)
stop = {
    "symbol": "BTCUSDT",
    "side": "SELL",
    "positionSide": "BOTH",
    "selfTradePreventionMode": "EXPIRE_MAKER",
    "algoType": "CONDITIONAL",
    "type": "STOP_MARKET",
    "clientAlgoId": cid,
    "workingType": "MARK_PRICE",
    "priceProtect": "false",
    "quantity": "0.01",
    "reduceOnly": "true",
    "triggerPrice": "59000",
}
check("BN-UM-ALGO-NEW", stop)
check("BN-UM-ALGO-NEW", {**stop, "priceProtect": "FALSE"})
close = {k: v for k, v in stop.items() if k not in ("quantity", "reduceOnly")}
close["closePosition"] = "true"
check("BN-UM-ALGO-NEW", close)
# amend exactly as trade_face._amend_params builds it
amend = {
    "symbol": "BTCUSDT",
    "side": "BUY",
    "orderId": "123",
    "quantity": "0.01",
    "price": "59000",
    "modifyId": "1",
}
check("BN-UM-ORDER-AMEND", amend)
# new LIMIT entry as built
entry = {
    "symbol": "BTCUSDT",
    "side": "BUY",
    "positionSide": "BOTH",
    "selfTradePreventionMode": "EXPIRE_TAKER",
    "type": "LIMIT",
    "quantity": "0.01",
    "newClientOrderId": cid2,
    "reduceOnly": "false",
    "newOrderRespType": "ACK",
    "price": "59000",
    "timeInForce": "GTC",
}
check("BN-UM-ORDER-NEW", entry)
check("BN-CM-ORDER-NEW", dict(entry, symbol="BTCUSD_PERP", quantity="1"))
