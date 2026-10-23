# U-FV-31b: Are leveraged tokens (Binance BLVT, Bybit LT) and their APIs terminated?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 425, 478, 2252 (U-FV-31)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Are leveraged tokens (Binance BLVT, Bybit LT) and their APIs terminated?

## Answer

Yes. Binance ended all BLVTs by 2024-04-03. Bybit delisted its leveraged tokens and terminated the LT API on 2025-07-04; LIVE GET /v5/spot-lever-token/info returns HTTP 404.

## Sources (official; quotes of at most 25 words)

- URL: https://www.binance.com/en/support/announcement/updates-on-binance-leveraged-tokens-blvt-services-b982e8502e0d4a42aec8191a878f7895
  - Quote: "Binance will cease support for Binance Leveraged Tokens (BLVT) by 2024-04-03 06:00 (UTC)."
  - Source date / kind: announcement 2024-02-19; accessed 2026-10-23
- URL: https://bybit-exchange.github.io/docs/changelog/v5
  - Quote: "BTC and ETH leveraged tokens are delisted, and the API service will be terminated on 4 July, 2025"
  - Source date / kind: changelog entry 2025-06-30; accessed 2026-10-23
- URL: https://api.bybit.com/v5/spot-lever-token/info
  - Quote: "HTTP/1.1 404 Not Found"
  - Source date / kind: LIVE keyless read 2026-10-23 11:05 UTC; accessed 2026-10-23

## What it changes in the plan

Rows 425 and 478 lose their UNVERIFIED flag (terminated, nothing to trade).
