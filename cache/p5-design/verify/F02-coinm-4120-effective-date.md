# F02 Effective date of -4120 for stop types on COIN-M /dapi/v1/order

- Plan lines: `.cache/p5-design/PLAN.md:1997` ("the -4120 date"), `:1246` (switch COINM_CONDITIONAL_ROUTE, default ALGO), `:2285` (H-FV6, U-BN-10), A11 `:712`.
- Question: from what date do `POST /dapi/v1/order`, `POST /dapi/v1/batchOrders` and ws-dapi `order.place` reject STOP, STOP_MARKET, TAKE_PROFIT, TAKE_PROFIT_MARKET and TRAILING_STOP_MARKET with -4120?
- Answer: Binance has published no date, and two official pages disagree on the timing.
  - The CM-UM Integration Notice (C.6) still says the rejection comes "after a delayed effective period following the migration" and that "the exact effective time will be announced separately".
  - The derivatives change log, read through its newest entry (2026-10-23), contains no such announcement.
  - Three current COIN-M endpoint pages describe the rejection as already in force "After CM migration", with no date: New Order (catalog and legacy), Place Multiple Orders ("element-level -4120"), and the COIN-M WebSocket API `order.place`. The migration was fully effective by 2026-06-30.
- Official URLs:
  - https://developers.binance.com/legacy-docs/derivatives/coin-margined-futures/trade/rest-api (New Order, `type` row)
  - https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-coin-m-futures/api/rest-api/trade (same wording)
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice (C.6)
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/change-log (no date entry through 2026-10-23)
- Quoted line: "are no longer accepted by this endpoint and will return `-4120`." (COIN-M New Order, `type` row)
- Access date: 2026-10-23 (about 10:05-10:15 UTC)
- Evidence copies: `raw/legacy/cm-new-order.txt` (line 29); `raw/legacy/cm-websocket-api.txt` (line 45); `raw/cm-um-integration-notice.md` (C.6); `raw/coin-futures-change-log.md`.
- Verdict: STILL UNVERIFIED (no date is published, and the endpoint pages already read as "in force")
- Consequence for the plan: keep COINM_CONDITIONAL_ROUTE with default ALGO. The endpoint pages make it unsafe to assume that `/dapi/v1/order` still accepts stop types, so no COIN-M stop may be routed to `/dapi/v1/order`. A -4120 from DAPI stays an engine fault (A11). The H-FV6 capability flag stays.
