# U-FV-10: Are Bybit USDC options and USDC dated futures discontinued or only absent?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 410, 2231 (U-FV-10)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Are Bybit USDC options and USDC dated futures discontinued or only absent?

## Answer

Discontinued for new issuance since 2025-02-26 (all new options and expiry futures settle in USDT). LIVE 2026-10-23: linear USDC = 68 perpetuals and 0 dated futures; options on BTC, ETH, SOL, XAUT all settleCoin USDT.

## Sources (official; quotes of at most 25 words)

- URL: https://announcements.bybit.com/article/upcoming-changes-to-settlement-currencies-for-bybit-s-options-and-linear-expiry-futures-contracts-blt7a38862820dfad8b/
  - Quote: "Starting Feb 26, 2025, Bybit will discontinue issuing new USDC-settled Options and Linear Expiry Futures"
  - Source date / kind: announcement 2025-01-22; accessed 2026-10-23
- URL: https://api.bybit.com/v5/market/instruments-info?category=linear&limit=1000
  - Quote: "USDC LinearPerpetual 68, USDC LinearFutures 0 (counted)"
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23

## What it changes in the plan

Row 410 (USDC dated futures) and any USDC option row: 'discontinued' instead of 'documented, none listed'; parser-only, nothing to build.
