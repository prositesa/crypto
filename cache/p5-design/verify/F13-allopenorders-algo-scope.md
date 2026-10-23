# F13 Whether DELETE allOpenOrders also cancels algo orders (BX-CXL-02)

- Plan lines: `.cache/p5-design/PLAN.md:230` (C-23 "the algo scope of allOpenOrders is UNVERIFIED (BX-CXL-02)"), refusal list `:628`, `:935`.
- Question: does `DELETE /fapi/v1/allOpenOrders` (or `/dapi/v1/allOpenOrders`) also cancel algo (conditional) orders?
- Answer: not stated. The USD-M and COIN-M pages give only the title text "Cancel All Open Orders" and the parameters (`symbol`, `recvWindow`, `timestamp`), with no notes. USD-M documents a separate `DELETE /fapi/v1/algoOpenOrders` that cancels all open algo (conditional) orders on a symbol, including TP/SL and trailing stops. COIN-M has no documented algo cancel-all.
- Official URLs:
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/Cancel-All-Open-Orders
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/Cancel-All-Algo-Open-Orders
  - https://developers.binance.com/legacy-docs/derivatives/coin-margined-futures/trade/rest-api/Cancel-All-Open-Orders
- Quoted line: "Cancel All Open Orders" (USD-M Cancel All Open Orders, API Description: the whole description)
- Access date: 2026-10-23 (about 10:12 UTC)
- Evidence copies: `raw/legacy/um-cancel-all-open-orders.txt`; `raw/legacy/um-cancel-all-algo-open-orders.txt`; `raw/legacy/cm-cancel-all-open-orders.txt`.
- Verdict: STILL UNVERIFIED
- Consequence for the plan: no change. C-23 cancels by client id only, after listing both stores. `allOpenOrders` and `algoOpenOrders` stay refused by name.
