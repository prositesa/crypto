# F07 countdownCancelAll: scope over algo orders (and COIN-M availability)

- Plan lines: `.cache/p5-design/PLAN.md:1941` (U9 "Whether it also cancels the protective stops is undocumented"), `:1994` (BX-CXL-06), `:1466` (deadman.enabled false), `:1474`.
- Question: does the dead-man switch `POST /fapi/v1/countdownCancelAll` (and `/dapi/v1/countdownCancelAll`) also cancel algo (conditional) orders such as the protective stops? Is the COIN-M switch available again?
- Answer:
  - Scope: not stated. Both the USD-M and COIN-M pages describe it as cancelling "all open orders of the specified symbol". The example adds that "all your orders of the specified symbol will be automatically canceled". Neither page mentions algo or conditional orders.
  - USD-M has a separate `DELETE /fapi/v1/algoOpenOrders` for algo orders. That suggests, but does not prove, that "open orders" means the regular order store.
  - COIN-M availability: the change log of 2026-06-29 suspended the COIN-M countdown for the CM migration, to be "restored after CM resumes". The change log, read through 2026-10-23, has no restoration entry, although the COIN-M REST reference still documents the endpoint.
- Official URLs:
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/Auto-Cancel-All-Open-Orders
  - https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade (Auto-Cancel All Open Orders)
  - https://developers.binance.com/legacy-docs/derivatives/coin-margined-futures/trade/rest-api/Auto-Cancel-All-Open-Orders
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/change-log (2026-06-29 entry)
- Quoted line: "Cancel all open orders of the specified symbol at the end of the specified countdown." (USD-M Auto-Cancel All Open Orders)
- Access date: 2026-10-23 (about 10:10 UTC)
- Evidence copies: `raw/legacy/um-auto-cancel-all-open-orders.txt`; `raw/legacy/cm-auto-cancel-all-open-orders.txt`; `raw/llms-full-excerpts/usds-futures-rest-api-section.txt`; `raw/llms-full-excerpts/coin-futures-rest-api-section.txt`; `raw/coin-futures-change-log.md`.
- Verdict: STILL UNVERIFIED (both the algo scope and whether COIN-M is restored)
- Consequence for the plan: no change. U9 stays OFF on every venue (`deadman.enabled false`, `countdownCancelAll` refused by name). The GO LIVE package keeps listing it as unproven.
