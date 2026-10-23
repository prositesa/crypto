# V22: Kraken collateralValue and marginEquity

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3383
- Unverified item: U10
- Access date: 2026-10-23

## Question
Do the Kraken Futures fields collateralValue and marginEquity (E_kr) exist?

## Answer
Yes, in the Kraken Futures FlexAccountBalance schema (multi-collateral account): collateralValue is balances usable for margin after haircut; marginEquity is balance value with haircuts on non-USD currencies. The other Kraken items of U10 belong to kr-design's U-KR-* list.

## Sources (official, accessed 2026-10-23)
- https://docs.kraken.com/api-reference/subaccounts/get-subaccounts : "The USD value of balances in account usable for margin ... with haircuts applied to non-USD currencies"

## Verdict
VERIFIED

## What it changes in the plan
None.
