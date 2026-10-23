# F23 Whether open algo orders block a margin-type change (-4047)

- Plan lines: `.cache/p5-design/PLAN.md:1463` ("marginType only when flat with BOTH order stores empty (whether algo orders count for -4047 is UNVERIFIED)").
- Question: does an open (untriggered) algo order count as an "open order" that makes `POST /fapi/v1/marginType` (or `/dapi/v1/marginType`) fail with -4047?
- Answer: not stated.
  - -4047 THERE_EXISTS_OPEN_ORDERS reads "Margin type cannot be changed if there exists open orders." -4048 covers an existing position.
  - The USD-M Change Margin Type page has no notes ("Change symbol level margin type"). The COIN-M page only explains Hedge Mode and isolated margins.
  - Neither page mentions algo orders.
- Official URLs:
  - https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/error-code
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/Change-Margin-Type
  - https://developers.binance.com/legacy-docs/derivatives/coin-margined-futures/trade/rest-api/Change-Margin-Type
- Quoted line: "Margin type cannot be changed if there exists open orders." (-4047)
- Access date: 2026-10-23 (about 10:12 UTC)
- Evidence copies: `raw/legacy/um-error-code.txt`; `raw/legacy/cm-error-code.txt`; `raw/legacy/um-change-margin-type.txt`; `raw/legacy/cm-change-margin-type.txt`.
- Verdict: STILL UNVERIFIED
- Consequence for the plan: no change. Write marginType only when flat with both order stores empty. A -4047 with only algo orders open is evidence that algo orders count, and should be recorded.
