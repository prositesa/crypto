# F01 COIN-M algoOrder parameters

- Plan lines: `.cache/p5-design/PLAN.md:624` ("POST and DELETE /dapi/v1/algoOrder (DOC CM-UM C.5; parameters UNVERIFIED)"), `:1997`, C-11 `:159-164`, VenueCapabilities `:1058` (algo_params_verified).
- Question: which parameters do `POST /dapi/v1/algoOrder` and `DELETE /dapi/v1/algoOrder` take?
- Answer: still no official COIN-M parameter page. The CM-UM Integration Notice (section C.5) only says COIN-M has "the same algo-order surface as UM". It lists three endpoints: `POST /dapi/v1/algoOrder` for a CONDITIONAL algo (STOP, TAKE_PROFIT, STOP_MARKET, TAKE_PROFIT_MARKET or TRAILING_STOP_MARKET), `GET /dapi/v1/openAlgoOrders`, and `DELETE /dapi/v1/algoOrder` (by `algoId` or `clientAlgoId`). Three COIN-M references list no algo endpoint at all: the COIN-M REST API reference (catalog trade page), the legacy COIN-M trade sidebar, and the COIN-M REST section of the official `llms-full.txt`. The COIN-M New Order and WebSocket `order.place` pages send stop types to "the new `/dapi/v1/algoOrder` endpoint" but give no parameter table. The only parameter list is the USD-M one (`POST /fapi/v1/algoOrder`), so the COIN-M parameters can only be inferred from it.
- Official URLs:
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice (section C.5)
  - https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-coin-m-futures/api/rest-api/trade (no algo section; sidebar has no algo entry)
  - https://developers.binance.com/legacy-docs/derivatives/coin-margined-futures/trade/rest-api (no algo page in the sidebar)
- Quoted line: "COIN-M now exposes the same algo-order surface as UM:" (CM-UM notice, C.5)
- Access date: 2026-10-23 (about 10:05 UTC)
- Evidence copies: `raw/cm-um-integration-notice.md`; `raw/llms-full-excerpts/coin-futures-rest-api-section.txt` (no `/dapi/v1/algoOrder` heading); `raw/legacy/cm-new-order.txt`.
- Verdict: STILL UNVERIFIED
- Consequence for the plan: no change. Keep `VenueCapabilities.algo_params_verified = False` for DAPI, and keep refusing LIVE COIN-M entries until a COIN-M parameter page exists (C-11). SIMULATION and PAPER may mirror the USD-M parameter set, labelled as an assumption. FakeBinance rows for DAPI algo must cite this file, not a DOC page.
