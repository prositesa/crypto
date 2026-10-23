# P5-P1 verify: the TradFi agreement error code

- Fact: the TradFi agreement error code (P5 plan lines 1956, 1980): what error does the API return when
  the TradFi-Perps agreement is unsigned (e.g. on `POST /fapi/v1/stock/contract` or TradFi order entry).
- Verdict: the ENDPOINT is VERIFIED (DOC); the ERROR CODE is STILL UNVERIFIED (not on any official page).
- Checked: 2026-10-23 by Kimi Code (P5-P1)

## Sources (all fetched/searched 2026-10-23)

- https://developers.binance.com/docs/derivatives/change-log (official):
  - 2025-12-11 (USDⓈ-M): "`POST /fapi/v1/stock/contract`: sign TradFi-Perps agreement contract".
  - 2026-04-08 (Portfolio Margin): "`POST /papi/v1/um/stock/contract` : sign TradFi-Perps agreement contract".
  - 2026-07-09 (European Options): "`POST /eapi/v1/stock/contract`: sign TradFi Options agreement contract".
- Press corroboration that this is the agreement-signing endpoint: The Block, 2025-12-11
  (https://www.theblock.co/news/markets/2025-12-11-binance-api-update-hints-at-stock-perpetual-contracts-as-exchanges-eye-tradfi-markets-382209).
- The official USDⓈ-M error-code page (fetched in full, last modified 2026-10-20) lists NO
  TradFi-agreement code.

## Wording

none found (no official error code/message for "agreement unsigned").

## Notes for the P5 plan

- The plan's rule stands unchanged: the program NEVER calls the signing endpoint — the user signs the
  TradFi-Perps agreement himself in the Binance app; the call is an acceptance of terms.
- Because the unsigned-agreement error code is undocumented, TradFi order entry code must treat ANY
  refusal on a TradFi symbol as final (no retry classification by code) until the code is observed once
  live (then record it here as LIVE evidence).
