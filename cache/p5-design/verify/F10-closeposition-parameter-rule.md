# F10 The closePosition parameter rule (BX-ALG-06)

- Plan lines: `.cache/p5-design/PLAN.md:223` (C-22 "the documented rule contradicts itself, BX-ALG-06"), `:1992`, switch CLOSEPOSITION_RULE `:1260`, VenueCapabilities.close_position_stop `:1058`.
- Question: with `closePosition=true` on an algo STOP_MARKET or TAKE_PROFIT_MARKET, must `quantity` and `reduceOnly` be omitted, or must `reduceOnly` be true (as the error texts say)?
- Answer: the official fapi/dapi pages still contradict each other as of 2026-10-23.
  - "Omit both" is stated by TWO fapi/dapi pages:
    - the USD-M New Algo Order page (`POST /fapi/v1/algoOrder`, legacy and current catalog): closePosition "Cannot be used with quantity parameter" and "Cannot be used with reduceOnly parameter"; `quantity` and `reduceOnly` "cannot be sent with closePosition=true";
    - the COIN-M New Order page (`POST /dapi/v1/order`), with the same rule.
  - Indirect, papi-only evidence (not counted as a fapi/dapi page): the 2026-08-25 change-log entry (effective 2026-08-26) adds `closePosition` to the Portfolio Margin endpoint `POST /papi/v1/um/algo/order` and calls it "mutually exclusive with quantity/reduceOnly". It is the newest dated text on the subject, but it changes a Portfolio-Margin endpoint, not `/fapi/v1/algoOrder` or `/dapi/v1/order`; it only shows the direction Binance documents for the same feature.
  - On the other side, both error-code lists (USD-M and COIN-M) still carry:
    - -4137 "Quantity must be zero with closePosition equals true";
    - -4138 "Reduce only must be true with closePosition equals true".

  The -4137 text is compatible with omitting `quantity`. Only -4138 conflicts.
- Official URLs:
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order
  - https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade#new-algo-order
  - https://developers.binance.com/legacy-docs/derivatives/coin-margined-futures/trade/rest-api (COIN-M New Order)
  - https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/error-code
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/change-log (2026-08-25 entry, Portfolio Margin section; papi only)
- Quoted line: "Cannot be used with `reduceOnly` parameter" (USD-M New Algo Order, closePosition notes)
- Access date: 2026-10-23 (about 10:10 UTC)
- Evidence copies: `raw/legacy/um-new-algo-order.txt`; `raw/legacy/cm-new-order.txt` (lines 33, 35, 131); `raw/legacy/um-error-code.txt` (-4137, -4138); `raw/legacy/cm-error-code.txt`; `raw/coin-futures-change-log.md` (2026-08-25, lines 197-213, under "Portfolio Margin").
- Verdict: STILL UNVERIFIED (the contradiction persists: two fapi/dapi parameter pages say "omit both"; the two error lists say reduceOnly must be true; the newest dated text agrees with "omit both" but is papi-only, indirect evidence)
- Consequence for the plan: no change. C-22's order is already the one the two fapi/dapi parameter pages support: WHOLE_POSITION with `closePosition=true` and no `quantity` or `reduceOnly` first, then on a definitive -4137 or -4138 fall back to QUANTITY cover. Keep the CLOSEPOSITION_RULE switch, with the default = "omit quantity and reduceOnly".
