# F21 Whether one API key with the Futures permission also covers COIN-M

- Plan lines: `.cache/p5-design/PLAN.md:2006` ("Whether one key covers COIN-M with the same Futures permission (readme row 87). It is verified by a signed READ once the container key exists.")
- Question: does the single "Enable Futures" permission (`enableFutures`) of one API key authorise both `/fapi` (USD-M) and `/dapi` (COIN-M)?
- Answer: not stated explicitly.
  - `GET /sapi/v1/account/apiRestrictions` has exactly one futures flag, `enableFutures`. Its description refers to "the Futures account" in general: the Futures API cannot be used if the key was created before the Futures account was opened, or if portfolio margin is enabled. It names neither USD-M nor COIN-M.
  - The USD-M and COIN-M Quick Start pages both point to the same `FUTURES` account and the same key setup (default restriction "Enable Reading").
  - No COIN-M-specific permission exists.

  So one key is the consistent reading, but no page says it.
- Official URLs:
  - https://developers.binance.com/en/docs/catalog/core-trading-wallet/api/rest-api/account#get-api-key-permission
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/quick-start
  - https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/quick-start
- Quoted line: "cannot be used if the API key was created before the Futures account was opened" (`enableFutures` description)
- Access date: 2026-10-23 (about 10:18 UTC)
- Evidence copies: `raw/llms-full-excerpts/coin-futures-quick-start.txt`; `raw/llms-full-excerpts/usds-futures-quick-start.txt`. The wallet catalog page was read with WebFetch (no raw copy).
- Verdict: STILL UNVERIFIED
- Consequence for the plan: no change. Settle it as planned with one signed READ on `/dapi` (for example account or balance) once the container key exists. Two consequences of the doc:
  - The key must be created AFTER the futures account was opened.
  - Enabling portfolio margin would disable the Futures API for the key, so the preflight should treat `enablePortfolioMarginTrading` and PM status as a blocker.
