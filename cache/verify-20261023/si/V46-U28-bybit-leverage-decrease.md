# V46: Bybit leverage decrease draws on available balance

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3402
- Unverified item: U28
- Access date: 2026-10-23

## Question
Does a leverage decrease on an open isolated Bybit position draw on available balance (errors 110012/110044)?

## Answer
The error codes exist (110012 'Insufficient available balance.', 110044 'Available margin is insufficient.'), but the official Set Leverage page and error list do not state the behaviour; the help-center pages timed out in this pass.

## Sources (official, accessed 2026-10-23)
- https://bybit-exchange.github.io/docs/v5/error : "Insufficient available balance. ... Available margin is insufficient."

## Verdict
STILL UNVERIFIED

## What it changes in the plan
None. The flat-only, fail-closed rule stays.
