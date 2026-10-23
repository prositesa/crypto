# P5-P1 verify: the countdownCancelAll algo scope wording

- Fact: the countdownCancelAll algo scope wording (P5 plan lines 230, 1979; BX-CXL-06, BX-CXL-02).
- Verdict: VERIFIED wording (DOC) + a structural finding the plan must honour: algo (conditional) orders
  are a SEPARATE family with their own cancel-all endpoint; nothing in the official countdownCancelAll
  wording includes them.
- Checked: 2026-10-23 by Kimi Code (P5-P1)

## Sources (all fetched 2026-10-23)

- https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/Auto-Cancel-All-Open-Orders
  (official): "Cancel all open orders of the specified symbol at the end of the specified countdown.
  The endpoint should be called repeatedly as heartbeats... The system will check all countdowns
  approximately every 10 milliseconds..." Parameters: `symbol`, `countdownTime`.
- https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/Cancel-All-Algo-Open-Orders
  (official): `DELETE /fapi/v1/algoOpenOrders` — "Cancel all open algo (conditional) orders on a symbol,
  including TP/SL (Take Profit / Stop Loss) and trailing stop orders on USD-M Futures."
- https://developers.binance.com/docs/derivatives/change-log (official):
  - 2020-05-11: "New endpoint `POST /fapi/v1/countdownCancelAll` to cancel all open orders of the
    specified symbol at the end of the specified countdown."
  - 2025-12-09: conditional orders migrated to the Algo Service (separate endpoint family).
  - 2026-06-29: `POST /dapi/v1/countdownCancelAll` exists on COIN-M (suspended for the CM migration
    maintenance window, restored after).

## Wording (exact)

"Cancel all open orders of the specified symbol at the end of the specified countdown." (No algo mention.)

## Notes for the P5 plan

- BX-CXL-06 resolved conservatively: the documented scope is "all open orders"; conditional/algo orders
  live under the Algo Service with their own `DELETE .../v1/algoOpenOrders`. The dead-man/countdown path
  must therefore arm BOTH endpoints (per symbol): `POST .../countdownCancelAll` for regular orders and,
  on timeout/kill, also clear algo orders via the algo cancel-all — never rely on the countdown touching
  conditional stops (a triggered stop surviving the countdown would defeat the kill path).
- CM has the same split (`/dapi/v1/countdownCancelAll` + the CM algo endpoints from the CM-UM integration).
