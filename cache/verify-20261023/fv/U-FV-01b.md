# U-FV-01b: What are the Binance options exercise fee and the trading-fee cap?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2222 (U-FV-1), 901-903
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

What are the Binance options exercise fee and the trading-fee cap?

## Answer

Trading fee 0.024 % of notional, capped at 10 % of the option's value; exercise fee 0.015 %, capped at 10 % of the option's value.

## Sources (official; quotes of at most 25 words)

- URL: https://www.binance.com/en/support/faq/binance-options-trading-fees-5326e5de61c34fed98abe28d2f175a23
  - Quote: "Trading fee rate: 0.024% ... Exercise fee rate: 0.015% ... capped at 10% of the option's value"
  - Source date / kind: support FAQ, updated 2026-03-06 06:05; accessed 2026-10-23

## What it changes in the plan

7.5(l): the Binance cap (10 % of the option value) is now VERIFIED and may be applied; Binance settle_fee_reserve = 0.00015 x notional, below the 0.0003 default, so the default stays conservative for Binance. The account-level exercise fee from /eapi/v1/bill on D-OPT1 stays as the per-account check.
