# P5-P1 verify: where COIN-M algo updates arrive (ALGO_UPDATE) and single-algo GET

- Fact: where COIN-M algo updates arrive (P5 plan line 1976; also line 1997 "the ALGO_UPDATE delivery, a single-algo GET").
- Verdict: VERIFIED for USDⓈ-M (DOC); for COIN-M VERIFIED by the CM-UM integration (DOC), with one explicit line not capturable today (see Notes).
- Checked: 2026-10-23 by Kimi Code (P5-P1)

## Sources (all fetched 2026-10-23)

- https://developers.binance.com/docs/derivatives/change-log (official changelog):
  - 2025-12-09 (USDⓈ-M migration to the Algo Service): "Websocket User Stream Update — New algo order
    event: `ALGO_UPDATE`".
  - 2025-12-10: "Since conditional orders have been migrated to the Algo Service, the event
    `CONDITIONAL_ORDER_TRIGGER_REJECT` will be deprecated effective December 15, 2025. Any conditional
    order rejection reasons are provided within the `ALGO_UPDATE` event."
  - 2026-04-14 (Portfolio Margin): `ALGO_UPDATE` algo order update event enabled from 2026-04-28 beside
    the papi UM algo REST endpoints.
  - 2026-06-10 (Effective 2026-06-30): CM-UM integration — "REST endpoints, WebSocket streams, and
    account-level behavior changes" align COIN-M with USDⓈ-M.
  - Single-algo GET: `GET /fapi/v1/algoOrder` ("Query an algo order", 2025-12-09 entry).
- https://developers.binance.com/docs/derivatives/coin-margined-futures/trade/rest-api (official CM page):
  directs all stop types to the new `/dapi/v1/algoOrder` endpoint after the CM migration.
- https://developers.binance.com/docs/derivatives/coin-margined-futures/user-data-streams (official CM
  user-stream page): base `wss://dstream.binance.com`, listenKey flow, per-event ordering by `T`/`E`.

## Wording (exact)

- "New algo order event: `ALGO_UPDATE`" (changelog 2025-12-09).
- "Any conditional order rejection reasons are provided within the `ALGO_UPDATE` event." (changelog 2025-12-10).

## Notes for the P5 plan

- UM: algo updates arrive as `ALGO_UPDATE` on the futures user data stream; rejections included.
- CM: after the CM-UM integration (effective 2026-06-30) CM shares the UM architecture, and the CM docs
  route conditional orders to `/dapi/v1/algoOrder`; the algo updates therefore arrive as `ALGO_UPDATE` on
  the dstream user stream. The explicit dstream event-list page (Event-Definitions) is JavaScript-rendered
  and could not be extracted today; if a literal CM `ALGO_UPDATE` line is required, re-read it in a browser.
- A single-algo query exists (`GET .../v1/algoOrder`), so the plan's "single-algo GET" assumption holds.
