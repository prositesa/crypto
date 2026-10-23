# P5-P1 verify: COIN-M algoOrder parameters and the -4120 date

- Fact: the COIN-M algoOrder parameters and the -4120 date (P5 plan line 1975; also lines 624, 1997).
- Verdict: VERIFIED (DOC), one sub-item partial (the CM parameter-list page itself would not render for extraction; see Notes).
- Checked: 2026-10-23 by Kimi Code (P5-P1)

## Sources (all fetched 2026-10-23)

- https://developers.binance.com/docs/derivatives/coin-margined-futures/trade/rest-api (official COIN-M "New Order" page):
  "After CM migration, stop-type values (`STOP`, `STOP_MARKET`, `TAKE_PROFIT`, `TAKE_PROFIT_MARKET`,
  `TRAILING_STOP_MARKET`) are no longer accepted by this endpoint and will return `-4120`. Use the new
  `/dapi/v1/algoOrder` endpoint instead."
- https://developers.binance.com/docs/derivatives/usds-margined-futures/error-code (official, "Last modified on October 20, 2026"):
  "-4120 STOP_ORDER_SWITCH_ALGO — Order type not supported for this endpoint. Please use the Algo Order API endpoints instead."
- https://developers.binance.com/docs/derivatives/change-log (official changelog):
  - 2025-12-09: "Effective on 2025-12-09, USDⓈ-M Futures will migrate conditional orders to the Algo Service"
    affecting `STOP_MARKET`/`TAKE_PROFIT_MARKET`/`STOP`/`TAKE_PROFIT`/`TRAILING_STOP_MARKET`; the blocked
    endpoints (`POST /fapi/v1/order`, `POST /fapi/v1/batchOrders`) return `-4120 STOP_ORDER_SWITCH_ALGO`.
    New endpoints: `POST /fapi/v1/algoOrder`, `DELETE /fapi/v1/algoOrder`, `DELETE /fapi/v1/algoOpenOrders`,
    `GET /fapi/v1/algoOrder` (query one), `GET /fapi/v1/openAlgoOrders`, `GET /fapi/v1/allAlgoOrders`;
    Websocket API `algoOrder.place` / `algoOrder.cancel`. Post-migration notes: no margin check before the
    conditional order triggers; GTE_GTC orders depend on positions only; modification of untriggered
    conditional orders is not supported.
  - 2026-06-10 (Effective 2026-06-30): "COIN-M Futures architecture integration with USDⓈ-M Futures — REST
    endpoints, WebSocket streams, and account-level behavior changes" (the "CM migration"; CM maintenance
    window 2026-06-29 09:00 UTC per the 2026-06-29 notice).
  - 2026-06-20: `POST /fapi/v1/algoOrder` weight = 1 on the 10 s and 1 min ORDER rate limits, 0 IP weight.
- https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order
  (official UM "New Algo Order" page): `algoType=CONDITIONAL`; supported order types `STOP_MARKET`,
  `TAKE_PROFIT_MARKET`, `STOP`, `TAKE_PROFIT`, `TRAILING_STOP_MARKET`; fields include `clientAlgoId`,
  `triggerPrice`, `price`, `quantity`, `timeInForce`, `positionSide`, `reduceOnly`, `closePosition`,
  `workingType`, `priceProtect`, `priceMatch`, `selfTradePreventionMode`, `activatePrice`, `callbackRate`,
  `goodTillDate`; response carries `algoId`, `algoStatus`, `triggerTime`.

## Wording (exact)

-4120 = "STOP_ORDER_SWITCH_ALGO — Order type not supported for this endpoint. Please use the Algo Order API endpoints instead."

## Notes for the P5 plan

- The "-4120 date": USDⓈ-M migration effective 2025-12-09 (official changelog); COIN-M gets the same
  behaviour with the CM-UM integration effective 2026-06-30 (official changelog + the CM New Order page
  note). Community confirmation that -4120 is live in production: freqtrade issue #12610 (2025-12-09/10).
- The CM page for `/dapi/v1/algoOrder` itself is JavaScript-rendered and could not be extracted today;
  the CM parameter list is therefore taken from (a) the official CM note directing to the endpoint and
  (b) the UM Algo Service field set above, which the CM-UM integration aligns. If an exact CM table is
  needed, re-read the CM page in a browser session.
- Plan impact: every conditional write must go to the algo endpoints on BOTH venues; `-4120` handling on
  `/dapi/v1/order` and `/fapi/v1/order` is correct to keep as a refusal signal, never a retry.
