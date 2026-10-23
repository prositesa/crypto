# F22 forceOrders, allOrders and userTrades returning both UM and CM data (semantics)

- Plan lines: `.cache/p5-design/PLAN.md:831` ("Since 2026-08-05 forceOrders, allOrders and userTrades may return both UM and CM data (DOC; exact semantics UNVERIFIED)").
- Question: when and how do `/fapi/v1/{forceOrders,allOrders,userTrades}` return COIN-M rows (and the `/dapi` twins return USD-M rows)? Only when the symbol is of the other family, or also when no symbol is given?
- Answer:
  - The statement is re-confirmed: the change log of 2026-08-05 says these endpoints, on both hosts, support returning both UM and CM futures data.
  - It also lists the added fields:
    - fapi: `cumBase` and `pair` on forceOrders and allOrders; `pair`, `baseQty` and `marginAsset` on userTrades.
    - dapi: `cumQuote` and `goodTillDate` on forceOrders and allOrders; `quoteQty` on userTrades.
  - The endpoint pages do not explain the selection rule. allOrders' `symbol` became optional on fapi on 2026-08-25, "All other behavior unchanged".
  - Since the CM-UM integration (2026-06-30), many market-data endpoints accept symbols of either family on either host (notice C.3).
- Official URLs:
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/change-log (2026-08-05, 2026-08-25)
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/All-Orders
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice (C.3)
- Quoted line: "support returning both UM and CM futures data." (change log, 2026-08-05)
- Access date: 2026-10-23 (about 10:08 UTC)
- Evidence copies: `raw/coin-futures-change-log.md`; `raw/legacy/um-all-orders.txt`; `raw/legacy/um-account-trade-list.txt`; `raw/legacy/um-users-force-orders.txt`.
- Verdict: STILL UNVERIFIED (the statement is verified; the selection rule is not)
- Consequence for the plan: read both hosts as planned. One correction: de-duplicate by the row's own contract family, derived from its symbol, plus symbol and id. Do not key on the host that was queried. Otherwise the same COIN-M trade read through fapi and through dapi counts twice.
