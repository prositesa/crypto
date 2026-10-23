# F04 A single-algo GET (and algo history) on COIN-M

- Plan lines: `.cache/p5-design/PLAN.md:164` ("There is no documented single-algo GET"), `:1997` ("a single-algo GET"), VenueCapabilities.algo_query_by_id `:1058`.
- Question: does COIN-M offer `GET /dapi/v1/algoOrder` (one algo order by `algoId` or `clientAlgoId`) or `GET /dapi/v1/allAlgoOrders` (history)?
- Answer: neither is documented.
  - CM-UM notice C.5 lists only `POST /dapi/v1/algoOrder`, `GET /dapi/v1/openAlgoOrders` and `DELETE /dapi/v1/algoOrder`.
  - The COIN-M REST API reference lists no algo endpoint.
  - USD-M has the full set: `GET /fapi/v1/algoOrder`, `GET /fapi/v1/allAlgoOrders`, `DELETE /fapi/v1/algoOpenOrders`.
- Official URLs:
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice (C.5)
  - https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-coin-m-futures/api/rest-api/trade
- Quoted line: "`GET /dapi/v1/openAlgoOrders` — list open algo orders" (CM-UM notice, C.5)
- Access date: 2026-10-23 (about 10:05 UTC)
- Evidence copies: `raw/cm-um-integration-notice.md`; `raw/llms-full-excerpts/coin-futures-rest-api-section.txt`.
- Verdict: STILL UNVERIFIED (whether such an endpoint exists is unknown; that none is documented was re-confirmed)
- Consequence for the plan: keep `algo_query_by_id = False` for DAPI. Look up a COIN-M algo only through `openAlgoOrders(symbol)`. A COIN-M algo order that has left the open list (triggered, cancelled or expired) can be traced only through the order store: the engine order of a triggered stop, found by `allOrders`, `userTrades` or ORDER_TRADE_UPDATE. Recon must not wait for an algo-history read on DAPI.
