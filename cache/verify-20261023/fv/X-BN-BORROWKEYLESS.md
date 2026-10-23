# X-BN-BORROWKEYLESS: Can Binance margin borrow-rate and inventory data be read keyless?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 1100
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Can Binance margin borrow-rate and inventory data be read keyless?

## Answer

No. next-hourly-interest-rate, interestRateHistory, maxBorrowable and available-inventory are all USER_DATA (signed).

## Sources (official; quotes of at most 25 words)

- URL: https://developers.binance.com/docs/margin_trading/borrow-and-repay/Get-a-future-hourly-interest-rate
  - Quote: "This is a signed endpoint and a signature must be included in the request parameters."
  - Source date / kind: developer docs (all six borrow/repay endpoints USER_DATA); accessed 2026-10-23
- URL: https://developers.binance.com/docs/margin_trading/market-data/Query-margin-avaliable-inventory
  - Quote: "Query Margin Available Inventory (USER_DATA)"
  - Source date / kind: developer docs; accessed 2026-10-23

## What it changes in the plan

1100 'UNVERIFIED keyless' -> signed only. RC-FV1's Binance borrow-rate recording needs a signed read through sbox (core opens no signed connection), or Binance borrow rates are not recorded.
