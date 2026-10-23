# U-FV-23a: Kraken options fee cap basis: 12.5 % of premium or of mark?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 901, 2244 (U-FV-23)
- Verdict: STILL UNVERIFIED
- Accessed: 2026-10-23

## Question

Kraken options fee cap basis: 12.5 % of premium or of mark?

## Answer

Two official Kraken pages still disagree: the support spec says premium paid; the product page says mark price, and adds that taker fees apply at settlement.

## Sources (official; quotes of at most 25 words)

- URL: https://support.kraken.com/cn/articles/options-contract-specifications
  - Quote: "Same fee structure as Kraken Derivatives, based on notional but capped at 12.5% of the premium paid"
  - Source date / kind: support, last updated 2026-07-27; accessed 2026-10-23
- URL: https://www.kraken.com/pro/options
  - Quote: "Taker fees apply at settlement and are capped at 12.5% of the option's mark price."
  - Source date / kind: official product page; accessed 2026-10-23

## What it changes in the plan

None to the cap (applied only where VERIFIED). See X-OPT-SETTLEFEE for the settlement-time fee.
