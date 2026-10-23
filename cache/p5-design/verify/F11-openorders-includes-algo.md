# F11 Whether GET openOrders includes (untriggered) algo orders

- Plan lines: `.cache/p5-design/PLAN.md:1993` ("Whether openOrders includes algo orders"), switch OPENORDERS_INCLUDES_ALGO `:1260`, protection join `:857`.
- Question: does `GET /fapi/v1/openOrders` (or `/dapi/v1/openOrders`) also return untriggered algo (conditional) orders?
- Answer: not stated.
  - `GET /fapi/v1/openOrders` is described only as "Get all open orders on a symbol."
  - Algo orders have their own endpoint, `GET /fapi/v1/openAlgoOrders`, which returns all open algo (conditional) orders on a symbol, including TP/SL and trailing stops.
  - The openOrders response example still shows `"type": "TRAILING_STOP_MARKET"`. That example predates the 2025-12-09 Algo Service migration and does not prove inclusion.
  - Query Algo Order documents `actualOrderId` ("" if not triggered; orderId if triggered). So once triggered, the engine order is a normal order in the order store.
- Official URLs:
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/Current-All-Open-Orders
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/Current-All-Algo-Open-Orders
  - https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade
- Quoted line: "Get all open algo (conditional) orders on a symbol" (Current All Algo Open Orders)
- Access date: 2026-10-23 (about 10:12 UTC)
- Evidence copies: `raw/legacy/um-current-all-open-orders.txt`; `raw/legacy/um-current-all-algo-open-orders.txt`; `raw/legacy/um-query-algo-order.txt`; `raw/llms-full-excerpts/usds-futures-rest-api-section.txt`.
- Verdict: STILL UNVERIFIED
- Consequence for the plan: no change. The protection join keeps reading both stores (`openAlgoOrders` plus `openOrders`) and de-duplicates by id. The OPENORDERS_INCLUDES_ALGO switch stays, with default false.
